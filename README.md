# Simuli YouTube Video Automation

This repository powers two YouTube Shorts channels:

- **Simuli Malayalam** — Malayalam What If videos.
- **Simuli English** — English What If videos.

**Publishing scope: YouTube only. Instagram publishing, scheduling, Graph API integration and cross-platform sync are intentionally excluded.** Historical Instagram rows in the tracking CSV are retained only as historical records.

## Production goals

1. Generate distinct daily What If topics and record them in `topics.csv` to prevent repeats.
2. Create engaging Malayalam and English scripts.
3. Generate natural narration with the configured TTS provider and a reliable fallback.
4. Produce native 2D animation with story-specific backgrounds, character acting and scene continuity.
5. Render vertical 1080x1920 videos at 30 FPS with readable captions and correctly shaped Malayalam Unicode.
6. Save MP4 files, narration, scripts and metadata together.
7. Schedule/publish to the exact matching YouTube channel through Buffer.
8. Maintain a durable publishing ledger and prevent duplicate posts.
9. Choose publish times from genuine YouTube audience-activity analytics. Never invent audience data or use an unverified fixed time.

## Visual quality requirements

- 2D environments and props must match each story; avoid generic backgrounds.
- Use coherent props, lighting, camera movement, character blocking and scene continuity.
- Animate characters with natural body movement and expressions.
- Keep captions within Shorts safe areas.
- Validate the complete MP4, not just a successful render command.
- Reject broken Malayalam shaping, empty glyph boxes, clipping, silent audio and incomplete renders.

## Workflows

- `.github/workflows/daily-video.yml`: manual single-video Malayalam native 2D generation and artifact storage. It does not publish.
- `.github/workflows/weekly-bulk-reels.yml`: scheduled batch generation and artifact storage. Despite its legacy filename, it must not publish to Instagram or any other platform.
- `.github/workflows/publish-existing.yml`: manual, explicitly approved single-video YouTube publishing through Buffer only.

The daily 08:00 IST generation run is for production and storage, not a fixed publishing time.

## TTS and secrets

Keep provider credentials in GitHub Actions Secrets. Never commit keys or print them in logs.

Known provider options to validate:
- Sarvam Bulbul for Malayalam.
- Giggy Malayalam TTS.
- Microsoft Edge Malayalam voices as a free fallback where appropriate.
- Free/local English TTS such as espeak-ng, with quality checks.

A previous production run failed with Sarvam HTTP 402 (payment required). Do not repeatedly retry a provider with exhausted credits; use a verified fallback or stop with a clear error.

## Scheduling and analytics

Use actual YouTube Studio audience activity by day/hour, plus retention and watch-time performance. If the repository does not contain enough genuine analytics data, do not guess a publishing time. The current main branch has no verified audience-activity dataset sufficient for dynamic scheduling.

## Tracking and storage

- `topics.csv`: no-repeat topic ledger.
- `tracking/07_tracker.csv`: publishing and historical performance ledger. Existing Instagram rows are retained as historical data only; do not add new Instagram rows.
- GitHub Actions artifacts are temporary. Use stable public video hosting when Buffer needs a public media URL.

## Current limitations

- The daily-video workflow is generation-only and uses `src/create_video.py` for native 2D rendering.
- The last inspected batch-generation run failed during Malayalam TTS with HTTP 402.
- There is no verified dynamic audience-activity dataset on main.
- Do not report a video as published unless Buffer and the YouTube destination confirm it.
- The two-channel English production path still needs to be completed and validated.

## Local checks

Python 3.11+ and FFmpeg are required.

```bash
pip install -r requirements.txt
python -m compileall -q src tests
python -m unittest discover -s tests -v
```


## Optional ElevenLabs TTS provider

The 2D renderer in `src/create_video.py` supports the official ElevenLabs API as an optional provider. Giggy remains the default, so existing runs are unchanged.

Add these GitHub Actions repository secrets when you want to use ElevenLabs:
- `ELEVENLABS_API_KEY` — an API key with Text to Speech permission.
- `ELEVENLABS_VOICE_ID` — the voice ID from your ElevenLabs account.

Set the workflow environment variable `TTS_PROVIDER` to `elevenlabs`. Optional:
- `ELEVENLABS_MODEL_ID` — defaults to `eleven_v4`.

The provider checks `GET /v1/user/subscription` before generation, stops early when the account has insufficient remaining characters and no enabled overage, retries temporary network/429/5xx failures, converts the returned MP3 to the renderer's WAV input, and prints a usage summary without exposing credentials. It never changes account entitlements or bypasses provider quotas.

For English, keep the existing free/local TTS route; this integration is an optional voice provider and does not require using ElevenLabs for both channels.

Run the focused tests with:

```bash
python -m unittest discover -s tests -p 'test_elevenlabs_tts.py' -v
```
