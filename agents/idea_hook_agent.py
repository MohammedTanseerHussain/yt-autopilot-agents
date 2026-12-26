"""
Idea, Hook & Title Agent.
Produces outlier video concepts, 3 Frame-0 retention hooks, 10 mobile-safe ranked titles (<=60 chars),
and a built-in AI-slop / em-dash humanizer.
"""

from __future__ import annotations

import re
from typing import Any

from .llm_router import generate_text

AI_BANNED_PHRASES = [
    "delve", "leverage", "utilize", "seamless", "robust", "crucial", "pivotal",
    "paramount", "myriad", "plethora", "tapestry", "testament", "embark on",
    "elevate", "empower", "harness", "unlock", "streamline", "cutting-edge",
    "game-changer", "game changer", "transformative", "revolutionize",
    "synergy", "holistic", "furthermore", "moreover", "additionally",
    "in today's video", "in this video", "without further ado",
    "smash that like button", "mind-blowing", "supercharge",
]

SIMPLE_SWAPS = {
    "utilize": "use",
    "leverage": "use",
    "seamless": "smooth",
    "robust": "solid",
    "crucial": "key",
    "pivotal": "key",
    "elevate": "improve",
    "empower": "help",
    "streamline": "simplify",
    "furthermore": "also",
    "moreover": "also",
    "additionally": "plus",
    "delve into": "look at",
    "unlock": "get",
}


def humanize_text(text: str) -> dict[str, Any]:
    """Removes em dashes, stock AI buzzwords, and invisible zero-width characters."""
    cleaned = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", text)
    cleaned = cleaned.replace("—", ", ").replace("–", "-")
    found: list[str] = []
    lower = cleaned.lower()
    for phrase in AI_BANNED_PHRASES:
        if re.search(rf"\b{re.escape(phrase)}\b", lower):
            found.append(phrase)
    for bad, good in SIMPLE_SWAPS.items():
        cleaned = re.sub(rf"\b{re.escape(bad)}\b", good, cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"  +", " ", cleaned).strip()
    score = max(0, 100 - len(found) * 12)
    return {"text": cleaned, "flagged": found, "human_score": score}


def check_title(title: str) -> dict[str, Any]:
    """Validates a title against YouTube limits and the 60-character phone cutoff."""
    t = title.strip()
    issues: list[str] = []
    if len(t) > 100:
        issues.append("Over YouTube 100-char hard limit")
    elif len(t) > 60:
        issues.append("Truncates on phones (>60 chars)")
    if "<" in t or ">" in t:
        issues.append("Contains forbidden angle brackets")
    caps = [w for w in re.findall(r"[A-Za-z']+", t) if len(w) > 2 and w.isupper()]
    if len(caps) > 2:
        issues.append("Too many ALL-CAPS words")
    return {"title": t, "length": len(t), "mobile_safe": len(t) <= 60 and not issues, "issues": issues}


def _short_topic(topic: str, max_len: int = 28) -> str:
    t = " ".join(topic.strip().split())
    if len(t) <= max_len:
        return t
    cut = t[:max_len].rsplit(" ", 1)[0]
    return cut if len(cut) >= 8 else t[:max_len]


def run_idea_hook_agent(
    topic: str,
    provider: str = "offline",
    api_key: str | None = None,
    model: str | None = None,
    ollama_url: str = "http://127.0.0.1:11434",
) -> dict[str, Any]:
    raw_topic = topic.strip() or "YouTube Automation Agents"
    short_t = _short_topic(raw_topic, 26)

    ideas = [
        {"angle": "Free Tool Build", "title": f"I Built a Free {short_t} App", "why": "Proof-first build videos earn high saves and GitHub clicks."},
        {"angle": "Mistake & Fix", "title": f"Why Most {short_t} Setups Fail", "why": "Calls out common wasted effort in the first 2 seconds."},
        {"angle": "Zero-Cost Stack", "title": f"Free {short_t} With Zero Paid APIs", "why": "Broad search appeal for beginners avoiding monthly bills."},
        {"angle": "Before vs After", "title": f"Manual vs Automated {short_t}", "why": "Instant visual contrast ideal for Shorts retention."},
        {"angle": "Speed Challenge", "title": f"{short_t} Setup in Under 5 Minutes", "why": "Clear time promise lifts click-through rate."},
    ]

    hooks = [
        {
            "type": "Result First",
            "visual_0s": f"Show the finished {short_t} dashboard running live at 0:00.",
            "spoken": f"One command opens this full {short_t} studio on your PC, with zero monthly API bills! Watch every agent run right here!",
        },
        {
            "type": "Problem First",
            "visual_0s": "Flash 3 stacked paid subscription bills on screen, then shatter them away.",
            "spoken": f"Stop paying fifty dollars a month for {short_t} software when free skill agents can handle the whole pipeline locally!",
        },
        {
            "type": "Moment First",
            "visual_0s": f"Cursor clicks 'Run Autopilot' inside the UI and a 3D video renders live.",
            "spoken": f"Click one button right here and watch niche research, script writing, voiceover, and a 3D Short build themselves automatically!",
        },
    ]

    formula_titles = [
        ("I Built X", f"I Built Free {short_t} Agents"),
        ("The Only X You Need", f"The Only {short_t} Tool You Need"),
        ("Why X Fails", f"Why Most {short_t} Workflows Fail"),
        ("Stop Doing X", f"Stop Paying for {short_t} Apps"),
        ("The Easiest Way", f"The Easiest {short_t} Setup"),
        ("Do This, Not That", f"{short_t}: Free Local, Not Paid"),
        ("Beginners", f"{short_t} for Complete Beginners"),
        ("Beginner vs Pro", f"Manual vs AI {short_t}"),
        ("Hidden Shortcut", f"The Free {short_t} Stack Most Miss"),
        ("Explained Simply", f"{short_t}, Explained in 60 Seconds"),
    ]

    titles = []
    for rank, (formula, cand) in enumerate(formula_titles, start=1):
        chk = check_title(cand)
        chk["rank"] = rank
        chk["formula"] = formula
        chk["test_and_compare"] = rank <= 3
        titles.append(chk)

    # Optional free LLM bonus hook refinement
    ai_bonus, used = generate_text(
        f"Write 1 punchy 15-second YouTube opening hook (max 32 words, plain spoken English, zero hype buzzwords) for a video about: {raw_topic}.",
        provider=provider,
        api_key=api_key,
        model=model,
        ollama_url=ollama_url,
    )
    if ai_bonus:
        clean_bonus = humanize_text(ai_bonus)["text"]
        hooks.append({"type": f"AI Hook ({used})", "visual_0s": "Live UI demo / outcome frame.", "spoken": clean_bonus})

    return {
        "topic": raw_topic,
        "engine_used": used,
        "ideas": ideas,
        "hooks": hooks,
        "titles": titles,
    }
