# Two-channel YouTube automation setup

## Current implementation pieces
- Malayalam 2D renderer and Giggy Batch TTS: `src/create_video.py` on the 2D pipeline branch.
- English zero-cost speech: `src/english_tts.py` (requires `espeak-ng`).
- Direct YouTube resumable upload/scheduling: `src/youtube_publish.py`.
- Variable IST slot selection: `src/publish_schedule.py`.
- Shared no-repeat ledger: root `topics.csv`.

These modules are building blocks. A live end-to-end workflow still needs a bilingual script/render orchestrator and per-channel OAuth configuration.

## GitHub Actions secrets required
Add these in repository Settings → Secrets and variables → Actions. Never commit their values.

- `GIGGY_API_KEY`: Giggy Speech API key.
- `GIGGY_VOICE_ID`: selected Malayalam voice UUID (must be a voice in the Malayalam language).
- `YOUTUBE_ML_CLIENT_ID`, `YOUTUBE_ML_CLIENT_SECRET`, `YOUTUBE_ML_REFRESH_TOKEN`: OAuth credentials for Simuli Malayalam.
- `YOUTUBE_EN_CLIENT_ID`, `YOUTUBE_EN_CLIENT_SECRET`, `YOUTUBE_EN_REFRESH_TOKEN`: OAuth credentials for simuli_english.

The uploader currently reads generic `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, and `YOUTUBE_REFRESH_TOKEN`; the future orchestrator must map the ML/EN secret set into those environment variables for each channel run. Use separate OAuth refresh tokens so each upload targets the intended channel.

## Audience activity data
Populate `audience_activity.csv` using each channel's own YouTube Studio audience-activity export or a manually transcribed analytics report. Scores must be comparable within that channel. Do not copy one channel's scores to the other. The scheduler intentionally fails if the data is missing or incomplete rather than inventing a best time.

## Upload behavior
The helper uploads as private and sets a future `publishAt` timestamp. YouTube then publishes at that timestamp. It explicitly sets `selfDeclaredMadeForKids=false`. It does not attempt to publish immediately.

## Required final integration tests
1. Verify the Giggy voice list and synthesize a short Malayalam test using the configured voice.
2. Render and inspect one Malayalam 1080x1920, 30fps MP4.
3. Render and inspect one English 1080x1920, 30fps MP4 using espeak-ng.
4. Confirm the two channel OAuth refresh tokens identify the correct channel IDs.
5. Upload both videos privately and verify returned video IDs and scheduled timestamps through YouTube API.
6. Confirm no duplicate topic is selected across languages and append both language titles to `topics.csv`.
7. Verify actual public visibility only after the scheduled publish time.

Until all seven tests pass, the project must be reported as in progress, not complete.
