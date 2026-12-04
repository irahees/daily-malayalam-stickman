from __future__ import annotations

import csv
import json
import shutil
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from create_brief import STORIES
from extra_stories import EXTRA_STORIES

STORIES.extend(EXTRA_STORIES)
import create_video

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
BATCH = OUT / "batch"
TRACKER = ROOT / "tracking" / "07_tracker.csv"
TOPICS_FILE = ROOT / "topics.csv"
BATCH_SIZE = 6
IST = ZoneInfo("Asia/Kolkata")
TRACKER_COLUMNS = [
    "batch_date_ist", "video", "platform", "title",
    "scheduled_date_ist", "scheduled_time_ist", "status", "buffer_post_id",
    "views", "watch_time_seconds", "average_watch_time_seconds", "reach",
    "shares", "sends", "saves", "follows", "notes",
]
TOPIC_COLUMNS = ["topic", "title", "batch_date_ist", "video"]


def hashtags_for(story: dict) -> list[str]:
    text = " ".join((str(story.get("topic", "")), str(story.get("title", "")))).lower()
    tags = ["#Malayalam", "#MalayalamShorts", "#Kerala"]
    if any(word in text for word in ("ഫോൺ", "ബാറ്ററി", "ഇന്റർനെറ്റ്", "മൊബൈൽ", "ഡിജിറ്റൽ")):
        tags.append("#MalayalamTech")
    elif any(word in text for word in ("മഴ", "മണ്ണ്", "കടൽ", "വെള്ളം")):
        tags.append("#KeralaNature")
    elif any(word in text for word in ("കട", "പെട്രോൾ", "പണം", "രൂപ")):
        tags.append("#KeralaLife")
    else:
        tags.append("#StickmanAnimation")
    return tags[:4]


def build_metadata(story: dict, batch_date: str) -> dict:
    title = str(story["title"]).strip()
    hook = str(story["hook"]).strip()
    scenes = list(story["scenes"])
    closing = str(scenes[-1]).strip() if scenes else "നിങ്ങളുടെ അഭിപ്രായം കമന്റിൽ പറയൂ."
    tags = hashtags_for(story)
    base_caption = f"{hook}\n\n{title}\n\n{closing}"
    instagram_caption = f"{base_caption}\n\n{' '.join(tags)} #Reels"
    youtube_description = f"{base_caption}\n\n{' '.join(tags)} #Shorts"
    seo_keywords = list(dict.fromkeys([
        "Malayalam Shorts",
        "Malayalam stickman animation",
        "Malayalam explainer",
        "Kerala",
        str(story.get("topic", "")).strip(),
        title,
    ]))
    return {
        "batch_date_ist": batch_date,
        "topic": story.get("topic", ""),
        "angle": story.get("angle", ""),
        "hook": hook,
        "title": title,
        "scenes": scenes,
        "caption": base_caption,
        "instagram_caption": instagram_caption,
        "youtube_description": youtube_description,
        "hashtags": tags,
        "seo_keywords": seo_keywords,
    }


