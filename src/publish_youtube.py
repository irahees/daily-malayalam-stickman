from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from datetime import datetime, timedelta, time
from pathlib import Path
from zoneinfo import ZoneInfo

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

IST = ZoneInfo("Asia/Kolkata")
SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly"]
LEDGER_FIELDS = ["source_run_id", "video", "sha256", "title", "youtube_video_id", "scheduled_at_ist", "status"]


def load_audience_slots(path: Path) -> dict[int, list[tuple[int, float]]]:
    if not path.is_file():
        raise RuntimeError(
            f"Missing {path}. Add genuine YouTube Studio 'When your viewers are on YouTube' "
            "activity data; scheduling is intentionally fail-closed rather than guessing."
        )
    slots: dict[int, list[tuple[int, float]]] = {i: [] for i in range(7)}
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != ["weekday", "hour_ist", "score"]:
            raise RuntimeError("Audience CSV columns must be exactly: weekday,hour_ist,score")
        for row in reader:
            day, hour, score = int(row["weekday"]), int(row["hour_ist"]), float(row["score"])
            if day not in range(7) or hour not in range(24) or score < 0:
                raise RuntimeError("Invalid audience activity row.")
            slots[day].append((hour, score))
    if any(not values for values in slots.values()):
        raise RuntimeError("Audience activity data must contain at least one measured hour for every weekday.")
    return slots


def schedule_slots(activity: dict[int, list[tuple[int, float]]], now: datetime, count: int = 6) -> list[datetime]:
    # One video per future local calendar day; hour is selected from measured weekday activity.
    result = []
    for offset in range(1, count + 1):
        day = (now + timedelta(days=offset)).date()
        candidates = sorted(activity[day.weekday()], key=lambda item: (-item[1], item[0]))
        chosen = next((hour for hour, _ in candidates if datetime.combine(day, time(hour), IST) > now + timedelta(minutes=20)), None)
        if chosen is None:
            raise RuntimeError(f"No future measured audience slot remains for {day.isoformat()}.")
        result.append(datetime.combine(day, time(chosen), IST))
    if len({value.date() for value in result}) != count:
        raise RuntimeError("Scheduler did not produce six distinct publishing dates.")
    return result


def load_ledger(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != LEDGER_FIELDS:
            raise RuntimeError("YouTube upload ledger schema mismatch; refusing to overwrite history.")
        return list(reader)


def save_ledger(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=LEDGER_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    temp.replace(path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--artifact-dir", type=Path, required=True)
    parser.add_argument("--audience-csv", type=Path, required=True)
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args()

    client_id = os.environ.get("YOUTUBE_CLIENT_ID", "")
    client_secret = os.environ.get("YOUTUBE_CLIENT_SECRET", "")
    refresh_token = os.environ.get("YOUTUBE_REFRESH_TOKEN", "")
    expected_channel = os.environ.get("YOUTUBE_CHANNEL_ID", "")
    if not all((client_id, client_secret, refresh_token, expected_channel)):
        raise RuntimeError("Required YouTube OAuth/channel secrets are missing; no upload was attempted.")

    activity = load_audience_slots(args.audience_csv)
    now = datetime.now(IST)
    planned = schedule_slots(activity, now)
    videos = sorted(args.artifact_dir.glob("*.mp4"))
    metadata_files = sorted(args.artifact_dir.glob("*.json"))
    if len(videos) != 6 or len(metadata_files) != 6:
        raise RuntimeError("Selected artifact must contain exactly six MP4s and six metadata JSON files.")

    credentials = Credentials(
        token=None, refresh_token=refresh_token, token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id, client_secret=client_secret, scopes=SCOPES,
    )
    credentials.refresh(Request())
    youtube = build("youtube", "v3", credentials=credentials, cache_discovery=False)
    channel = youtube.channels().list(part="id", mine=True).execute()
    channel_ids = [item["id"] for item in channel.get("items", [])]
    if expected_channel not in channel_ids:
        raise RuntimeError("OAuth credentials do not resolve to the configured YouTube channel; refusing upload.")

    rows = load_ledger(args.ledger)
    done = {row["sha256"] for row in rows if row.get("sha256")}
    for video, publish_at in zip(videos, planned):
        digest = hashlib.sha256(video.read_bytes()).hexdigest()
        if digest in done:
            print(f"Skipping already-recorded video hash: {video.name}")
            continue
        metadata_path = video.with_suffix(".json")
        if not metadata_path.is_file():
            raise RuntimeError(f"Missing metadata for {video.name}.")
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        title = str(metadata.get("title", "")).strip()
        description = str(metadata.get("youtube_description", "")).strip()
        if not title or len(title) > 100 or not description:
            raise RuntimeError(f"Invalid YouTube metadata for {video.name}.")
        tags = [str(tag).lstrip("#")[:100] for tag in metadata.get("hashtags", [])]
        request = youtube.videos().insert(
            part="snippet,status",
            notifySubscribers=False,
            body={
                "snippet": {"title": title, "description": description, "tags": tags[:30], "categoryId": "27"},
                "status": {"privacyStatus": "private", "publishAt": publish_at.astimezone(ZoneInfo("UTC")).isoformat().replace("+00:00", "Z"), "selfDeclaredMadeForKids": False},
            },
            media_body=MediaFileUpload(str(video), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True),
        )
        response = None
        while response is None:
            _, response = request.next_chunk()
        video_id = response.get("id")
        if not video_id:
            raise RuntimeError(f"YouTube did not return a video ID for {video.name}.")
        rows.append({
            "source_run_id": args.run_id, "video": video.name, "sha256": digest,
            "title": title, "youtube_video_id": video_id,
            "scheduled_at_ist": publish_at.isoformat(), "status": "scheduled_private",
        })
        save_ledger(args.ledger, rows)
        done.add(digest)
        print(f"Uploaded and scheduled {video.name}: https://youtu.be/{video_id} at {publish_at.isoformat()}")

    if len([r for r in rows if r.get("source_run_id") == args.run_id]) < 6:
        raise RuntimeError("Not all six videos from this run have durable upload-ledger entries.")


if __name__ == "__main__":
    main()
