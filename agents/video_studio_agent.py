"""
3D Video Studio Agent.
Generates animated 3D-perspective YouTube Shorts (1080x1920) OR widescreen explainers (1920x1080)
with OpenCV perspective warping, scrolling horizon grid, rotating wireframe prism, depth bokeh,
specular glass sweeps, optional real screenshot slides, 120 BPM groove SFX, and kinetic captions.
"""

from __future__ import annotations

import math
import pathlib
import subprocess
import tempfile
import time
import wave
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .config import VIDEO_DIR

FPS = 30
SAMPLE_RATE = 48000

GOLD = (245, 185, 66)
GOLD_BRIGHT = (255, 214, 102)
GOLD_DARK = (56, 40, 14)
CYAN = (34, 211, 238)
CYAN_DARK = (12, 48, 60)
EMERALD = (52, 211, 153)
EMERALD_DARK = (12, 54, 42)
RED = (248, 113, 113)
RED_DARK = (64, 18, 24)
SURFACE_BG = (15, 29, 36)
WHITE = (248, 250, 252)
MUTED = (168, 188, 198)

_FONT_CACHE: dict[tuple[bool, int], ImageFont.FreeTypeFont] = {}
_STARS_RNG = np.random.default_rng(101)
_STARS = np.column_stack([
    _STARS_RNG.uniform(-1.6, 1.6, 56),
    _STARS_RNG.uniform(-1.6, 1.6, 56),
    _STARS_RNG.uniform(0.5, 3.2, 56),
    _STARS_RNG.integers(0, 2, 56),
]).astype(np.float32)


def _find_font(bold: bool, size: int) -> ImageFont.FreeTypeFont:
    key = (bold, size)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    candidates = (
        [r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
        if bold
        else [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    )
    for path in candidates:
        if pathlib.Path(path).exists():
            f = ImageFont.truetype(path, size)
            _FONT_CACHE[key] = f
            return f
    f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f


def _rgb_to_bgr(c: tuple[int, int, int]) -> tuple[int, int, int]:
    return (c[2], c[1], c[0])


def _clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


def _ease_out_cubic(t: float) -> float:
    t = _clamp(t)
    return 1.0 - (1.0 - t) ** 3


def _ease_out_back(t: float, s: float = 1.35) -> float:
    t = _clamp(t) - 1.0
    return 1.0 + t * t * ((s + 1.0) * t + s)


def _euler_matrix(rx_deg: float, ry_deg: float, rz_deg: float) -> np.ndarray:
    rx, ry, rz = map(math.radians, (rx_deg, ry_deg, rz_deg))
    cx, sx, cy, sy, cz, sz = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry), math.cos(rz), math.sin(rz)
    mx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]], dtype=np.float32)
    my = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]], dtype=np.float32)
    mz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]], dtype=np.float32)
    return mz @ my @ mx


def _alpha_blit_roi(dst_bgr: np.ndarray, src_bgra: np.ndarray, x0: int, y0: int, opacity: float = 1.0) -> None:
    sh, sw = src_bgra.shape[:2]
    dh, dw = dst_bgr.shape[:2]
    rx0, ry0 = max(0, x0), max(0, y0)
    rx1, ry1 = min(dw, x0 + sw), min(dh, y0 + sh)
    if rx1 <= rx0 or ry1 <= ry0:
        return
    sx0, sy0 = rx0 - x0, ry0 - y0
    patch = src_bgra[sy0 : sy0 + (ry1 - ry0), sx0 : sx0 + (rx1 - rx0)]
    alpha = (patch[:, :, 3:4].astype(np.float32) / 255.0) * _clamp(opacity)
    roi = dst_bgr[ry0:ry1, rx0:rx1].astype(np.float32)
    dst_bgr[ry0:ry1, rx0:rx1] = (roi * (1.0 - alpha) + patch[:, :, :3].astype(np.float32) * alpha).astype(np.uint8)


