"""Upload and schedule a rendered Short through the YouTube Data API v3.

Required environment:
  YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, YOUTUBE_REFRESH_TOKEN
Optional:
  YOUTUBE_CATEGORY_ID (default 27), YOUTUBE_PRIVACY_STATUS (private only for scheduling)

The uploader deliberately requires an explicit future publish_at timestamp. It never
publishes immediately by accident and never prints OAuth credentials.
"""
from __future__ import annotations
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]

def _credentials() -> Credentials:
    required = ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN")
    missing = [key for key in required if not os.environ.get(key)]
    if missing:
        raise RuntimeError("Missing GitHub Actions secrets: " + ", ".join(missing))
    creds = Credentials(
        token=None,
        refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YOUTUBE_CLIENT_ID"],
        client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
        scopes=SCOPES,
    )
    creds.refresh(Request())
    return creds

def upload_short(video_path: str | Path, metadata_path: str | Path, publish_at: str) -> dict[str, Any]:
    video = Path(video_path)
    meta_file = Path(metadata_path)
    if not video.is_file() or video.stat().st_size < 50_000:
        raise RuntimeError(f"Rendered video missing or unexpectedly small: {video}")
    if not meta_file.is_file():
        raise RuntimeError(f"Metadata JSON missing: {meta_file}")
    meta = json.loads(meta_file.read_text(encoding="utf-8"))
    title = str(meta.get("title", "")).strip()
    description = str(meta.get("description", "")).strip()
    if not title or len(title) > 100:
        raise RuntimeError("YouTube title must contain 1–100 characters.")
    if not description:
        raise RuntimeError("YouTube description is empty.")
    scheduled = datetime.fromisoformat(publish_at.replace("Z", "+00:00"))
    if scheduled.tzinfo is None:
        raise RuntimeError("publish_at must include an explicit timezone (ISO-8601).")
    scheduled = scheduled.astimezone(timezone.utc)
    if scheduled <= datetime.now(timezone.utc):
        raise RuntimeError("Refusing to schedule a video in the past.")
    body = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": [str(x)[:30] for x in meta.get("tags", [])][:30],
            "categoryId": os.getenv("YOUTUBE_CATEGORY_ID", "27"),
            "defaultLanguage": meta.get("language", "en"),
        },
        "status": {
            "privacyStatus": "private",
            "publishAt": scheduled.isoformat(timespec="seconds").replace("+00:00", "Z"),
            "selfDeclaredMadeForKids": False,
        },
    }
    youtube = build("youtube", "v3", credentials=_credentials(), cache_discovery=False)
    media = MediaFileUpload(str(video), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)
    response = None
    while response is None:
        _, response = request.next_chunk()
    video_id = response.get("id")
    if not video_id:
        raise RuntimeError("YouTube upload returned no video ID.")
    return {
        "video_id": video_id,
        "url": f"https://www.youtube.com/watch?v={video_id}",
        "scheduled_at_utc": body["status"]["publishAt"],
        "status": "uploaded_private_scheduled",
    }
