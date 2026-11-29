from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from src.publish_schedule import choose_publish_at

IST = ZoneInfo("Asia/Kolkata")

def test_scheduler_uses_high_activity_future_slot(tmp_path: Path):
    csv = tmp_path / "audience_activity.csv"
    rows = ["day_of_week,hour_ist,activity_score"]
    for day in ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]:
        for hour in range(8, 23):
            rows.append(f"{day},{hour},{100 if hour == 20 else 20}")
    csv.write_text("\n".join(rows) + "\n", encoding="utf-8")
    now = datetime(2026, 11, 29, 10, 0, tzinfo=IST)
    selected = choose_publish_at(csv, now=now)
    assert selected.tzinfo is not None
    assert selected > now
    assert selected.hour == 20

def test_scheduler_fails_closed_when_data_missing(tmp_path: Path):
    with pytest.raises(RuntimeError, match="missing"):
        choose_publish_at(tmp_path / "missing.csv")

def test_scheduler_fails_when_activity_data_is_incomplete(tmp_path: Path):
    csv = tmp_path / "audience_activity.csv"
    csv.write_text("day_of_week,hour_ist,activity_score\nMon,20,5\n", encoding="utf-8")
    with pytest.raises(RuntimeError, match="incomplete"):
        choose_publish_at(csv, now=datetime(2026, 11, 29, 10, 0, tzinfo=IST))
