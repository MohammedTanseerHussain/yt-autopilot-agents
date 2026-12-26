---
name: yt-script-seo
description: Write human-sounding YouTube scripts, 3 Frame-0 hooks, 10 mobile-safe titles (<=60 chars), and validated SEO descriptions with chapters and tags.
---

# YT Script & SEO Skill

```python
from agents.idea_hook_agent import run_idea_hook_agent, humanize_text
from agents.script_seo_agent import run_script_seo_agent
```
- Strips em dashes and stock AI buzzwords via `humanize_text`.
- Validates title length (`<=60` phone cutoff), ordered `0:00` chapters (`>=10s`), 3 hashtags, and tags (`<=500` chars).
