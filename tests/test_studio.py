import json
import pathlib
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request
import zipfile

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import launch
from agents.publisher_agent import build_publish_pack, make_thumbnail
from agents.video_studio_agent import group_caption_words, render_3d_video


class StudioTests(unittest.TestCase):
    def test_caption_word_merge(self) -> None:
        chunks = group_caption_words([(" Build", 0.0, 0.2), (" $5", 0.2, 0.5), (",800.", 0.5, 0.8), (" Next", 0.9, 1.1)])
        self.assertEqual([w for w, _, _ in chunks[0].words], ["Build", "$5,800."])
        self.assertEqual([w for w, _, _ in chunks[1].words], ["Next"])

    def test_thumbnail_is_1280x720_under_2mb(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = make_thumbnail("Free AI YouTube Studio", out_path=pathlib.Path(td) / "thumb.jpg")
            self.assertTrue(p.exists())
            self.assertLess(p.stat().st_size, 2 * 1024 * 1024)
            with Image.open(p) as im:
                self.assertEqual(im.size, (1280, 720))

    def test_3d_video_render_and_publish_pack(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            mp4 = pathlib.Path(td) / "demo_short.mp4"
            res = render_3d_video(
                title="Free YT Agents Demo",
                script_text="One command opens a free AI YouTube studio! Pick a niche, write your script, and render 3D video fast!",
                audio_path=None,
                aspect="9:16",
                out_path=mp4,
            )
            self.assertTrue(mp4.exists())
            self.assertGreater(res["size_bytes"], 50_000)
            probe = subprocess.run(
                ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate", "-of", "csv=p=0", str(mp4)],
                capture_output=True, text=True, check=True,
            )
            self.assertIn("1080,1920,30/1", probe.stdout.strip())

            pack = build_publish_pack("Demo Title", "Desc #a #b #c", ["yt", "ai"], video_path=str(mp4))
            zp = pathlib.Path(pack["pack_path"])
            self.assertTrue(zp.exists())
            with zipfile.ZipFile(zp, "r") as zf:
                names = set(zf.namelist())
                self.assertIn("seo_pack.md", names)
                self.assertIn("upload_checklist.json", names)
                self.assertIn("demo_short.mp4", names)
            # Clean test pack & thumbnail from outputs/
            zp.unlink(missing_ok=True)
            pathlib.Path(pack["thumbnail_path"]).unlink(missing_ok=True)

    def test_http_ui_and_api_endpoints(self) -> None:
        server = launch.ReusableThreadingServer(("127.0.0.1", 0), launch.StudioHandler)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            html = opener.open(f"http://127.0.0.1:{port}/", timeout=5).read().decode("utf-8")
            self.assertIn("YT Autopilot Agents Studio", html)

            st = json.loads(opener.open(f"http://127.0.0.1:{port}/api/status", timeout=5).read().decode("utf-8"))
            self.assertTrue(st["ok"])
            self.assertTrue(st["providers"]["offline"]["ready"])

            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/script",
                data=json.dumps({"topic": "AI Tools", "provider": "offline"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            data = json.loads(opener.open(req, timeout=5).read().decode("utf-8"))
            self.assertTrue(data["seo_validation"]["valid"])
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
