from __future__ import annotations

import sys
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import create_batch


def story(number: int) -> dict:
    return {
        "topic": f"topic {number}",
        "title": f"title {number}",
        "hook": f"hook {number}",
        "scenes": [f"scene {number}"] * 6,
    }


class TopicLedgerTests(unittest.TestCase):
    def test_excludes_topics_recorded_in_all_time_ledger(self):
        bank = [story(i) for i in range(7)]
        ledger = [{"topic": "topic 0", "title": "title 0"}]
        with patch.object(create_batch, "STORIES", bank):
            selected = create_batch.select_stories(date(2026, 11, 30), [], ledger)
        self.assertEqual(len(selected), 6)
        self.assertNotIn("title 0", {item["title"] for item in selected})

    def test_excludes_old_tracker_titles_even_without_ledger_entry(self):
        bank = [story(i) for i in range(7)]
        history = [{"title": "title 1", "batch_date_ist": "2020-01-01"}]
        with patch.object(create_batch, "STORIES", bank):
            selected = create_batch.select_stories(date(2026, 11, 30), history, [])
        self.assertNotIn("title 1", {item["title"] for item in selected})

    def test_fails_closed_when_fewer_than_six_new_topics_remain(self):
        bank = [story(i) for i in range(7)]
        ledger = [{"topic": f"topic {i}", "title": f"title {i}"} for i in range(2)]
        with patch.object(create_batch, "STORIES", bank):
            with self.assertRaisesRegex(RuntimeError, "never-used stories remain"):
                create_batch.select_stories(date(2026, 11, 30), [], ledger)


if __name__ == "__main__":
    unittest.main()
