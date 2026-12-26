#!/usr/bin/env python3
"""
Master 1-Click Launcher for YT Autopilot Agents Studio.
Starts a local zero-dependency web server on http://127.0.0.1:7860 and opens your browser.

Usage:
  python launch.py
  python launch.py --port 7860 --no-browser
"""

from __future__ import annotations

import argparse
import http.server
import json
import mimetypes
import os
import pathlib
import re
import socketserver
import subprocess
import sys
import threading
import urllib.parse
import webbrowser
from typing import Any

from agents.config import AUDIO_DIR, OUTPUT_DIR, PACK_DIR, RUNS_DIR, THUMB_DIR, UI_DIR, VIDEO_DIR
from agents.idea_hook_agent import humanize_text, run_idea_hook_agent
from agents.llm_router import provider_status
from agents.niche_scout import run_niche_scout
from agents.pipeline import run_autopilot
from agents.publisher_agent import build_publish_pack
from agents.script_seo_agent import run_script_seo_agent
from agents.video_studio_agent import render_3d_video
from agents.voice_agent import EDGE_VOICES, synthesize_voice

MEDIA_ROOTS = {
    "videos": VIDEO_DIR,
    "audio": AUDIO_DIR,
    "thumbnails": THUMB_DIR,
    "packs": PACK_DIR,
}


class ReusableThreadingServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def _recent_runs(limit: int = 8) -> list[dict[str, Any]]:
    files = sorted(RUNS_DIR.glob("run_*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:limit]
    out: list[dict[str, Any]] = []
    for fp in files:
        try:
            d = json.loads(fp.read_text(encoding="utf-8"))
            out.append({
                "run_id": d.get("run_id", fp.stem),
                "topic": d.get("topic", ""),
                "elapsed_sec": d.get("elapsed_sec", 0),
                "video": d.get("video", {}).get("filename"),
                "pack": d.get("publish_pack", {}).get("pack_filename"),
            })
        except Exception:
            continue
    return out


class StudioHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: Any) -> None:
        return  # Keep terminal clean

    def _send_json(self, payload: dict[str, Any], status: int = 200) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        raw = self.rfile.read(min(length, 2 * 1024 * 1024))
        return json.loads(raw.decode("utf-8"))

    def _serve_file_with_range(self, file_path: pathlib.Path, download: bool = False) -> None:
        size = file_path.stat().st_size
        ctype = mimetypes.guess_type(str(file_path))[0] or "application/octet-stream"
        range_hdr = self.headers.get("Range")
        start, end = 0, size - 1
        status = 200

        if range_hdr:
            m = re.match(r"bytes=(\d*)-(\d*)", range_hdr)
            if m:
                s_str, e_str = m.groups()
                if s_str:
                    start = int(s_str)
                if e_str:
                    end = min(size - 1, int(e_str))
                if start <= end < size:
                    status = 206

        length = max(0, end - start + 1)
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        if download:
            self.send_header("Content-Disposition", f'attachment; filename="{file_path.name}"')
        self.end_headers()

        with open(file_path, "rb") as fp:
            fp.seek(start)
            remaining = length
            while remaining > 0:
                chunk = fp.read(min(65536, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path in ("/", "/index.html"):
            index = UI_DIR / "index.html"
            if not index.exists():
                self._send_json({"error": "ui/index.html missing"}, status=500)
                return
            data = index.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        if path == "/api/status":
            self._send_json({
                "ok": True,
                "providers": provider_status(),
                "edge_voices": [{"id": vid, "label": lbl} for vid, lbl in EDGE_VOICES],
                "recent_runs": _recent_runs(),
                "output_dir": str(OUTPUT_DIR),
                "outputs": {
                    "videos": sorted([p.name for p in VIDEO_DIR.glob("*.mp4")], reverse=True)[:12],
                    "thumbnails": sorted([p.name for p in THUMB_DIR.glob("*.*")], reverse=True)[:12],
                    "packs": sorted([p.name for p in PACK_DIR.glob("*.zip")], reverse=True)[:12],
                },
            })
            return

        if path.startswith("/media/"):
            parts = [p for p in path.split("/") if p]
            if len(parts) != 3 or parts[1] not in MEDIA_ROOTS:
                self._send_json({"error": "Invalid media path"}, status=404)
                return
            root = MEDIA_ROOTS[parts[1]].resolve()
            safe_name = pathlib.Path(urllib.parse.unquote(parts[2])).name
            target = (root / safe_name).resolve()
            if not target.is_relative_to(root) or not target.exists():
                self._send_json({"error": "File not found"}, status=404)
                return
            dl = qs.get("download", ["0"])[0] == "1"
            self._serve_file_with_range(target, download=dl)
            return

        self._send_json({"error": "Not found"}, status=404)

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        try:
            body = self._read_json()
            prov = str(body.get("provider", "offline"))
            api_key = str(body.get("api_key", "")).strip() or None
            model = str(body.get("model", "")).strip() or None
            ollama_url = str(body.get("ollama_url", "http://127.0.0.1:11434"))

            if path == "/api/niche":
                res = run_niche_scout(str(body.get("interest", "")), provider=prov, api_key=api_key, model=model, ollama_url=ollama_url)
                self._send_json(res)
                return

            if path == "/api/ideas":
                res = run_idea_hook_agent(str(body.get("topic", "")), provider=prov, api_key=api_key, model=model, ollama_url=ollama_url)
                self._send_json(res)
                return

            if path == "/api/script":
                res = run_script_seo_agent(
                    str(body.get("topic", "")),
                    repo_url=str(body.get("repo_url", "")),
                    store_url=str(body.get("store_url", "")),
                    provider=prov,
                    api_key=api_key,
                    model=model,
                    ollama_url=ollama_url,
                )
                self._send_json(res)
                return

            if path == "/api/humanize":
                self._send_json(humanize_text(str(body.get("text", ""))))
                return

            if path == "/api/video":
                title = str(body.get("title", "YT Autopilot Demo"))
                script = str(body.get("script", "")).strip()
                if not script:
                    self._send_json({"error": "Script text is required"}, status=400)
                    return
                v_res = synthesize_voice(
                    script,
                    engine=str(body.get("voice_engine", "edge")),
                    edge_voice=str(body.get("edge_voice", "en-US-AndrewMultilingualNeural")),
                    voice_file=str(body.get("voice_file", "")).strip() or None,
                )
                audio_p = pathlib.Path(v_res["audio_path"]) if v_res.get("audio_path") else None
                vid_res = render_3d_video(
                    title=title,
                    script_text=script,
                    audio_path=audio_p,
                    aspect=str(body.get("aspect", "9:16")),
                    brand_label=str(body.get("brand_label", "YT AUTOPILOT AGENTS")),
                )
                vid_res["url"] = f"/media/videos/{vid_res['filename']}"
                vid_res["voice"] = v_res
                self._send_json(vid_res)
                return

            if path == "/api/pack":
                tags_raw = body.get("tags", [])
                tags = tags_raw if isinstance(tags_raw, list) else [t.strip() for t in str(tags_raw).split(",") if t.strip()]
                vid_name = str(body.get("video_filename", "")).strip()
                vid_path = str((VIDEO_DIR / pathlib.Path(vid_name).name)) if vid_name else None
                pack_res = build_publish_pack(
                    title=str(body.get("title", "YouTube Video")),
                    description=str(body.get("description", "")),
                    tags=tags,
                    video_path=vid_path,
                    thumb_headline=str(body.get("thumb_headline", "")) or None,
                )
                pack_res["thumbnail_url"] = f"/media/thumbnails/{pack_res['thumbnail_filename']}"
                pack_res["pack_url"] = f"/media/packs/{pack_res['pack_filename']}?download=1"
                self._send_json(pack_res)
                return

            if path == "/api/autopilot":
                rec = run_autopilot(
                    topic=str(body.get("topic", "Free AI YouTube Automation")),
                    provider=prov,
                    api_key=api_key,
                    model=model,
                    voice_engine=str(body.get("voice_engine", "edge")),
                    edge_voice=str(body.get("edge_voice", "en-US-AndrewMultilingualNeural")),
                    aspect=str(body.get("aspect", "9:16")),
                    repo_url=str(body.get("repo_url", "")),
                    store_url=str(body.get("store_url", "")),
                )
                rec["video"]["url"] = f"/media/videos/{rec['video']['filename']}"
                rec["publish_pack"]["thumbnail_url"] = f"/media/thumbnails/{rec['publish_pack']['thumbnail_filename']}"
                rec["publish_pack"]["pack_url"] = f"/media/packs/{rec['publish_pack']['pack_filename']}?download=1"
                self._send_json(rec)
                return

            if path == "/api/open-folder":
                if os.getenv("YT_NO_DESKTOP") != "1":
                    if sys.platform == "win32":
                        subprocess.Popen(["explorer", str(OUTPUT_DIR)])
                    elif sys.platform == "darwin":
                        subprocess.Popen(["open", str(OUTPUT_DIR)])
                    else:
                        subprocess.Popen(["xdg-open", str(OUTPUT_DIR)])
                self._send_json({"ok": True, "output_dir": str(OUTPUT_DIR)})
                return

            self._send_json({"error": f"Unknown endpoint: {path}"}, status=404)
        except Exception as exc:
            self._send_json({"error": str(exc)}, status=500)


def main() -> int:
    parser = argparse.ArgumentParser(description="Launch the YT Autopilot Agents Studio Web UI.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default 127.0.0.1)")
    parser.add_argument("--port", type=int, default=7860, help="Bind port (default 7860)")
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open browser tab")
    args = parser.parse_args()

    url = f"http://{args.host}:{args.port}"
    server = ReusableThreadingServer((args.host, args.port), StudioHandler)
    print(f"========================================================", flush=True)
    print(f"  YT Autopilot Agents Studio running at: {url}", flush=True)
    print(f"  Outputs saved to: {OUTPUT_DIR}", flush=True)
    print(f"  Press Ctrl+C to stop.", flush=True)
    print(f"========================================================", flush=True)

    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down cleanly...")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
