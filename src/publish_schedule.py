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


def choose_publish_pair(
    malayalam_csv: str | Path,
    english_csv: str | Path,
    now: datetime | None = None,
) -> tuple[datetime, datetime]:
    """Choose same-date channel slots from both real datasets, at least four hours apart."""
    def read_scores(path: str | Path) -> dict[tuple[str, int], float]:
        source = Path(path)
        if not source.is_file():
            raise RuntimeError(f"Audience activity CSV is missing: {source}")
        scores: dict[tuple[str, int], float] = {}
        with source.open(newline="", encoding="utf-8") as stream:
            reader = csv.DictReader(stream)
            if not {"day_of_week", "hour_ist", "activity_score"}.issubset(reader.fieldnames or []):
                raise RuntimeError(f"Audience activity CSV has an invalid header: {source}")
            for row in reader:
                try:
                    day = row["day_of_week"].strip().title()[:3]
                    hour = int(row["hour_ist"])
                    score = float(row["activity_score"])
                except (KeyError, TypeError, ValueError) as error:
                    raise RuntimeError(f"Audience activity CSV contains invalid data: {source}") from error
                if day not in DAYS or hour not in HOURS or not math.isfinite(score) or score < 0:
                    raise RuntimeError(f"Audience activity CSV contains an invalid row: {source}")
                key = (day, hour)
                if key in scores:
                    raise RuntimeError(f"Audience activity CSV contains duplicate day/hour rows: {source}")
                scores[key] = score
        expected = {(day, hour) for day in DAYS for hour in HOURS}
        if set(scores) != expected:
            raise RuntimeError(f"{source} is incomplete: missing {len(expected - set(scores))} of 105 day/hour entries.")
        if not any(scores.values()):
            raise RuntimeError(f"{source} contains no real positive audience-activity scores.")
        return scores

    ml_scores = read_scores(malayalam_csv)
    en_scores = read_scores(english_csv)
    current = (now or datetime.now(IST)).astimezone(IST)
    pairs: list[tuple[float, datetime, datetime]] = []
    for offset in range(1, 8):
        day = (current + timedelta(days=offset)).date()
        day_name = day.strftime("%a")
        for ml_hour in HOURS:
            ml_score = ml_scores[(day_name, ml_hour)]
            if ml_score <= 0:
                continue
            ml_slot = datetime(day.year, day.month, day.day, ml_hour, 0, tzinfo=IST)
            for en_hour in HOURS:
                en_score = en_scores[(day_name, en_hour)]
                if en_score <= 0 or abs(ml_hour - en_hour) < 4:
                    continue
                en_slot = datetime(day.year, day.month, day.day, en_hour, 0, tzinfo=IST)
                pairs.append((ml_score * en_score, ml_slot, en_slot))
    if not pairs:
        raise RuntimeError("No same-day pair of real audience-derived slots at least four hours apart.")
    pairs.sort(key=lambda item: item[0], reverse=True)
    cutoff = pairs[0][0] * 0.90
    best = [item for item in pairs if item[0] >= cutoff]
    _, ml_slot, en_slot = random.SystemRandom().choice(best)
    return ml_slot, en_slot
