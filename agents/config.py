"""Shared configuration, workspace paths, and safe .env loading."""

from __future__ import annotations

import os
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
UI_DIR = ROOT / "ui"
OUTPUT_DIR = ROOT / "outputs"
RUNS_DIR = OUTPUT_DIR / "runs"
VIDEO_DIR = OUTPUT_DIR / "videos"
AUDIO_DIR = OUTPUT_DIR / "audio"
THUMB_DIR = OUTPUT_DIR / "thumbnails"
PACK_DIR = OUTPUT_DIR / "packs"
VOICE_MODELS_DIR = ROOT / "voice_models"

for _d in (OUTPUT_DIR, RUNS_DIR, VIDEO_DIR, AUDIO_DIR, THUMB_DIR, PACK_DIR):
    _d.mkdir(parents=True, exist_ok=True)


def load_dotenv_file(env_path: pathlib.Path | None = None) -> None:
    """Loads simple KEY=VALUE lines from .env without requiring python-dotenv."""
    path = env_path or (ROOT / ".env")
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


load_dotenv_file()

DEFAULT_SETTINGS = {
    "provider": "offline",  # offline | ollama | gemini | groq | openrouter
    "ollama_url": os.getenv("OLLAMA_URL", "http://127.0.0.1:11434"),
    "ollama_model": os.getenv("OLLAMA_MODEL", "llama3.2"),
    "gemini_model": os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
    "groq_model": os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile"),
    "openrouter_model": os.getenv("OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct:free"),
    "voice_engine": "edge",  # edge | silent | clone | file
    "edge_voice": "en-US-AndrewMultilingualNeural",
}
