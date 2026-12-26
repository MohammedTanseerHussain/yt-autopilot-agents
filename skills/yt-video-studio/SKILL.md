---
name: yt-video-studio
description: Render animated 3D perspective YouTube Shorts (1080x1920) or landscape demos (1920x1080) with free voiceover, SFX groove, and synced kinetic captions.
---

# YT Video Studio Skill

```python
from agents.voice_agent import synthesize_voice
from agents.video_studio_agent import render_3d_video
```
- Supports `edge` (free Microsoft neural TTS), `silent` (SFX + timed captions), `file` (bring your own WAV/MP3), and optional local `clone` weights in `voice_models/`.
- Outputs `H.264 + AAC 192k` MP4s ready for YouTube Shorts or desktop videos.
