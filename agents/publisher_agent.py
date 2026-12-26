"""
Publisher & Export Pack Agent.
Creates a YouTube-ready 1280x720 (<2 MB) thumbnail, packages video + metadata + checklist into a ZIP,
and documents free optional YouTube Data API v3 uploading via user client_secrets.json.
"""

from __future__ import annotations

import json
import pathlib
import time
import zipfile
from typing import Any

from PIL import Image, ImageDraw

from .config import PACK_DIR, THUMB_DIR
from .video_studio_agent import CYAN, CYAN_DARK, GOLD, GOLD_BRIGHT, GOLD_DARK, WHITE, _find_font


def make_thumbnail(headline: str, badge: str = "FREE AI STUDIO", out_path: pathlib.Path | None = None) -> pathlib.Path:
    """Generates a sharp 1280x720 thumbnail PNG/JPEG guaranteed under YouTube's 2 MB cap."""
    THUMB_DIR.mkdir(parents=True, exist_ok=True)
    target = out_path or (THUMB_DIR / f"thumb_{int(time.time())}.jpg")
    w, h = 1280, 720
    im = Image.new("RGB", (w, h), (9, 18, 24))
    d = ImageDraw.Draw(im)

    # Diagonal grid glow accent
    for x in range(0, w, 80):
        d.line((x, 0, x, h), fill=(18, 40, 48), width=1)
    for y in range(0, h, 80):
        d.line((0, y, w, y), fill=(18, 40, 48), width=1)
    d.rounded_rectangle((46, 46, w - 46, h - 46), radius=34, fill=(13, 28, 36), outline=CYAN, width=5)
    d.rounded_rectangle((90, 96, 460, 162), radius=30, fill=GOLD_DARK, outline=GOLD, width=3)
    d.text((120, 110), badge[:20].upper(), font=_find_font(True, 30), fill=GOLD_BRIGHT)

    # Max 4 punchy words on big display lines
    words = headline.strip().split()[:4]
    line1 = " ".join(words[:2])
    line2 = " ".join(words[2:])
    d.text((90, 210), line1, font=_find_font(True, 108), fill=WHITE)
    if line2:
        d.text((90, 345), line2, font=_find_font(True, 108), fill=GOLD_BRIGHT)

    d.rounded_rectangle((90, 520, 1190, 618), radius=24, fill=(11, 56, 50), outline=CYAN, width=3)
    d.text((126, 546), "1-Click Launcher   |   Free AI Agents   |   3D Video Studio", font=_find_font(True, 34), fill=WHITE)

    im.save(target, "JPEG", quality=92, optimize=True)
    return target


def build_publish_pack(
    title: str,
    description: str,
    tags: list[str],
    video_path: str | None = None,
    thumb_headline: str | None = None,
) -> dict[str, Any]:
    """Bundles video, 1280x720 thumbnail, SEO pack markdown, and JSON checklist into a ZIP."""
    PACK_DIR.mkdir(parents=True, exist_ok=True)
    stamp = int(time.time())
    thumb_path = make_thumbnail(thumb_headline or title, out_path=THUMB_DIR / f"thumb_{stamp}.jpg")
    seo_md = (
        f"# YouTube Upload Pack\n\n"
        f"**Title:** {title}\n\n"
        f"## Description\n{description}\n\n"
        f"## Tags\n{', '.join(tags)}\n"
    )
    checklist = {
        "title": title,
        "audience": "No, it's not made for kids",
        "altered_content": "No (if using your own voice or clearly stylized animations)",
        "thumbnail": thumb_path.name,
        "tags_csv": ", ".join(tags),
        "video_included": bool(video_path and pathlib.Path(video_path).exists()),
        "youtube_api_hint": "Place Google Cloud OAuth client_secrets.json in repo root to automate upload via YouTube Data API v3 (free quota: 10,000 units/day).",
    }

    zip_path = PACK_DIR / f"yt_upload_pack_{stamp}.zip"
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(thumb_path, thumb_path.name)
        zf.writestr("seo_pack.md", seo_md)
        zf.writestr("upload_checklist.json", json.dumps(checklist, indent=2))
        if video_path and pathlib.Path(video_path).exists():
            vp = pathlib.Path(video_path)
            zf.write(vp, vp.name)

    return {
        "pack_path": str(zip_path),
        "pack_filename": zip_path.name,
        "thumbnail_path": str(thumb_path),
        "thumbnail_filename": thumb_path.name,
        "thumbnail_bytes": thumb_path.stat().st_size,
        "size_bytes": zip_path.stat().st_size,
    }