def _add_glow_roi(dst_bgr: np.ndarray, glow_bgr: np.ndarray, x0: int, y0: int, strength: float = 0.5) -> None:
    sh, sw = glow_bgr.shape[:2]
    dh, dw = dst_bgr.shape[:2]
    rx0, ry0 = max(0, x0), max(0, y0)
    rx1, ry1 = min(dw, x0 + sw), min(dh, y0 + sh)
    if rx1 <= rx0 or ry1 <= ry0:
        return
    sx0, sy0 = rx0 - x0, ry0 - y0
    roi = dst_bgr[ry0:ry1, rx0:rx1].astype(np.int16)
    add = (glow_bgr[sy0 : sy0 + (ry1 - ry0), sx0 : sx0 + (rx1 - rx0)].astype(np.float32) * strength).astype(np.int16)
    dst_bgr[ry0:ry1, rx0:rx1] = np.clip(roi + add, 0, 255).astype(np.uint8)


def composite_card_3d(
    canvas_bgr: np.ndarray,
    card_bgra: np.ndarray,
    cx: float,
    cy: float,
    rx_deg: float = 0.0,
    ry_deg: float = 0.0,
    rz_deg: float = 0.0,
    z_depth: float = 0.0,
    fov: float = 1400.0,
    gloss_phase: float | None = None,
    glow_rgb: tuple[int, int, int] | None = None,
    opacity: float = 1.0,
) -> None:
    dh, dw = canvas_bgr.shape[:2]
    if opacity <= 0.01 or fov + z_depth <= 120.0:
        return
    h, w = card_bgra.shape[:2]
    work = card_bgra.copy() if gloss_phase is not None else card_bgra
    if gloss_phase is not None and -0.2 <= gloss_phase <= 1.2:
        gx = int(gloss_phase * (w + h)) - h // 2
        overlay = np.zeros_like(work)
        pts = np.array([[gx, 0], [gx + 105, 0], [gx + h + 105, h], [gx + h, h]], dtype=np.int32)
        cv2.fillPoly(overlay, [pts], (255, 255, 255, 52))
        mask = (work[:, :, 3] > 20)[:, :, None]
        work[:, :, :3] = np.where(
            mask,
            np.clip(work[:, :, :3].astype(np.int16) + (overlay[:, :, :3].astype(np.int16) * (overlay[:, :, 3:4].astype(np.float32) / 255.0)).astype(np.int16), 0, 255).astype(np.uint8),
            work[:, :, :3],
        )

    src_pts = np.array([[0, 0], [w, 0], [w, h], [0, h]], dtype=np.float32)
    hw, hh = w * 0.5, h * 0.5
    corners = np.array([[-hw, -hh, 0.0], [hw, -hh, 0.0], [hw, hh, 0.0], [-hw, hh, 0.0]], dtype=np.float32)
    rot = corners @ _euler_matrix(rx_deg, ry_deg, rz_deg).T
    dst_pts = np.zeros((4, 2), dtype=np.float32)
    for k in range(4):
        sc = fov / max(120.0, fov + z_depth + rot[k, 2])
        dst_pts[k, 0] = cx + rot[k, 0] * sc
        dst_pts[k, 1] = cy + rot[k, 1] * sc

    min_x, max_x = int(math.floor(np.min(dst_pts[:, 0]))) - 40, int(math.ceil(np.max(dst_pts[:, 0]))) + 40
    min_y, max_y = int(math.floor(np.min(dst_pts[:, 1]))) - 40, int(math.ceil(np.max(dst_pts[:, 1]))) + 40
    bw, bh = max_x - min_x, max_y - min_y
    if bw <= 4 or bh <= 4 or max_x < 0 or min_x >= dw or max_y < 0 or min_y >= dh:
        return

    mat = cv2.getPerspectiveTransform(src_pts, dst_pts - np.array([[min_x, min_y]], dtype=np.float32))
    warped = cv2.warpPerspective(work, mat, (bw, bh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))

    shad_alpha = cv2.GaussianBlur(warped[:, :, 3], (29, 29), 0)
    shad_bgra = np.zeros_like(warped)
    shad_bgra[:, :, 3] = (shad_alpha.astype(np.float32) * 0.56).astype(np.uint8)
    _alpha_blit_roi(canvas_bgr, shad_bgra, min_x + 12, min_y + 22, opacity=opacity)

    if glow_rgb is not None:
        gmask = cv2.GaussianBlur(warped[:, :, 3], (39, 39), 0).astype(np.float32) / 255.0
        gb, gg, gr = _rgb_to_bgr(glow_rgb)
        glow_img = np.zeros((bh, bw, 3), dtype=np.uint8)
        glow_img[:, :, 0] = (gmask * gb).astype(np.uint8)
        glow_img[:, :, 1] = (gmask * gg).astype(np.uint8)
        glow_img[:, :, 2] = (gmask * gr).astype(np.uint8)
        _add_glow_roi(canvas_bgr, glow_img, min_x, min_y, strength=0.42 * opacity)

    _alpha_blit_roi(canvas_bgr, warped, min_x, min_y, opacity=opacity)


