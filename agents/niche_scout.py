"""
Niche Scout Agent.
Scores profitable YouTube niches, pulls free YouTube search autocomplete keywords,
and produces monetization/RPM estimates and content pillars without paid tools.
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from typing import Any

from .llm_router import generate_text

CURATED_NICHES: list[dict[str, Any]] = [
    {
        "niche": "AI Automation & Free Developer Tools",
        "demand": 92,
        "competition": 62,
        "rpm_usd": "$8 - $18",
        "faceless_fit": 96,
        "monetization": "SaaS templates, affiliate tools, GitHub-to-store bundles, YouTube ads",
        "pillars": ["Free AI agent tutorials", "No-code automation builds", "Local open-source tools"],
        "seed_keywords": ["free ai automation", "ai agents python", "youtube automation free", "local llm tools"],
    },
    {
        "niche": "Personal Finance & Freelance Profit Systems",
        "demand": 89,
        "competition": 70,
        "rpm_usd": "$10 - $24",
        "faceless_fit": 92,
        "monetization": "Google Sheets/Notion templates, fintech affiliates, YouTube ads",
        "pillars": ["Gross vs net breakdowns", "Tax & fee calculators", "Freelance client ops"],
        "seed_keywords": ["freelancer profit tracker", "google sheets budget", "freelance taxes", "notion client hub"],
    },
    {
        "niche": "Excel, Google Sheets & Productivity OS",
        "demand": 86,
        "competition": 54,
        "rpm_usd": "$6 - $14",
        "faceless_fit": 98,
        "monetization": "Digital template packs, Gumroad/GetSauce bundles, sponsorships",
        "pillars": ["30-second formula fixes", "Free dashboard builds", "Automated invoice trackers"],
        "seed_keywords": ["google sheets tutorial", "excel dashboard free", "notion template", "automate spreadsheets"],
    },
    {
        "niche": "Cybersecurity & Digital Privacy Basics",
        "demand": 84,
        "competition": 50,
        "rpm_usd": "$9 - $20",
        "faceless_fit": 94,
        "monetization": "Security checklists, VPN/password-manager affiliates, ads",
        "pillars": ["Scam breakdown Shorts", "Account hardening guides", "Open-source security tools"],
        "seed_keywords": ["cybersecurity for beginners", "protect online accounts", "free privacy tools", "phishing test"],
    },
    {
        "niche": "Study Systems & Career Skill Accelerators",
        "demand": 88,
        "competition": 60,
        "rpm_usd": "$5 - $11",
        "faceless_fit": 90,
        "monetization": "Resume/study templates, course guides, YouTube ads",
        "pillars": ["Interview prep frameworks", "Fast note-taking systems", "Portfolio project demos"],
        "seed_keywords": ["resume template free", "learn coding fast", "study tracker notion", "tech portfolio ideas"],
    },
]


def fetch_youtube_autocomplete(query: str, timeout: float = 4.0) -> list[str]:
    """Fetches free public YouTube search suggestions without an API key."""
    q = query.strip()
    if not q:
        return []
    encoded = urllib.parse.quote_plus(q)
    url = f"https://suggestqueries.google.com/complete/search?client=firefox&ds=yt&q={encoded}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8", errors="ignore"))
        if isinstance(payload, list) and len(payload) > 1 and isinstance(payload[1], list):
            return [str(s) for s in payload[1][:10]]
    except Exception:
        pass
    return []


def score_opportunity(demand: int, competition: int, faceless_fit: int) -> int:
    """Computes a balanced 0-100 opportunity score favoring demand + faceless ease vs saturation."""
    raw = (demand * 0.45) + ((100 - competition) * 0.30) + (faceless_fit * 0.25)
    return int(round(max(0.0, min(100.0, raw))))


def run_niche_scout(
    interest: str = "",
    provider: str = "offline",
    api_key: str | None = None,
    model: str | None = None,
    ollama_url: str = "http://127.0.0.1:11434",
) -> dict[str, Any]:
    """Returns ranked niches, live autocomplete search queries, and an optional AI strategist angle."""
    topic = interest.strip()
    suggestions = fetch_youtube_autocomplete(topic) if topic else []

    if not topic:
        ranked = []
        for item in CURATED_NICHES:
            entry = dict(item)
            entry["opportunity_score"] = score_opportunity(item["demand"], item["competition"], item["faceless_fit"])
            ranked.append(entry)
        ranked.sort(key=lambda x: x["opportunity_score"], reverse=True)
        return {
            "query": "",
            "engine_used": "offline",
            "live_keywords": [],
            "niches": ranked,
            "strategist_note": "Pick any niche below or enter your own topic to pull live YouTube search queries.",
        }

    # Filter curated matches or build a dynamic niche assessment around user's custom topic
    low = topic.lower()
    keywords = suggestions if suggestions else [
        f"{topic} tutorial",
        f"{topic} for beginners",
        f"free {topic} tools",
        f"how to automate {topic}",
        f"{topic} mistakes",
        f"best {topic} workflow",
    ]
    demand = 85 if len(suggestions) >= 6 else 78
    competition = 58 if any(w in low for w in ("free", "python", "local", "template", "automation")) else 66
    faceless_fit = 92
    custom_card = {
        "niche": topic.title(),
        "demand": demand,
        "competition": competition,
        "rpm_usd": "$6 - $16 (est.)",
        "faceless_fit": faceless_fit,
        "opportunity_score": score_opportunity(demand, competition, faceless_fit),
        "monetization": "Digital toolkits/templates, affiliate SaaS links, sponsorships, YouTube ads",
        "pillars": [
            f"Quick-win {topic} demos (Shorts)",
            f"Free step-by-step {topic} builds",
            f"Common {topic} mistakes & fixes",
        ],
        "seed_keywords": keywords[:6],
    }

    prompt = (
        f"Evaluate the YouTube niche '{topic}' for a faceless channel using free AI tools. "
        f"Related search queries: {', '.join(keywords[:6])}. "
        "In 3 concise sentences give: (1) best sub-niche angle, (2) fastest product/affiliate monetization idea, "
        "and (3) one common beginner trap to avoid."
    )
    ai_note, used = generate_text(
        prompt,
        provider=provider,
        api_key=api_key,
        model=model,
        ollama_url=ollama_url,
    )
    if not ai_note:
        ai_note = (
            f"Position '{topic}' around free tools and clear before/after demos instead of broad theory. "
            f"Monetize early by pinning a free starter repo or template bundle on every video. "
            f"Avoid mixing unrelated topics on the same channel while building initial viewer retention."
        )

    return {
        "query": topic,
        "engine_used": used,
        "live_keywords": keywords,
        "niches": [custom_card] + [
            dict(n, opportunity_score=score_opportunity(n["demand"], n["competition"], n["faceless_fit"]))
            for n in CURATED_NICHES[:3]
        ],
        "strategist_note": ai_note,
    }
