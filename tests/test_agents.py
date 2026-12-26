import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agents.idea_hook_agent import check_title, humanize_text, run_idea_hook_agent
from agents.llm_router import generate_text, provider_status
from agents.niche_scout import run_niche_scout, score_opportunity
from agents.script_seo_agent import run_script_seo_agent, validate_seo_pack


class AgentsTests(unittest.TestCase):
    def test_niche_scout_curated_and_custom_offline(self) -> None:
        base = run_niche_scout("", provider="offline")
        self.assertGreaterEqual(len(base["niches"]), 4)
        self.assertGreaterEqual(score_opportunity(90, 50, 95), 75)

        custom = run_niche_scout("free python automation", provider="offline")
        self.assertEqual(custom["query"], "free python automation")
        self.assertGreaterEqual(len(custom["live_keywords"]), 4)
        self.assertTrue(custom["strategist_note"])

    def test_humanizer_strips_em_dashes_and_buzzwords(self) -> None:
        dirty = "We leverage cutting-edge tools — to unlock seamless synergy!"
        res = humanize_text(dirty)
        self.assertNotIn("—", res["text"])
        self.assertIn("use", res["text"].lower())
        self.assertLess(res["human_score"], 100)
        self.assertGreaterEqual(len(res["flagged"]), 3)

    def test_idea_hook_titles_are_mobile_safe(self) -> None:
        res = run_idea_hook_agent("AI YouTube Agents", provider="offline")
        self.assertEqual(len(res["ideas"]), 5)
        self.assertGreaterEqual(len(res["hooks"]), 3)
        self.assertEqual(len(res["titles"]), 10)
        for t in res["titles"]:
            self.assertLessEqual(t["length"], 60, f"Title exceeds 60 chars: {t['title']}")
            self.assertTrue(check_title(t["title"])["mobile_safe"])

    def test_script_seo_agent_passes_validation_and_has_no_slop(self) -> None:
        res = run_script_seo_agent(
            "YouTube Automation",
            repo_url="https://github.com/example/yt-autopilot-agents",
            store_url="https://www.getsauce.in/tanseerh",
            provider="offline",
        )
        self.assertTrue(res["seo_validation"]["valid"], f"SEO issues: {res['seo_validation']['issues']}")
        self.assertEqual(res["human_score"], 100)
        self.assertIn("github.com/example/yt-autopilot-agents", res["description"])
        self.assertIn("0:00", res["description"])

        bad = validate_seo_pack("Too short description", ["tag1"], ["missingkw"])
        self.assertFalse(bad["valid"])

    def test_llm_router_safe_offline_fallback(self) -> None:
        txt, status = generate_text("hi", provider="gemini", api_key="")
        self.assertIsNone(txt)
        self.assertIn("offline", status)
        st = provider_status()
        self.assertTrue(st["offline"]["ready"])


if __name__ == "__main__":
    unittest.main()