def make_backdrop_base(w: int, h: int) -> np.ndarray:
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    dist = np.sqrt(((xx - w * 0.5) / (w * 0.72)) ** 2 + ((yy - h * 0.38) / (h * 0.55)) ** 2)
    vig = np.clip(1.15 - dist * 0.70, 0.22, 1.0)
    base = np.zeros((h, w, 3), dtype=np.uint8)
    base[:, :, 0] = np.clip(30 * vig, 7, 42).astype(np.uint8)
    base[:, :, 1] = np.clip(22 * vig, 10, 36).astype(np.uint8)
    base[:, :, 2] = np.clip(12 * vig, 6, 22).astype(np.uint8)
    return base


def draw_3d_world(base: np.ndarray, t: float, dur: float, accent: tuple[int, int, int]) -> np.ndarray:
    canvas = base.copy()
    h, w = canvas.shape[:2]
    sway_x = (w * 0.04) * math.sin(t * 0.8)
    sway_y = (h * 0.015) * math.cos(t * 0.6)
    horizon_y = h * 0.38 + sway_y
    vp_x = w * 0.5 + sway_x

    # Horizon glow
    gb, gg, gr = _rgb_to_bgr(accent)
    band = np.zeros((200, w, 3), dtype=np.uint8)
    for row in range(200):
        f = math.exp(-((row - 100) / 46.0) ** 2) * 0.26
        band[row, :, :] = (int(gb * f), int(gg * f), int(gr * f))
    _add_glow_roi(canvas, band, 0, int(horizon_y) - 100, strength=0.9)

    # Perspective scrolling grid
    for gx in np.linspace(-3.8, 3.8, 17):
        wx = gx * (w * 0.72)
        p0 = (int(vp_x + wx / 12.0), int(horizon_y + (h * 0.38) / 12.0))
        p1 = (int(vp_x + wx / 0.55), int(horizon_y + (h * 0.38) / 0.55))
        cv2.line(canvas, p0, p1, (65, 52, 24), 1, cv2.LINE_AA)
    scroll = (t * 2.1) % 1.0
    for zi in range(1, 14):
        z = zi - scroll
        if z < 0.45:
            continue
        fade = _clamp(1.0 - z / 12.5) * 0.72
        py = int(horizon_y + (h * 0.38) / z)
        if horizon_y < py < h:
            cv2.line(canvas, (0, py), (w, py), (int(110 * fade), int(85 * fade), int(30 * fade)), 1, cv2.LINE_AA)

    # Rotating 3D wireframe cube accent
    rot_m = _euler_matrix(t * 20.0, t * 29.0, t * 12.0)
    verts = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], dtype=np.float32) * (min(w, h) * 0.11)
    rv = verts @ rot_m.T
    cx_cube = int(w * 0.84 + sway_x * 0.4)
    cy_cube = int(h * 0.20 + sway_y * 0.4)
    pv = [(int(cx_cube + vx * 900.0 / (1100.0 + vz)), int(cy_cube + vy * 900.0 / (1100.0 + vz))) for vx, vy, vz in rv]
    for a, b in ((0,1),(1,3),(3,2),(2,0),(4,5),(5,7),(7,6),(6,4),(0,4),(1,5),(2,6),(3,7)):
        cv2.line(canvas, pv[a], pv[b], (110, 92, 34), 2, cv2.LINE_AA)
    for px, py in pv:
        cv2.circle(canvas, (px, py), 4, _rgb_to_bgr(GOLD), -1, cv2.LINE_AA)

    # Drifting bokeh particles
    for sx0, sy0, sz0, cidx in _STARS:
        z = ((sz0 - t * 0.40 - 0.5) % 2.7) + 0.5
        px = int(w * 0.5 + sway_x * 0.8 + (sx0 * w * 0.42) / z)
        py = int(h * 0.46 + sway_y * 0.8 + (sy0 * h * 0.36) / z)
        if 0 <= px < w and 0 <= py < h:
            rad = max(2, int(6.0 / z))
            bright = _clamp(1.2 - z / 3.2)
            col = GOLD if int(cidx) == 0 else CYAN
            cv2.circle(canvas, (px, py), rad, (int(col[2] * bright), int(col[1] * bright), int(col[0] * bright)), -1, cv2.LINE_AA)

    # Top progress bar
    cv2.rectangle(canvas, (0, 0), (w, 10), (24, 36, 44), -1)
    cv2.rectangle(canvas, (0, 0), (int(w * _clamp(t / max(0.1, dur))), 10), _rgb_to_bgr(accent), -1)
    return canvas


