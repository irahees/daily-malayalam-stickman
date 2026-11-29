import csv
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class BilingualStoryBankTests(unittest.TestCase):
    def test_bank_has_unique_ids_and_topics(self):
        bank = json.loads((ROOT / "data" / "bilingual_story_bank.json").read_text(encoding="utf-8"))
        stories = bank["stories"]
        ids = [item["topic_id"] for item in stories]
        topics = [" ".join(item["topic"].casefold().split()) for item in stories]
        self.assertGreaterEqual(len(stories), 10)
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(topics), len(set(topics)))

    def test_each_topic_has_six_scenes_in_both_languages(self):
        bank = json.loads((ROOT / "data" / "bilingual_story_bank.json").read_text(encoding="utf-8"))
        for story in bank["stories"]:
            for language in ("ml", "en"):
                self.assertTrue(story[language]["title"].strip())
                scenes = story[language]["scenes"]
                self.assertEqual(len(scenes), 6, story["topic_id"])
                self.assertTrue(all(isinstance(scene, str) and scene.strip() for scene in scenes))

    def test_new_topics_are_not_in_historical_ledger(self):
        bank = json.loads((ROOT / "data" / "bilingual_story_bank.json").read_text(encoding="utf-8"))
        with (ROOT / "topics.csv").open(newline="", encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        used = {" ".join(row["topic"].casefold().split()) for row in rows}
        for story in bank["stories"]:
            self.assertNotIn(" ".join(story["topic"].casefold().split()), used)

if __name__ == "__main__":
    unittest.main()
