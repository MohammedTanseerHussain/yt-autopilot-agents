# YT Autopilot Agents Studio

**Free, local-first YouTube automation skill agents with a 1-click web UI.**
Scout niches, generate outlier ideas & mobile-safe titles, write humanized scripts & validated SEO packs, synthesize free voiceovers, render **3D-perspective vertical Shorts (`1080×1920`) or widescreen explainers (`1920×1080`)**, and export YouTube-ready ZIP packs — all without mandatory paid APIs.

![License](https://img.shields.io/badge/license-MIT-f5b942) ![Python](https://img.shields.io/badge/python-3.10%2B-22d3ee) ![Cost](https://img.shields.io/badge/cost-%240%20free--first-34d399)

## Quickstart (2 Commands)

```bash
git clone https://github.com/MohammedTanseerHussain/yt-autopilot-agents.git
cd yt-autopilot-agents
pip install -r requirements.txt
python launch.py
```

- **Windows:** Double-click `start_ui.bat` after installing requirements (and make sure `ffmpeg` is installed: `winget install Gyan.FFmpeg`).
- **macOS / Linux:** Run `./start_ui.sh` (`brew install ffmpeg` / `sudo apt install ffmpeg`).
- Your browser opens automatically to `http://127.0.0.1:7860`.

## Architecture

```mermaid
flowchart LR
    U["Master Launcher (launch.py)"] --> UI["Local Web UI (127.0.0.1:7860)"]
    UI --> LLM["Free AI Router (Offline / Ollama / Gemini / Groq / OpenRouter)"]
    UI --> N["Niche Scout Agent"]
    UI --> I["Ideas, Hooks & Titles Agent"]
    UI --> S["Script, Humanizer & SEO Agent"]
    UI --> V["Free Voice Agent (Edge-TTS / WAV / Optional Clone)"]
    UI --> R["3D Video Studio Agent (OpenCV + Pillow + FFmpeg)"]
    UI --> P["Publish Pack Agent (1280x720 Thumbnail + ZIP)"]
```

## Free AI Providers (Zero Paid Bills Required)

| Provider | Cost | Setup |
|---|---|---|
| **Offline Built-In Engine** | Free | Works out of the box (default) |
| **Ollama (Local LLM)** | Free | Install Ollama locally (`http://127.0.0.1:11434`) |
| **Google Gemini Free Tier** | Free tier | Set `GEMINI_API_KEY` in `.env` or UI box |
| **Groq Free Tier** | Free tier | Set `GROQ_API_KEY` in `.env` or UI box |
| **OpenRouter Free Models** | Free models | Set `OPENROUTER_API_KEY` in `.env` or UI box |

## Included Skill Agents (`skills/`)

- `yt-autopilot` — Full 1-click end-to-end orchestrator
- `yt-niche-scout` — Free YouTube autocomplete queries + demand/competition/RPM scoring
- `yt-script-seo` — Frame-0 hooks, 10 ranked titles (`<=60` chars), AI-slop humanizer, chapter/tag validator
- `yt-video-studio` — 3D scrolling horizon grid, rotating wireframe prism, bokeh sparks, 3D tilted glass cards, 120 BPM groove + cinema SFX, and optional offline `faster-whisper` word-highlighted captions

## Optional Local Voice Cloning

Keep personal voice recordings and model weights out of Git. To use your own cloned voice offline, place compatible model files inside `voice_models/chatterbox-turbo-ONNX/` or drop any pre-recorded `.wav`/`.mp3` directly into the **Video Studio** tab (`Local Audio File` mode).

## Run Tests

```bash
python -m unittest discover -s tests -v
```

## Disclaimer

This tool automates research, scripting, rendering, and packaging locally. Always review generated facts, follow YouTube's **Inauthentic Content** and **Altered/Synthetic Content** policies, and never spam low-effort mass uploads.

## License

MIT License — see [LICENSE](LICENSE).