def read_tracker() -> list[dict]:
    TRACKER.parent.mkdir(parents=True, exist_ok=True)
    if not TRACKER.exists():
        return []
    with TRACKER.open("r", newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames != TRACKER_COLUMNS:
            raise RuntimeError("tracking/07_tracker.csv has an unexpected schema; refusing to overwrite history.")
        return list(reader)


def write_tracker(rows: list[dict]) -> None:
    with TRACKER.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=TRACKER_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def normalize_topic(value: object) -> str:
    return " ".join(str(value or "").split()).casefold()


def read_topics() -> list[dict]:
    if not TOPICS_FILE.exists():
        return []
    with TOPICS_FILE.open("r", newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames != TOPIC_COLUMNS:
            raise RuntimeError("topics.csv has an unexpected schema; refusing to overwrite topic history.")
        return list(reader)


def write_topics(rows: list[dict]) -> None:
    temporary = TOPICS_FILE.with_suffix(".csv.tmp")
    with temporary.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=TOPIC_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(TOPICS_FILE)


def select_stories(
    batch_day: date,
    tracker_rows: list[dict],
    topic_rows: list[dict] | None = None,
) -> list[dict]:
    """Select six stories while excluding every topic/title ever recorded."""
    used_topics = {
        normalize_topic(row.get("topic"))
        for row in (topic_rows or [])
        if normalize_topic(row.get("topic"))
    }
    used_titles = {
        normalize_topic(row.get("title"))
        for row in (topic_rows or [])
        if normalize_topic(row.get("title"))
    }
    # Import existing tracker history so the first topics.csv migration cannot
    # accidentally re-use an old generated or published title.
    used_titles.update(
        normalize_topic(row.get("title"))
        for row in tracker_rows
        if normalize_topic(row.get("title"))
    )

    if len(STORIES) < BATCH_SIZE:
        raise RuntimeError(f"The story bank has only {len(STORIES)} entries; {BATCH_SIZE} are required.")

    start = (batch_day.toordinal() * BATCH_SIZE) % len(STORIES)
    selected: list[dict] = []
    selected_topics: set[str] = set()
    selected_titles: set[str] = set()
    for offset in range(len(STORIES)):
        story = STORIES[(start + offset) % len(STORIES)]
        topic = normalize_topic(story.get("topic"))
        title = normalize_topic(story.get("title"))
        if not topic or not title or topic in used_topics or title in used_titles:
            continue
        if topic in selected_topics or title in selected_titles:
            continue
        selected.append(story)
        selected_topics.add(topic)
        selected_titles.add(title)
        if len(selected) == BATCH_SIZE:
            return selected

    raise RuntimeError(
        f"Only {len(selected)} never-used stories remain in the current bank; "
        f"{BATCH_SIZE} are required. Add new, fact-checked topics to src/create_brief.py. "
        "No repeat batch was generated."
    )


def main() -> None:
    if len(STORIES) < BATCH_SIZE:
        raise RuntimeError(f"The story bank must contain at least {BATCH_SIZE} scripts.")
    normalized_topics = [normalize_topic(story.get("topic")) for story in STORIES]
    normalized_titles = [normalize_topic(story.get("title")) for story in STORIES]
    if len(set(normalized_topics)) != len(STORIES) or len(set(normalized_titles)) != len(STORIES):
        raise RuntimeError("The story bank contains duplicate topics or titles; refusing to generate a repetitive batch.")
    now_ist = datetime.now(IST)
    batch_day = now_ist.date()
    batch_date = batch_day.isoformat()

    tracker_rows = read_tracker()
    topic_rows = read_topics()
    if any(row.get("batch_date_ist") == batch_date for row in tracker_rows):
        raise RuntimeError(
            f"A batch for {batch_date} IST is already recorded; reuse its existing artifact "
            "instead of regenerating the same day's videos."
        )

    selected_stories = select_stories(batch_day, tracker_rows, topic_rows)

    BATCH.mkdir(parents=True, exist_ok=True)
    new_topic_rows: list[dict] = []
    for old in BATCH.iterdir():
        shutil.rmtree(old) if old.is_dir() else old.unlink()
    known_rows = {
        (row.get("batch_date_ist"), row.get("video"), row.get("platform"))
        for row in tracker_rows
    }

    for index, story in enumerate(selected_stories, 1):
        metadata = build_metadata(story, batch_date)
        story_path = OUT / "story.json"
        story_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Generating video {index}/{BATCH_SIZE}: {story['title']} | hook: {story['hook']}")
        create_video.main()

        source = OUT / "daily_malayalam_stickman.mp4"
        if not source.is_file() or source.stat().st_size < 100_000:
            raise RuntimeError(f"Video {index} failed validation.")
        video_name = f"{index:02d}.mp4"
        shutil.copy2(source, BATCH / video_name)
        (BATCH / f"{index:02d}.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
        )

        new_topic_rows.append({
            "topic": str(story["topic"]).strip(),
            "title": metadata["title"],
            "batch_date_ist": batch_date,
            "video": video_name,
        })

        for platform in ("youtube",):
            key = (batch_date, video_name, platform)
            if key not in known_rows:
                tracker_rows.append({
                    "batch_date_ist": batch_date,
                    "video": video_name,
                    "platform": platform,
                    "title": metadata["title"],
                    "scheduled_date_ist": "",
                    "scheduled_time_ist": "",
                    "status": "awaiting_approval",
                    "buffer_post_id": "",
                    "views": "",
                    "watch_time_seconds": "",
                    "average_watch_time_seconds": "",
                    "reach": "",
                    "shares": "",
                    "sends": "",
                    "saves": "",
                    "follows": "",
                    "notes": "",
                })
                known_rows.add(key)

    if len(list(BATCH.glob("*.mp4"))) != BATCH_SIZE:
        raise RuntimeError("The six-video batch is incomplete.")

    write_tracker(tracker_rows)
    write_topics(topic_rows + new_topic_rows)
    shutil.copy2(TRACKER, BATCH / "07_tracker.csv")
    if len(list(BATCH.glob("*.json"))) != BATCH_SIZE:
        raise RuntimeError("The six metadata files are incomplete.")
    print("Six never-used Malayalam topics, videos, metadata and append-only topics.csv/tracker saved. Nothing has been published.")


if __name__ == "__main__":
    main()
