"""
Script & SEO Agent.
Builds spoken long-form scripts (~150 wpm), energetic 3D Shorts scripts,
and YouTube SEO packs (keyword-first description, 0:00 chapters >=10s, 3 hashtags, tags <=500 chars).
"""

from __future__ import annotations

import re
from typing import Any

from .idea_hook_agent import humanize_text
from .llm_router import generate_text


def _yt_tags_length(tags: list[str]) -> int:
    return sum(len(t) + (2 if " " in t else 0) for t in tags) + max(0, len(tags) - 1)


def validate_seo_pack(description: str, tags: list[str], keywords: list[str]) -> dict[str, Any]:
    """Validates description & tags against YouTube search and chapter rules."""
    issues: list[str] = []
    if len(description) > 5000:
        issues.append("Description exceeds 5,000 characters")
    preview = " ".join(description.split())[:150].lower()
    missing_kw = [k for k in keywords if k.strip() and k.strip().lower() not in preview]
    if missing_kw:
        issues.append(f"First 150 chars missing keywords: {', '.join(missing_kw)}")

    hashtags = re.findall(r"(?<![\w#])#(\w+)", description)
    if len(hashtags) != 3:
        issues.append(f"Expected 3 hashtags, found {len(hashtags)}")

    stamps = re.findall(r"^(\d+:\d{2})\s+(.+)$", description, flags=re.MULTILINE)
    if len(stamps) < 3:
        issues.append("Need at least 3 chapters starting at 0:00")
    else:
        if stamps[0][0] != "0:00":
            issues.append("First chapter must start at 0:00")
        secs = [int(t.split(":")[0]) * 60 + int(t.split(":")[1]) for t, _ in stamps]
        for a, b in zip(secs, secs[1:]):
            if b - a < 10:
                issues.append("Each chapter must be at least 10 seconds apart")
                break

    tags_len = _yt_tags_length(tags)
    if tags_len > 500:
        issues.append(f"Tags length {tags_len} exceeds 500 chars")

    return {
        "valid": not issues,
        "issues": issues,
        "description_chars": len(description),
        "hashtag_count": len(hashtags),
        "chapter_count": len(stamps),
        "tags_chars": tags_len,
    }


def run_script_seo_agent(
    topic: str,
    repo_url: str = "",
    store_url: str = "",
    provider: str = "offline",
    api_key: str | None = None,
    model: str | None = None,
    ollama_url: str = "http://127.0.0.1:11434",
) -> dict[str, Any]:
    raw_topic = topic.strip() or "Free YouTube Automation Skill Agents"
    tag_slug = re.sub(r"[^a-z0-9]", "", raw_topic.lower().split()[0]) or "youtube"

    short_script = (
        f"Wait! Still spending hours making one video manually for {raw_topic}?! "
        f"Watch this! Run one launcher script and a free AI dashboard pops right open! "
        f"Pick a niche, write your hook and script, generate voiceover, and render a 3D Short with synced captions! "
        f"Grab the free repo link pinned in the comments right now!"
    )

    long_script = (
        f"## [0:00] Opening Hook\n"
        f"[Screen: Launch terminal running `python launch.py` and the dark studio UI opening live.]\n"
        f"One command opens an entire free AI YouTube studio on your computer. No paid subscriptions required!\n\n"
        f"## [0:25] Step 1: Niche Scout Agent\n"
        f"[Screen: Click the Niche Scout tab and score a topic live.]\n"
        f"First, the Niche Scout agent scores demand, competition, estimated RPM, and pulls live YouTube search queries so you pick topics people actually search.\n\n"
        f"## [1:05] Step 2: Idea, Title & Script Agents\n"
        f"[Screen: Click Ideas & Titles, then Script & SEO tab showing mobile-safe title check and humanizer score.]\n"
        f"Next, the Idea and Script agents draft hooks, ten ranked titles under sixty characters, a full walkthrough, and an SEO pack checked against chapter and tag rules.\n\n"
        f"## [1:50] Step 3: Free Voice & 3D Video Studio\n"
        f"[Screen: Click Video Studio and play back the rendered 3D Short with captions.]\n"
        f"Then the Voice and Video agents generate free narration, animate 3D tilted cards over a scrolling horizon grid, burn synced captions, and export a ready-to-upload MP4.\n\n"
        f"## [2:35] Wrap & Free Repo Link\n"
        f"[Screen: Show the GitHub repository README and Publish Pack export.]\n"
        f"You can clone the entire MIT-licensed repo from the pinned comment below, or grab the ready-to-run bundle on our shop. Comment which agent you want next!"
    )

    ai_short, used = generate_text(
        f"Write a punchy 18-second YouTube Short voiceover (48 to 58 words, energetic tone, exclamation points, no em dashes, no hashtags, no brackets) demonstrating: {raw_topic}. End by telling viewers to grab the free link pinned in the comments.",
        provider=provider,
        api_key=api_key,
        model=model,
        ollama_url=ollama_url,
    )
    if ai_short:
        scrub = humanize_text(ai_short)
        if 25 <= len(scrub["text"].split()) <= 90:
            short_script = scrub["text"]

    links_block = ""
    if repo_url.strip():
        links_block += f"\nFree GitHub Repo (MIT License):\n{repo_url.strip()}\n"
    if store_url.strip():
        links_block += f"\nReady-to-Run Studio Bundle:\n{store_url.strip()}\n"

    description = (
        f"Build faster with {raw_topic} using free skill agents, local Python scripts, and one master UI launcher with zero monthly API bills.\n"
        f"{links_block}\n"
        f"What this video walks through:\n"
        f"0:00 One-command YouTube AI studio demo\n"
        f"0:25 Niche Scout agent and free keyword research\n"
        f"1:05 Hook, title, script, and SEO validation agents\n"
        f"1:50 Free voiceover and 3D Short video renderer\n"
        f"2:35 Export pack, thumbnail, and repo link\n\n"
        f"#youtubeautomation #aiagents #{tag_slug}"
    ).strip()

    tags = [
        raw_topic.lower()[:40],
        "youtube automation free",
        "free ai agents",
        "python youtube studio",
        "faceless youtube tools",
        "local ai video maker",
        "open source youtube",
    ]
    # Trim cleanly if total ever exceeds 500
    while _yt_tags_length(tags) > 500 and len(tags) > 1:
        tags.pop()

    seo_check = validate_seo_pack(description, tags, keywords=[raw_topic.lower().split()[0], "free"])
    human_check = humanize_text(short_script)
    return {
        "topic": raw_topic,
        "engine_used": used,
        "short_script": human_check["text"],
        "long_script": humanize_text(long_script)["text"],
        "human_score": human_check["human_score"],
        "description": description,
        "tags": tags,
        "seo_validation": seo_check,
    }
