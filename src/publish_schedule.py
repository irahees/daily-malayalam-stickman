"""Choose a variable publishing time from complete channel audience-activity data.

CSV columns: day_of_week (Mon..Sun), hour_ist (8..22), activity_score (number).
The CSV must contain all 105 day/hour combinations. Empty, partial, invalid or
zero-only datasets fail closed; the scheduler never invents viewer activity.
"""
from __future__ import annotations
import csv
import math
import random
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
HOURS = range(8, 23)

def choose_publish_at(csv_path: str | Path, now: datetime | None = None) -> datetime:
    path = Path(csv_path)
    if not path.is_file():
        raise RuntimeError("audience activity CSV is missing; refusing to guess a posting time.")
    scores: dict[tuple[str, int], float] = {}
    with path.open(newline="", encoding="utf-8") as stream:
        reader = csv.DictReader(stream)
        if not {"day_of_week", "hour_ist", "activity_score"}.issubset(reader.fieldnames or []):
            raise RuntimeError("Audience activity CSV has an invalid header.")
        for row in reader:
            try:
                day = row.get("day_of_week", "").strip().title()[:3]
                hour = int(row.get("hour_ist", "-1"))
                score = float(row.get("activity_score", "nan"))
            except (TypeError, ValueError) as error:
                raise RuntimeError("Audience activity CSV contains a non-numeric hour or score.") from error
            if day not in DAYS or hour not in HOURS or not math.isfinite(score) or score < 0:
                raise RuntimeError("Audience activity CSV contains an invalid row.")
            key = (day, hour)
            if key in scores:
                raise RuntimeError("Audience activity CSV contains duplicate day/hour rows.")
            scores[key] = score
    expected = {(day, hour) for day in DAYS for hour in HOURS}
    if set(scores) != expected:
        missing = len(expected - set(scores))
        raise RuntimeError(f"Audience activity data is incomplete; missing {missing} of 105 day/hour entries.")
    now = (now or datetime.now(IST)).astimezone(IST)
    candidates = []
    for offset in range(1, 8):
        date = now + timedelta(days=offset)
        day = date.strftime("%a")
        for hour in HOURS:
            score = scores[(day, hour)]
            candidate = date.replace(hour=hour, minute=0, second=0, microsecond=0)
            if candidate > now and score > 0:
                candidates.append((score, candidate))
    if not candidates:
        raise RuntimeError("No positive future audience-activity slots found.")
    candidates.sort(key=lambda item: item[0], reverse=True)
    cutoff = candidates[0][0] * 0.90
    best = [slot for score, slot in candidates if score >= cutoff]
    return random.SystemRandom().choice(best)
