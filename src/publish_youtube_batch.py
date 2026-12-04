import json
import os
import sys
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

MANIFEST = Path("tracking/youtube_uploads.json")
SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly"]

def main():
    if os.environ.get("CONFIRM_PUBLISH") != "PUBLISH":
        raise SystemExit("Refusing to publish: workflow confirmation must equal PUBLISH.")

    required = ["YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN", "YOUTUBE_CHANNEL_ID"]
    missing = [key for key in required if not os.environ.get(key)]
    if missing:
        raise SystemExit("Missing GitHub Actions secrets: " + ", ".join(missing))

    if not MANIFEST.exists():
        raise SystemExit(f"Upload manifest not found: {MANIFEST}")
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    uploads = data.get("uploads", {})
    if len(uploads) != 6:
        raise SystemExit(f"Expected exactly 6 manifest entries; found {len(uploads)}. No videos changed.")

    credentials = Credentials(
        None,
        refresh_token=os.environ["YOUTUBE_REFRESH_TOKEN"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=os.environ["YOUTUBE_CLIENT_ID"],
        client_secret=os.environ["YOUTUBE_CLIENT_SECRET"],
        scopes=SCOPES,
    )
    credentials.refresh(Request())
    youtube = build("youtube", "v3", credentials=credentials, cache_discovery=False)
    expected_channel = os.environ["YOUTUBE_CHANNEL_ID"]

    ids = [entry.get("video_id") for entry in uploads.values()]
    if any(not video_id for video_id in ids) or len(set(ids)) != 6:
        raise SystemExit("Manifest contains missing or duplicate video IDs. No videos changed.")

    # Validate all six videos and their channel/privacy state before changing any.
    current = {}
    for video_id in ids:
        response = youtube.videos().list(part="snippet,status", id=video_id).execute()
        items = response.get("items", [])
        if len(items) != 1:
            raise SystemExit(f"Video {video_id} was not found or is inaccessible. No videos changed.")
        video = items[0]
        if video.get("snippet", {}).get("channelId") != expected_channel:
            raise SystemExit(f"Video {video_id} does not belong to the configured channel. No videos changed.")
        privacy = video.get("status", {}).get("privacyStatus")
        if privacy not in ("private", "public"):
            raise SystemExit(f"Video {video_id} has unexpected privacy state {privacy!r}. No videos changed.")
        current[video_id] = privacy

    for key, entry in uploads.items():
        video_id = entry["video_id"]
        if current[video_id] == "public":
            print(f"ALREADY PUBLIC {video_id}: {entry.get('title', key)}")
            continue
        youtube.videos().update(
            part="status",
            body={"id": video_id, "status": {"privacyStatus": "public"}},
        ).execute()
        print(f"PUBLISHED PUBLIC {video_id}: {entry.get('title', key)}")

    print("Complete: all six manifest videos are public or were already public.")

if __name__ == "__main__":
    main()