def _wrap_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_w: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip()
        if draw.textlength(cand, font=font) <= max_w or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def build_text_card(tag: str, title: str, body: str, accent: tuple[int, int, int], w: int = 880, h: int = 440, image_path: pathlib.Path | None = None) -> np.ndarray:
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((4, 4, w - 4, h - 4), radius=30, fill=(*SURFACE_BG, 240), outline=(*accent, 255), width=4)
    d.line((32, 6, w - 32, 6), fill=(255, 255, 255, 60), width=2)

    if image_path is not None and image_path.exists():
        shot = Image.open(image_path).convert("RGBA")
        # Fit nicely inside padded frame with label pill on top
        inner_w, inner_h = w - 36, h - 98
        shot.thumbnail((inner_w, inner_h), Image.Resampling.LANCZOS)
        px = (w - shot.width) // 2
        py = 76 + (inner_h - shot.height) // 2
        im.paste(shot, (px, py), shot)
        d.rounded_rectangle((28, 18, 28 + int(d.textlength(tag, font=_find_font(True, 24))) + 44, 62), radius=22, fill=(*GOLD_DARK, 245), outline=(*GOLD, 255), width=2)
        d.text((50, 25), tag, font=_find_font(True, 24), fill=(*GOLD_BRIGHT, 255))
        d.text((w - 30 - d.textlength(title, font=_find_font(True, 26)), 24), title, font=_find_font(True, 26), fill=(*WHITE, 255))
    else:
        f_tag = _find_font(True, 24)
        tw = int(d.textlength(tag, font=f_tag)) + 48
        d.rounded_rectangle((36, 30, 36 + tw, 76), radius=23, fill=(*CYAN_DARK, 245), outline=(*accent, 255), width=2)
        d.text((60, 38), tag, font=f_tag, fill=(*accent, 255))

        f_title = _find_font(True, 48)
        y = 104
        for ln in _wrap_text(d, title, f_title, w - 76)[:2]:
            d.text((38, y), ln, font=f_title, fill=(*WHITE, 255))
            y += 58
        f_body = _find_font(False, 30)
        y += 12
        for ln in _wrap_text(d, body, f_body, w - 76)[:4]:
            d.text((38, y), ln, font=f_body, fill=(*MUTED, 255))
            y += 40

        d.rounded_rectangle((38, h - 50, w - 38, h - 30), radius=10, fill=(10, 18, 22, 230))
        d.rounded_rectangle((38, h - 50, 38 + int((w - 76) * 0.78), h - 30), radius=10, fill=(*accent, 255))

    return cv2.cvtColor(np.array(im, dtype=np.uint8), cv2.COLOR_RGBA2BGRA)


