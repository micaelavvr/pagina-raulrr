"""Pruebas locales sin acceder a YouTube ni instalar yt-dlp."""
import importlib.util
import sys
import types
import unittest
from pathlib import Path

if "yt_dlp" not in sys.modules:
    sys.modules["yt_dlp"] = types.ModuleType("yt_dlp")

SPEC = importlib.util.spec_from_file_location("actualizar_videos", Path(__file__).with_name("actualizar_videos.py"))
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


class VideoAutomationTests(unittest.TestCase):
    def test_atom_feed_extracts_and_sorts_newest_first(self):
        example = '''<feed xmlns="http://www.w3.org/2005/Atom"
           xmlns:yt="http://www.youtube.com/xml/schemas/2015">
           <entry><yt:videoId>aaaaaaaaaaa</yt:videoId><title>Antiguo</title><published>2026-11-01T10:00:00+00:00</published></entry>
           <entry><yt:videoId>bbbbbbbbbbb</yt:videoId><title>Nuevo</title><published>2026-11-03T10:00:00+00:00</published></entry>
           </feed>'''
        result = module.parse_feed(example)
        self.assertEqual([item["video_id"] for item in result], ["bbbbbbbbbbb", "aaaaaaaaaaa"])

    def test_resolves_channel_id(self):
        self.assertEqual(module.extract_channel_id('"externalId":"UC' + "a" * 22 + '"'), 'UC' + "a" * 22)

    def test_rejects_shorts_and_live(self):
        self.assertFalse(module.is_eligible_metadata({"duration": 60, "live_status": "not_live"}, 181))
        self.assertFalse(module.is_eligible_metadata({"duration": 180, "live_status": "not_live"}, 181))
        self.assertFalse(module.is_eligible_metadata({"duration": 900, "live_status": "is_live"}, 181))
        self.assertFalse(module.is_eligible_metadata({"duration": 900, "live_status": "is_upcoming"}, 181))
        self.assertFalse(module.is_eligible_metadata({"duration": None, "live_status": "not_live"}, 181))
        self.assertFalse(module.is_eligible_metadata({"duration": 600, "playable_in_embed": False}, 181))

    def test_accepts_regular_video_and_finished_live(self):
        self.assertTrue(module.is_eligible_metadata({"duration": 181, "live_status": "not_live"}, 181))
        self.assertTrue(module.is_eligible_metadata({"duration": 1800, "live_status": "was_live"}, 181))


if __name__ == "__main__":
    unittest.main()
