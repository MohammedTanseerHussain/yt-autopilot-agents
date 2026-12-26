"""
1-Click Autopilot Pipeline Orchestrator.
Chains Niche Scout -> Idea/Hook/Title -> Script/SEO -> Voice -> 3D Video -> Publish Pack
and persists every run cleanly under outputs/runs/.
"""

from __future__ import annotations

import json
import pathlib
import time
from typing import Any

from .config import RUNS_DIR
from .idea_hook_agent import run_idea_hook_agent
from .niche_scout import run_niche_scout
from .publisher_agent import build_publish_pack
from .script_seo_agent import run_script_seo_agent
from .video_studio_agent import render_3d_video
from .voice_agent import synthesize_voice


def run_autopilot(
    topic: str,
    provider: str = "offline",
    api_key: str | None = None,
    model: str | None = None,
    voice_engine: str = "edge",
    edge_voice: str = "en-US-AndrewMultilingualNeural",
    aspect: str = "9:16",
    repo_url: str = "",
    store_url: str = "",
) -> dict[str, Any]:
    t0 = time.monotonic()
    niche_res = run_niche_scout(topic, provider=provider, api_key=api_key, model=model)
    idea_res = run_idea_hook_agent(topic, provider=provider, api_key=api_key, model=model)
    script_res = run_script_seo_agent(
        topic, repo_url=repo_url, store_url=store_url, provider=provider, api_key=api_key, model=model
    )
    voice_res = synthesize_voice(script_res["short_script"], engine=voice_engine, edge_voice=edge_voice)
    top_title = idea_res["titles"][0]["title"]
    audio_p = pathlib.Path(voice_res["audio_path"]) if voice_res.get("audio_path") else None
    video_res = render_3d_video(
        title=top_title,
        script_text=script_res["short_script"],
        audio_path=audio_p,
        aspect=aspect,
    )
    pack_res = build_publish_pack(
        title=top_title,
        description=script_res["description"],
        tags=script_res["tags"],
        video_path=video_res["video_path"],
        thumb_headline=top_title,
    )

    run_id = f"run_{int(time.time())}"
    record = {
        "run_id": run_id,
        "topic": topic,
        "elapsed_sec": round(time.monotonic() - t0, 2),
        "niche": niche_res,
        "ideas": idea_res,
        "script_seo": script_res,
        "voice": voice_res,
        "video": video_res,
        "publish_pack": pack_res,
    }
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    (RUNS_DIR / f"{run_id}.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    return record
