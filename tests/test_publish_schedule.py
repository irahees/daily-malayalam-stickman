from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zoneinfo import ZoneInfo

from src.publish_schedule import choose_publish_at, choose_publish_pair

IST = ZoneInfo("Asia/Kolkata")

class PublishScheduleTests(unittest.TestCase):
    def test_scheduler_uses_high_activity_future_slot(self):
        with TemporaryDirectory() as tmp:
            csv = Path(tmp) / "audience_activity.csv"
            rows = ["day_of_week,hour_ist,activity_score"]
            for day in ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]:
                for hour in range(8, 23):
                    rows.append(f"{day},{hour},{100 if hour == 20 else 20}")
            csv.write_text("\n".join(rows) + "\n", encoding="utf-8")
            now = datetime(2026, 11, 29, 10, 0, tzinfo=IST)
            selected = choose_publish_at(csv, now=now)
            self.assertIsNotNone(selected.tzinfo)
            self.assertGreater(selected, now)
            self.assertEqual(selected.hour, 20)


    def test_pair_uses_same_day_real_activity_and_four_hour_gap(self):
        with TemporaryDirectory() as tmp:
            ml = Path(tmp) / "ml.csv"
            en = Path(tmp) / "en.csv"
            rows_ml = ["day_of_week,hour_ist,activity_score"]
            rows_en = ["day_of_week,hour_ist,activity_score"]
            for day in ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]:
                for hour in range(8, 23):
                    rows_ml.append(f"{day},{hour},{100 if hour == 18 else 1}")
                    rows_en.append(f"{day},{hour},{100 if hour == 12 else 1}")
            ml.write_text("\\n".join(rows_ml) + "\\n", encoding="utf-8")
            en.write_text("\\n".join(rows_en) + "\\n", encoding="utf-8")
            now = datetime(2026, 11, 29, 10, 0, tzinfo=IST)
            ml_slot, en_slot = choose_publish_pair(ml, en, now=now)
            self.assertEqual(ml_slot.date(), en_slot.date())
            self.assertGreaterEqual(abs((ml_slot - en_slot).total_seconds()), 4 * 3600)
            self.assertGreater(ml_slot, now)
            self.assertGreater(en_slot, now)

    def test_scheduler_fails_closed_when_data_missing(self):
        with TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(RuntimeError, "missing"):
                choose_publish_at(Path(tmp) / "missing.csv")

    def test_scheduler_fails_when_activity_data_is_incomplete(self):
        with TemporaryDirectory() as tmp:
            csv = Path(tmp) / "audience_activity.csv"
            csv.write_text("day_of_week,hour_ist,activity_score\nMon,20,5\n", encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "incomplete"):
                choose_publish_at(csv, now=datetime(2026, 11, 29, 10, 0, tzinfo=IST))

if __name__ == "__main__":
    unittest.main()
