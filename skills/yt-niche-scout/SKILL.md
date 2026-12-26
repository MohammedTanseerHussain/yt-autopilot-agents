---
name: yt-niche-scout
description: Score profitable YouTube niches, fetch free YouTube autocomplete queries, and estimate monetization fit using no paid SEO tools.
---

# YT Niche Scout Skill

Run from Python or the **Niche Scout** tab in `launch.py`:
```python
from agents.niche_scout import run_niche_scout
print(run_niche_scout("AI automation tools"))
```
- Uses public YouTube autocomplete (`suggestqueries.google.com`) with safe offline fallbacks.
- Scores opportunity (`0-100`) from Demand, Competition, and Faceless Ease.