@dataclass
class CaptionChunk:
    words: list[tuple[str, float, float]]
    start: float
    end: float


def _load_audio_16k_mono(audio_path: pathlib.Path) -> np.ndarray:
    import soundfile as sf

    with tempfile.TemporaryDirectory() as td:
        wav16 = pathlib.Path(td) / "a16.wav"
        subprocess.run(["ffmpeg", "-y", "-i", str(audio_path), "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_f32le", str(wav16)], check=True, capture_output=True)
        arr, _ = sf.read(str(wav16), dtype="float32")
    return arr.reshape(-1)


def group_caption_words(raw_words: list[tuple[str, float, float]]) -> list[CaptionChunk]:
    merged: list[tuple[str, float, float]] = []
    for raw_text, ws, we in raw_words:
        s = raw_text.strip()
        if not s:
            continue
        attach = s[0] in (",", ".", "!", "?", "'", "’", "%", "-", ")") or (not raw_text.startswith(" ") and bool(merged))
        if attach and merged:
            pt, ps, pe = merged[-1]
            merged[-1] = (pt + s, ps, max(pe, we))
        else:
            merged.append((s, ws, we))
    chunks: list[CaptionChunk] = []
    buf: list[tuple[str, float, float]] = []
    for item in merged:
        buf.append(item)
        if len(buf) >= 3 or item[0].endswith((".", "?", "!")):
            chunks.append(CaptionChunk(words=buf, start=buf[0][1], end=buf[-1][2]))
            buf = []
    if buf:
        chunks.append(CaptionChunk(words=buf, start=buf[0][1], end=buf[-1][2]))
    return chunks


def _build_timed_captions(script_text: str, dur: float) -> list[CaptionChunk]:
    tokens = script_text.strip().split()
    if not tokens:
        return []
    step = max(0.18, (dur - 0.8) / len(tokens))
    raw = [(f" {tok}", 0.25 + i * step, 0.25 + (i + 1) * step) for i, tok in enumerate(tokens)]
    return group_caption_words(raw)


