"""
Voiceover Agent.
Supports free narration options:
  - edge   : Microsoft Edge neural TTS (free, no key, natural voices via `edge-tts`)
  - silent : Generates clean timed ambient placeholder duration when offline
  - file   : Copies/converts a user-supplied .wav/.mp3/.m4a voiceover
  - clone  : Hook for local CPU voice cloning via Chatterbox-Turbo ONNX (if weights exist locally)
"""

from __future__ import annotations

import asyncio
import pathlib
import subprocess
import time
from typing import Any

from .config import AUDIO_DIR, VOICE_MODELS_DIR

EDGE_VOICES = [
    ("en-US-AndrewMultilingualNeural", "Andrew (US, Warm & Natural)"),
    ("en-US-BrianMultilingualNeural", "Brian (US, Clear Creator)"),
    ("en-US-AvaMultilingualNeural", "Ava (US, Expressive Female)"),
    ("en-GB-RyanNeural", "Ryan (UK, Crisp Narrator)"),
    ("en-IN-PrabhatNeural", "Prabhat (India, Clear English)"),
    ("en-IN-NeerjaExpressiveNeural", "Neerja (India, Expressive Female)"),
]


def _normalize_audio_ffmpeg(src: pathlib.Path, dst_wav: pathlib.Path, tempo: float = 1.04) -> pathlib.Path:
    af = (
        f"highpass=f=85,equalizer=f=3500:t=q:w=1.2:g=2.4,"
        f"acompressor=threshold=-20dB:ratio=3:attack=8:release=80,"
        f"atempo={tempo:.3f},alimiter=limit=0.92"
    )
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(src), "-af", af, "-ar", "24000", "-ac", "1", str(dst_wav)],
        check=True,
        capture_output=True,
        text=True,
    )
    return dst_wav


async def _run_edge_tts(text: str, voice: str, out_mp3: pathlib.Path) -> None:
    import edge_tts

    comm = edge_tts.Communicate(text, voice=voice, rate="+6%")
    await comm.save(str(out_mp3))


def synthesize_voice(
    text: str,
    engine: str = "edge",
    edge_voice: str = "en-US-AndrewMultilingualNeural",
    voice_file: str | None = None,
    out_wav: pathlib.Path | None = None,
) -> dict[str, Any]:
    """Generates or converts a clean mono 24kHz narration WAV."""
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    stamp = int(time.time() * 1000)
    target = out_wav or (AUDIO_DIR / f"voice_{stamp}.wav")
    eng = (engine or "edge").strip().lower()
    cleaned = " ".join(text.strip().split())
    if not cleaned:
        raise ValueError("Voiceover text cannot be empty")

    if eng == "file":
        if not voice_file or not pathlib.Path(voice_file).exists():
            raise FileNotFoundError(f"Voice file not found: {voice_file}")
        _normalize_audio_ffmpeg(pathlib.Path(voice_file), target, tempo=1.0)
        return {"audio_path": str(target), "engine_used": "file", "note": "Loaded user audio file."}

    if eng == "silent":
        est_sec = max(12.0, min(60.0, len(cleaned.split()) / 2.6 + 1.5))
        return {"audio_path": None, "engine_used": "silent", "estimated_seconds": est_sec, "note": "Silent timed SFX mode."}

    if eng == "edge":
        tmp_mp3 = target.with_suffix(".mp3")
        try:
            asyncio.run(_run_edge_tts(cleaned, edge_voice, tmp_mp3))
            _normalize_audio_ffmpeg(tmp_mp3, target, tempo=1.02)
            tmp_mp3.unlink(missing_ok=True)
            return {"audio_path": str(target), "engine_used": f"edge:{edge_voice}", "note": "Free Edge neural voice generated."}
        except Exception as exc:
            tmp_mp3.unlink(missing_ok=True)
            est_sec = max(12.0, min(60.0, len(cleaned.split()) / 2.6 + 1.5))
            return {
                "audio_path": None,
                "engine_used": "silent-fallback",
                "estimated_seconds": est_sec,
                "note": f"edge-tts unreachable ({type(exc).__name__}); rendered with SFX + timed captions.",
            }

    if eng == "clone":
        local_model = VOICE_MODELS_DIR / "chatterbox-turbo-ONNX" / "tokenizer.json"
        if not local_model.exists() or not voice_file or not pathlib.Path(voice_file).exists():
            est_sec = max(12.0, min(60.0, len(cleaned.split()) / 2.6 + 1.5))
            return {
                "audio_path": None,
                "engine_used": "silent-fallback",
                "estimated_seconds": est_sec,
                "note": "Local Chatterbox ONNX weights or reference WAV missing; place weights in voice_models/chatterbox-turbo-ONNX/.",
            }
        raise NotImplementedError("Invoke clone_voice hook with downloaded Chatterbox weights or supply pre-cloned WAV via 'file' mode.")

    raise ValueError(f"Unsupported voice engine: {engine}")
