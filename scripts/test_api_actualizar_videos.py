import unittest
from actualizar_videos import duration_seconds, valid_video


class TestVideos(unittest.TestCase):
    def setUp(self):
        self.channel = "UC" + "X" * 22
        self.normal = {
            "snippet": {"channelId": self.channel, "liveBroadcastContent": "none"},
            "contentDetails": {"duration": "PT17M48S"},
            "status": {"privacyStatus": "public", "embeddable": True, "uploadStatus": "processed"},
        }

    def test_duration(self):
        self.assertEqual(duration_seconds("PT1H2M3S"), 3723)
        self.assertEqual(duration_seconds("PT2M59S"), 179)
        self.assertEqual(duration_seconds("BAD"), 0)

    def test_normal(self):
        self.assertTrue(valid_video(self.normal, channel_id=self.channel, min_seconds=181))

    def test_short(self):
        video = {**self.normal, "contentDetails": {"duration": "PT2M59S"}}
        self.assertFalse(valid_video(video, channel_id=self.channel, min_seconds=181))

    def test_live_active(self):
        video = {**self.normal, "liveStreamingDetails": {"actualStartTime": "2026-12-14T11:00:00Z"}}
        self.assertFalse(valid_video(video, channel_id=self.channel, min_seconds=181))

    def test_not_embeddable(self):
        video = {**self.normal, "status": {"embeddable": False}}
        self.assertFalse(valid_video(video, channel_id=self.channel, min_seconds=181))

    def test_other_channel(self):
        self.assertFalse(valid_video(self.normal, channel_id="UC" + "Y" * 22, min_seconds=181))


if __name__ == "__main__":
    unittest.main()
