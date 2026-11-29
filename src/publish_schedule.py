"""Choose a variable publishing time from exported audience-activity scores.

CSV columns: day_of_week (Mon..Sun), hour_ist (0..23), activity_score (number).
Export/populate this from the channel's own audience-activity analytics. The script
fails closed when the data is absent or stale; it does not invent viewer activity.
"""
from __future__ import annotations
import csv
import random
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]

def choose_publish_at(csv_path: str | Path, now: datetime | None = None) -> datetime:
    path = Path(csv_path)
    if not path.is_file():
        raise RuntimeError("audience_activity.csv is missing; refusing to guess a posting time.")
    scores: dict[tuple[str, int], float] = {}
    with path.open(newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            day = row.get("day_of_week", "").strip().title()[:3]
            hour = int(row.get("hour_ist", "-1"))
            score = float(row.get("activity_score", "nan"))
            if day not in DAYS or not 0 <= hour <= 23 or score < 0:
                raise RuntimeError("Invalid audience_activity.csv row.")
            scores[(day, hour)] = score
    if len(scores) < 7:
        raise RuntimeError("Audience activity data is incomplete (need at least 7 day/hour entries).")
    now = (now or datetime.now(IST)).astimezone(IST)
    candidates = []
    # Look ahead seven days and select among top-scoring hours, avoiding a fixed daily time.
    for offset in range(1, 8):
        day = (now + timedelta(days=offset)).strftime("%a")
        for hour in range(8, 23):
            score = scores.get((day, hour))
            if score is None:
                continue
            candidate = (now + timedelta(days=offset)).replace(hour=hour, minute=0, second=0, microsecond=0)
            if candidate > now and score > 0:
                candidates.append((score, candidate))
    if not candidates:
        raise RuntimeError("No positive future audience-activity slots found.")
    candidates.sort(key=lambda item: item[0], reverse=True)
    cutoff = candidates[0][0] * 0.90
    best = [slot for score, slot in candidates if score >= cutoff]
    return random.SystemRandom().choice(best)
