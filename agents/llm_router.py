"""
Unified Free AI Router.
Supports:
  - offline    : built-in deterministic templates & heuristics (0 keys, 0 cost, instant)
  - ollama     : local free LLMs via http://127.0.0.1:11434 (0 keys, private)
  - gemini     : Google Gemini API free tier (GEMINI_API_KEY)
  - groq       : Groq free tier OpenAI-compatible API (GROQ_API_KEY)
  - openrouter : OpenRouter free models (OPENROUTER_API_KEY)
Falls back safely to offline mode if any provider is unconfigured or unreachable.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any


def _http_post_json(url: str, payload: dict[str, Any], headers: dict[str, str] | None = None, timeout: float = 25.0) -> dict[str, Any]:
    body = json.dumps(payload).encode("utf-8")
    req_headers = {"Content-Type": "application/json", "User-Agent": "YT-Autopilot-Agents/1.0"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, data=body, headers=req_headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def provider_status() -> dict[str, dict[str, Any]]:
    """Reports availability of every free AI backend without exposing secret key values."""
    ollama_ok = False
    ollama_models: list[str] = []
    ollama_url = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    try:
        req = urllib.request.Request(f"{ollama_url}/api/tags", method="GET")
        with urllib.request.urlopen(req, timeout=1.2) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            ollama_models = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
            ollama_ok = True
    except Exception:
        pass

    return {
        "offline": {"ready": True, "label": "Offline Built-In Engine (Free, No Key)"},
        "ollama": {"ready": ollama_ok, "label": "Ollama Local LLM (Free)", "models": ollama_models[:10]},
        "gemini": {"ready": bool(os.getenv("GEMINI_API_KEY")), "label": "Google Gemini Free Tier (GEMINI_API_KEY)"},
        "groq": {"ready": bool(os.getenv("GROQ_API_KEY")), "label": "Groq Free Tier (GROQ_API_KEY)"},
        "openrouter": {"ready": bool(os.getenv("OPENROUTER_API_KEY")), "label": "OpenRouter Free Models (OPENROUTER_API_KEY)"},
    }


def generate_text(
    prompt: str,
    system_prompt: str = "You are a concise, practical YouTube strategist and scriptwriter. Never use em dashes or AI hype words.",
    provider: str = "offline",
    model: str | None = None,
    api_key: str | None = None,
    ollama_url: str = "http://127.0.0.1:11434",
) -> tuple[str | None, str]:
    """
    Calls the chosen free AI provider.
    Returns (text_or_none, status_message). Returns (None, reason) when offline or falling back.
    """
    prov = (provider or "offline").strip().lower()
    if prov == "offline":
        return None, "offline"

    try:
        if prov == "ollama":
            url = f"{ollama_url.rstrip('/')}/api/chat"
            data = _http_post_json(
                url,
                {
                    "model": model or os.getenv("OLLAMA_MODEL", "llama3.2"),
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": prompt},
                    ],
                    "stream": False,
                },
                timeout=45.0,
            )
            txt = data.get("message", {}).get("content", "").strip()
            return (txt, "ollama") if txt else (None, "ollama returned empty response; used offline engine")

        if prov == "gemini":
            key = api_key or os.getenv("GEMINI_API_KEY", "")
            if not key:
                return None, "GEMINI_API_KEY not set; used offline engine"
            mdl = model or os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{mdl}:generateContent?key={key}"
            data = _http_post_json(
                url,
                {
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"parts": [{"text": prompt}]}],
                },
            )
            parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
            txt = "".join(p.get("text", "") for p in parts).strip()
            return (txt, f"gemini:{mdl}") if txt else (None, "gemini returned empty text; used offline engine")

        if prov in ("groq", "openrouter"):
            env_name = "GROQ_API_KEY" if prov == "groq" else "OPENROUTER_API_KEY"
            key = api_key or os.getenv(env_name, "")
            if not key:
                return None, f"{env_name} not set; used offline engine"
            if prov == "groq":
                url = "https://api.groq.com/openai/v1/chat/completions"
                mdl = model or os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
            else:
                url = "https://openrouter.ai/api/v1/chat/completions"
                mdl = model or os.getenv("OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct:free")

            data = _http_post_json(
                url,
                {
                    "model": mdl,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": prompt},
                    ],
                    "temperature": 0.7,
                },
                headers={"Authorization": f"Bearer {key}"},
            )
            txt = data.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
            return (txt, f"{prov}:{mdl}") if txt else (None, f"{prov} returned empty text; used offline engine")

        return None, f"unknown provider '{prov}'; used offline engine"
    except (urllib.error.URLError, TimeoutError, KeyError, json.JSONDecodeError, ValueError) as exc:
        return None, f"{prov} unreachable ({type(exc).__name__}); used offline engine"