def _get_captions(script_text: str, audio_path: pathlib.Path | None, dur: float) -> list[CaptionChunk]:
    if audio_path is not None and audio_path.exists():
        try:
            from faster_whisper import WhisperModel

            arr = _load_audio_16k_mono(audio_path)
            model = WhisperModel("small.en", device="cpu", compute_type="int8", local_files_only=True)
            segs, _ = model.transcribe(arr, word_timestamps=True, vad_filter=False)
            raw = [(w.word, float(w.start), float(w.end)) for seg in segs if seg.words for w in seg.words]
            min_expected = max(4, len(script_text.split()) // 2)
            if len(raw) >= min_expected and raw[0][1] < 2.5:
                return group_caption_words(raw)
        except Exception:
            pass
    return _build_timed_captions(script_text, dur)


def draw_captions(canvas: np.ndarray, captions: list[CaptionChunk], t: float) -> None:
    h, w = canvas.shape[:2]
    active = next((c for c in captions if c.start - 0.04 <= t <= c.end + 0.14), None)
    if active is None:
        return
    is_wide = w > h
    font = _find_font(True, 44 if is_wide else 52)
    dummy = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    space_w = dummy.textlength(" ", font=font)
    wws = [dummy.textlength(wt, font=font) for wt, _, _ in active.words]
    total_w = int(sum(wws) + space_w * max(0, len(active.words) - 1))
    pad_x = 34
    bw, bh = total_w + pad_x * 2, (84 if is_wide else 98)
    box = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    bd = ImageDraw.Draw(box)
    bd.rounded_rectangle((2, 2, bw - 2, bh - 2), radius=24, fill=(8, 15, 22, 228), outline=(*CYAN, 255), width=3)
    cx = float(pad_x)
    for (wt, ws, we), ww in zip(active.words, wws):
        col = GOLD_BRIGHT if (ws - 0.03 <= t <= we + 0.07) else WHITE
        bd.text((cx + 2, 18), wt, font=font, fill=(0, 0, 0, 220))
        bd.text((cx, 15), wt, font=font, fill=(*col, 255))
        cx += ww + space_w
    scale = 0.94 + 0.06 * _ease_out_back(_clamp((t - active.start) / 0.13))
    bgra = cv2.cvtColor(np.array(box, dtype=np.uint8), cv2.COLOR_RGBA2BGRA)
    if scale != 1.0:
        bgra = cv2.resize(bgra, (max(8, int(bw * scale)), max(8, int(bh * scale))), interpolation=cv2.INTER_LINEAR)
    y_center = int(h * (0.87 if is_wide else 0.78))
    _alpha_blit_roi(canvas, bgra, (w - bgra.shape[1]) // 2, y_center - bgra.shape[0] // 2)


def _add_tone(buf: np.ndarray, start_sec: float, dur_sec: float, freqs: list[float], amp: float, decay: float = 12.0) -> None:
    i0 = int(start_sec * SAMPLE_RATE)
    n = min(int(dur_sec * SAMPLE_RATE), len(buf) - i0)
    if i0 >= len(buf) or n <= 0:
        return
    t = np.arange(n, dtype=np.float32) / SAMPLE_RATE
    env = np.exp(-decay * t) * np.minimum(1.0, t / 0.004)
    sig = sum(np.sin(2.0 * math.pi * f * t).astype(np.float32) for f in freqs) / max(1, len(freqs))
    buf[i0 : i0 + n] += sig * env * amp


def _add_whoosh(buf: np.ndarray, start_sec: float, dur_sec: float = 0.26, amp: float = 0.13) -> None:
    i0 = max(0, int(start_sec * SAMPLE_RATE))
    n = min(int(dur_sec * SAMPLE_RATE), len(buf) - i0)
    if n <= 0:
        return
    t = np.arange(n, dtype=np.float32) / SAMPLE_RATE
    env = np.sin(math.pi * (t / dur_sec)) ** 1.6
    phase = 2.0 * math.pi * np.cumsum(130.0 + 460.0 * (t / dur_sec)) / SAMPLE_RATE
    noise = np.random.default_rng(7).uniform(-0.3, 0.3, n).astype(np.float32)
    buf[i0 : i0 + n] += (0.65 * np.sin(phase) + 0.35 * noise) * env * amp


def render_sfx_wav(duration_sec: float, cues: list[tuple[float, str]], out_wav: pathlib.Path) -> pathlib.Path:
    total = int(math.ceil(duration_sec * SAMPLE_RATE))
    buf = np.zeros(total, dtype=np.float32)
    bt, step = 0.0, 0
    chords = ([130.81, 196.0, 246.94], [146.83, 220.0, 261.63], [164.81, 246.94, 293.66], [110.0, 164.81, 220.0])
    while bt < duration_sec - 0.1:
        _add_tone(buf, bt, 0.11, [68.0, 96.0], amp=0.05, decay=28.0)
        if step % 4 == 0:
            _add_tone(buf, bt, 1.9, chords[(step // 4) % len(chords)], amp=0.026, decay=1.4)
        bt += 0.50
        step += 1
    for ct, kind in cues:
        if kind == "whoosh":
            _add_whoosh(buf, ct)
        elif kind == "impact":
            _add_tone(buf, ct, 0.22, [72.0, 110.0, 155.0], amp=0.20, decay=16.0)
        elif kind == "chime":
            _add_tone(buf, ct, 0.60, [523.25, 659.25, 783.99, 1046.5], amp=0.18, decay=5.5)
    peak = float(np.max(np.abs(buf))) if len(buf) else 0.0
    if peak > 0.90:
        buf *= 0.90 / peak
    pcm = (np.clip(buf, -1.0, 1.0) * 32767.0).astype(np.int16)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm.tobytes())
    return out_wav


def _ffprobe_duration(path: pathlib.Path) -> float:
    res = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(res.stdout.strip())


def render_3d_video(
    title: str,
    script_text: str,
    scenes: list[dict[str, Any]] | None = None,
    audio_path: pathlib.Path | None = None,
    aspect: str = "9:16",
    brand_label: str = "YT AUTOPILOT AGENTS",
    out_path: pathlib.Path | None = None,
) -> dict[str, Any]:
    """Renders a 3D animated vertical Short (9:16) or landscape demo (16:9) MP4."""
    VIDEO_DIR.mkdir(parents=True, exist_ok=True)
    w, h = (1920, 1080) if aspect == "16:9" else (1080, 1920)
    target = out_path or (VIDEO_DIR / f"video_{aspect.replace(':', 'x')}_{int(time.time())}.mp4")

    if audio_path is not None and pathlib.Path(audio_path).exists():
        audio_p: pathlib.Path | None = pathlib.Path(audio_path)
        dur = max(10.0, _ffprobe_duration(audio_p) + 0.6)
    else:
        audio_p = None
        dur = max(12.0, min(40.0, len(script_text.split()) / 2.6 + 1.5))

    if not scenes:
        sents = [s.strip() for s in script_text.replace("!", "!.").replace("?", "?.").split(".") if s.strip()]
        accents = [CYAN, GOLD, EMERALD, RED]
        scenes = []
        for idx, s in enumerate(sents[:5]):
            scenes.append({"tag": f"STEP {idx + 1}", "title": title[:34], "body": s, "accent": accents[idx % len(accents)]})
        if not scenes:
            scenes = [{"tag": "DEMO", "title": title[:34], "body": script_text, "accent": CYAN}]

    card_w, card_h = (1320, 680) if aspect == "16:9" else (900, 560)
    pre_cards = [
        build_text_card(
            str(sc.get("tag", f"SCENE {i+1}")),
            str(sc.get("title", title)),
            str(sc.get("body", "")),
            sc.get("accent", CYAN if i % 2 == 0 else GOLD),
            w=card_w,
            h=card_h,
            image_path=pathlib.Path(sc["image_path"]) if sc.get("image_path") else None,
        )
        for i, sc in enumerate(scenes)
    ]

    # Pre-render slim header bar
    hdr_w = 1360 if aspect == "16:9" else 920
    hdr_im = Image.new("RGBA", (hdr_w, 96), (0, 0, 0, 0))
    hd = ImageDraw.Draw(hdr_im)
    hd.rounded_rectangle((2, 2, hdr_w - 2, 94), radius=24, fill=(10, 20, 28, 225), outline=(*CYAN_DARK, 255), width=2)
    f_b = _find_font(True, 22)
    bw = int(hd.textlength(brand_label, font=f_b)) + 36
    hd.rounded_rectangle((20, 22, 20 + bw, 72), radius=24, fill=(*GOLD_DARK, 250), outline=(*GOLD, 255), width=2)
    hd.text((38, 33), brand_label, font=f_b, fill=(*GOLD_BRIGHT, 255))
    hd.text((40 + bw, 27), title[:38], font=_find_font(True, 34), fill=(*WHITE, 255))
    hdr_bgra = cv2.cvtColor(np.array(hdr_im, dtype=np.uint8), cv2.COLOR_RGBA2BGRA)

    base = make_backdrop_base(w, h)
    captions = _get_captions(script_text, audio_p, dur)
    n_sc = len(scenes)
    cues = [(i * (dur / n_sc), "impact" if i == 0 else ("chime" if i == n_sc - 1 else "whoosh")) for i in range(n_sc)]

    total_frames = int(round(dur * FPS))
    with tempfile.TemporaryDirectory() as td:
        tmp = pathlib.Path(td)
        sfx_wav = render_sfx_wav(dur, cues, tmp / "sfx.wav")
        raw_mp4 = tmp / "vonly.mp4"
        cmd = [
            "ffmpeg", "-y", "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "bgr24",
            "-s", f"{w}x{h}", "-r", str(FPS), "-i", "-",
            "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", str(raw_mp4),
        ]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        assert proc.stdin is not None
        for fi in range(total_frames):
            t = fi / float(FPS)
            sc_f = (t / dur) * n_sc
            idx = min(n_sc - 1, int(sc_f))
            local = sc_f - idx
            accent = scenes[idx].get("accent", CYAN if idx % 2 == 0 else GOLD)

            canvas = draw_3d_world(base, t, dur, accent)
            composite_card_3d(canvas, hdr_bgra, cx=w * 0.5, cy=(82 if aspect == "16:9" else 130), rx_deg=-4.0, ry_deg=2.0 * math.sin(t * 1.1))

            # Outgoing previous card recedes smoothly in Z depth
            if idx > 0 and local < 0.28:
                out_p = _ease_out_cubic(local / 0.28)
                composite_card_3d(
                    canvas,
                    pre_cards[idx - 1],
                    cx=w * 0.5 - out_p * (w * 0.48),
                    cy=h * 0.47,
                    rx_deg=6.0 * out_p,
                    ry_deg=-24.0 * out_p,
                    z_depth=520.0 * out_p,
                    opacity=1.0 - out_p,
                )

            enter = _ease_out_back(_clamp(local / 0.22))
            direction = -1.0 if idx % 2 == 0 else 1.0
            composite_card_3d(
                canvas,
                pre_cards[idx],
                cx=w * 0.5 + direction * (1.0 - enter) * 240.0,
                cy=h * (0.47 if aspect == "16:9" else 0.44),
                rx_deg=4.0 * math.cos(t * 1.9),
                ry_deg=direction * 22.0 * (1.0 - enter) + 6.0 * math.sin(t * 1.6),
                z_depth=(1.0 - enter) * 680.0,
                gloss_phase=(local * 1.6) - 0.15,
                glow_rgb=accent,
            )
            draw_captions(canvas, captions, t)
            proc.stdin.write(canvas.tobytes())

        proc.stdin.close()
        _, err = proc.communicate(timeout=360)
        if proc.returncode != 0:
            raise RuntimeError(f"ffmpeg failed: {err.decode('utf-8', errors='replace')}")

        if audio_p is not None:
            cmd_mux = [
                "ffmpeg", "-y", "-i", str(raw_mp4), "-i", str(audio_p), "-i", str(sfx_wav),
                "-filter_complex",
                "[1:a]loudnorm=I=-14:TP=-1.5:LRA=8,aresample=48000,apad[v];"
                "[2:a]volume=0.35,aresample=48000[s];[v][s]amix=inputs=2:duration=shortest:normalize=0[aout]",
                "-map", "0:v:0", "-map", "[aout]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                "-t", f"{dur:.3f}", "-movflags", "+faststart", str(target),
            ]
        else:
            cmd_mux = [
                "ffmpeg", "-y", "-i", str(raw_mp4), "-i", str(sfx_wav),
                "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
                "-t", f"{dur:.3f}", "-movflags", "+faststart", str(target),
            ]
        subprocess.run(cmd_mux, check=True, capture_output=True, text=True)

    return {
        "video_path": str(target),
        "filename": target.name,
        "resolution": f"{w}x{h}",
        "duration_sec": round(dur, 2),
        "size_bytes": target.stat().st_size,
        "captions_count": len(captions),
    }
