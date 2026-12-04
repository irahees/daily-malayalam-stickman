from __future__ import annotations

import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import create_batch
import create_brief


class DailyBatchTests(unittest.TestCase):
    def test_story_bank_has_unique_topics_and_titles(self):
        stories = create_brief.STORIES
        self.assertGreaterEqual(len(stories), create_batch.BATCH_SIZE)
        self.assertEqual(len({story["topic"] for story in stories}), len(stories))
        self.assertEqual(len({story["title"] for story in stories}), len(stories))

    def test_eight_six_video_batches_do_not_repeat(self):
        first_day = date(2026, 11, 15)
        tracker_rows = []
        all_titles = []
        for offset in range(len(create_brief.STORIES) // create_batch.BATCH_SIZE):
            day = first_day + timedelta(days=offset)
            selected = create_batch.select_stories(day, tracker_rows, [])
            batch = [story["title"] for story in selected]
            self.assertEqual(len(batch), create_batch.BATCH_SIZE)
            self.assertEqual(len(set(batch)), create_batch.BATCH_SIZE)
            all_titles.extend(batch)
            tracker_rows.extend(
                {"batch_date_ist": day.isoformat(), "title": title}
                for title in batch
            )
        self.assertEqual(len(all_titles), len(create_brief.STORIES))
        self.assertEqual(len(set(all_titles)), len(create_brief.STORIES))

    def test_fails_closed_after_all_topics_are_used(self):
        tracker_rows = [
            {"batch_date_ist": "2026-11-15", "title": story["title"]}
            for story in create_brief.STORIES
        ]
        with self.assertRaisesRegex(RuntimeError, "never-used stories remain"):
            create_batch.select_stories(date(2026, 11, 30), tracker_rows, [])

    def test_old_tracker_titles_are_never_reused(self):
        tracker_rows = [
            {"batch_date_ist": "2020-01-01", "title": create_brief.STORIES[0]["title"]}
        ]
        selected = create_batch.select_stories(date(2026, 11, 30), tracker_rows, [])
        titles = {story["title"] for story in selected}
        self.assertEqual(len(titles), create_batch.BATCH_SIZE)
        self.assertNotIn(create_brief.STORIES[0]["title"], titles)

    def test_topic_ledger_blocks_old_topics_and_titles(self):
        story = create_brief.STORIES[0]
        ledger = [{"topic": story["topic"], "title": story["title"]}]
        selected = create_batch.select_stories(date(2026, 11, 30), [], ledger)
        titles = {item["title"] for item in selected}
        self.assertEqual(len(titles), create_batch.BATCH_SIZE)
        self.assertNotIn(story["title"], titles)


if __name__ == "__main__":
    unittest.main()
