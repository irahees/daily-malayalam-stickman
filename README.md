# Simuli — Bilingual What If Shorts

This repository builds the Simuli Malayalam and simuli_english YouTube Shorts channels from one shared, never-repeated What If topic.

## Production rules
- YouTube only. Instagram is not part of this workflow.
- Buffer is the only publishing/scheduling integration. No YouTube Data API or OAuth upload credentials are used.
- Both outputs are 2D animated vertical videos, normalized to 1080×1920 at 30 fps.
- Malayalam narration uses Giggy TTS (GIGGY_API_KEY; GIGGY_VOICE_ID is optional if the provider can return a Malayalam voice list).
- English narration uses local espeak-ng; no paid voice credits are used.
- Each language receives its own script, voice, captions, title and description.
- topics.csv is the shared no-repeat ledger. A topic is reserved only after both language-specific videos render successfully.
- Videos are hosted as immutable, public GitHub Release MP4 assets before Buffer receives their direct download URLs.
- Buffer creates custom-scheduled YouTube posts for the exact connected channel IDs in the workflow.
- Every post is checked for an existing matching media URL before creation to reduce duplicate scheduling.

## Publish-time safety
The scheduler reads audience_activity_malayalam.csv and audience_activity_english.csv. Each file must contain all 105 day/hour entries (7 days × 15 hours, 08:00–22:00 IST), with real audience-activity scores from YouTube Studio.

It intentionally fails closed if either file is empty, incomplete, invalid, or contains no positive future scores. It never invents analytics or silently falls back to fixed posting times. The daily 08:00 IST GitHub Actions run is for production and scheduling only; it is not a publish time.

## GitHub Actions secrets
Required: GIGGY_API_KEY and BUFFER_API_KEY.
Optional: GIGGY_VOICE_ID — a specific Malayalam Giggy voice; if omitted, the renderer attempts to discover a Malayalam voice.
Buffer organization and channel IDs are pinned to the connected account identities in the workflow and validated against Buffer before scheduling. Never commit API keys.

## Daily workflow
The daily-bilingual-youtube.yml workflow runs at 08:00 IST and can also be started manually. It validates configuration and analytics, selects one unused bilingual topic, renders both 2D videos, normalizes and verifies the MP4s, hosts them as public release assets, schedules each video to its matching YouTube channel through Buffer, saves artifacts, and commits the topic ledger.

If audience analytics are not populated or Buffer rejects a post, the workflow reports the failure rather than claiming publication. A Buffer scheduled status is not proof that YouTube has published the video; verify the final status in Buffer/YouTube.

## Local checks
Python 3.11+, FFmpeg, Malayalam Noto fonts, and espeak-ng are required.

    pip install -r requirements.txt
    python -m compileall -q src tests
    python -m pytest -q tests
