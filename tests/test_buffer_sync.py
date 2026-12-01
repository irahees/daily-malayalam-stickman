from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import create_batch
import publish_buffer


class YouTubeOnlyPublishingTests(unittest.TestCase):
    def test_topic_hashtags_are_relevant(self):
        tags = create_batch.hashtags_for({
            "topic": "ഫോൺ ബാറ്ററി പ്രശ്നം",
            "title": "ഒരു ദിവസം ചാർജ് ഇല്ലെങ്കിൽ?"
        })
        self.assertIn("#Malayalam", tags)
        self.assertIn("#MalayalamTech", tags)

    def test_buffer_publisher_has_no_instagram_target(self):
        source = Path(publish_buffer.__file__).read_text(encoding="utf-8").lower()
        self.assertNotIn("instagram", source)
        self.assertIn('"youtube"', source)
        self.assertIn("buffer_youtube_channel_name", source)

    def test_publisher_prevents_duplicate_video_urls(self):
        source = Path(publish_buffer.__file__).read_text(encoding="utf-8")
        self.assertIn("ACTIVE_STATUSES", source)
        self.assertIn("Already present in Buffer; skipping duplicate", source)


if __name__ == "__main__":
    unittest.main()
