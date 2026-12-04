#!/usr/bin/env python3
"""Refresh the configured YouTube OAuth token without uploading or changing anything."""

import os
import sys
import requests
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials

REQUIRED_SCOPES = {\n    "https://www.googleapis.com/auth/youtube.upload",\n    "https://www.googleapis.com/auth/youtube.readonly",\n}
TOKEN_INFO_URL = "https://oauth2.googleapis.com/tokeninfo"


def main() -> int:
    client_id = os.environ.get("YOUTUBE_CLIENT_ID", "").strip()
    client_secret = os.environ.get("YOUTUBE_CLIENT_SECRET", "").strip()
    refresh_token = os.environ.get("YOUTUBE_REFRESH_TOKEN", "").strip()
    channel_id = os.environ.get("YOUTUBE_CHANNEL_ID", "").strip()

    missing = [
        name for name, value in (
            ("YOUTUBE_CLIENT_ID", client_id),
            ("YOUTUBE_CLIENT_SECRET", client_secret),
            ("YOUTUBE_REFRESH_TOKEN", refresh_token),
            ("YOUTUBE_CHANNEL_ID", channel_id),
        ) if not value
    ]
    if missing:
        print("ERROR: Missing GitHub Actions secret(s): " + ", ".join(missing))
        return 1

    if not channel_id.startswith("UC") or len(channel_id) != 24:
        print("ERROR: YOUTUBE_CHANNEL_ID does not look like a YouTube channel ID (expected UC + 22 characters).")
        return 1

    credentials = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=sorted(REQUIRED_SCOPES),
    )

    try:
        credentials.refresh(Request())
    except Exception as exc:
        # Do not print request bodies, credentials, or token-bearing URLs.
        status = getattr(getattr(exc, "response", None), "status_code", None)
        print(f"ERROR: Google OAuth token refresh failed (HTTP {status or 'unknown'}).")
        print("Check that the client ID, client secret, and refresh token belong to the same OAuth client.")
        print("If the OAuth consent screen is still in Testing, its refresh token may have expired.")
        return 1

    try:
        response = requests.get(
            TOKEN_INFO_URL,
            params={"access_token": credentials.token},
            timeout=20,
        )
        response.raise_for_status()
        token_info = response.json()
    except Exception:
        print("ERROR: Token refresh succeeded, but Google token scope inspection failed.")
        return 1

    granted_scopes = set(token_info.get("scope", "").split())
    missing_scopes = REQUIRED_SCOPES - granted_scopes
    if missing_scopes:
        print("ERROR: OAuth token is valid but is missing required YouTube permissions:")
        for scope in sorted(missing_scopes):
            print(" - " + scope)
        print("Re-authorize with BOTH required scopes in the OAuth Playground, then replace YOUTUBE_REFRESH_TOKEN in GitHub Secrets.")
        return 1

    print("SUCCESS: Google OAuth refresh-token authentication works.")
    print("SUCCESS: The token includes YouTube upload and read-only permissions.")
    print(f"Configured target channel ID format is valid: {channel_id[:2]}…{channel_id[-4:]}")
    print("SAFE CHECK ONLY: No video was uploaded, modified, or scheduled.")
    print("Note: This check does not prove that the configured channel ID belongs to the authorized Google account.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
