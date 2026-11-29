# Simuli two-channel YouTube automation

## Production workflow

- Daily production starts at 08:00 IST from GitHub Actions. This is not a publish time.
- One unused shared What If topic is rendered in Malayalam and English.
- Malayalam narration uses the Giggy Batch TTS integration in `src/create_video.py`.
- English narration uses local `espeak-ng`; it does not consume API credits.
- Both outputs are encoded as vertical 1080x1920, 30fps MP4 files.
- Each channel is scheduled independently using its own audience-activity CSV.
- The scheduler refuses to select a time unless all 105 hour/day scores (Mon-Sun, 08:00-22:00 IST) are present, valid and positive for at least one future slot.
- Topics are reserved in `topics.csv` after both renders succeed, before upload, to avoid topic reuse on upload failures.

## Required GitHub Actions secrets

Configure these in repository Settings → Secrets and variables → Actions. Never commit secret values.

- `GIGGY_API_KEY`
- `GIGGY_VOICE_ID` (optional; if omitted, the workflow discovers the first available Malayalam voice from Giggy)
- `YOUTUBE_ML_CLIENT_ID`
- `YOUTUBE_ML_CLIENT_SECRET`
- `YOUTUBE_ML_REFRESH_TOKEN`
- `YOUTUBE_EN_CLIENT_ID`
- `YOUTUBE_EN_CLIENT_SECRET`
- `YOUTUBE_EN_REFRESH_TOKEN`

The ML OAuth set must belong to Simuli Malayalam. The EN OAuth set must belong to simuli_english. Do not reuse the same refresh token for both channels. The validation workflow checks whether each secret is present without printing its value.

## Audience activity data

Populate these files independently from each channel's own YouTube Studio audience-activity analytics:

- `audience_activity_malayalam.csv`
- `audience_activity_english.csv`

Required CSV header:

```csv
day_of_week,hour_ist,activity_score
```

Each file must contain exactly one score for every day/hour combination: Mon through Sun and 08 through 22 IST (105 rows). Scores must be numeric and non-negative. Do not copy one channel's data to the other. The scheduler samples a future slot from the highest-activity range, so publish times can vary rather than following a fixed hour. Empty, partial, invalid, or zero-only datasets stop the production run instead of guessing.

## Current implementation

- `src/two_channel_daily.py`: shared-topic selection, bilingual render orchestration, metadata generation, channel-specific preflight and upload scheduling.
- `src/create_video.py`: Malayalam 2D renderer and Giggy voice.
- `src/english_tts.py`: free local English TTS.
- `src/youtube_publish.py`: resumable YouTube Data API upload as private with a future `publishAt`.
- `src/publish_schedule.py`: strict audience-activity scheduling.
- `data/bilingual_story_bank.json`: starter set of 10 bilingual scripts.
- `topics.csv`: historical topics reserved against reuse.

## End-to-end release gates

A green CI run validates Python compilation, the scheduler, and the bilingual topic bank. It does not prove a live TTS call or upload.

Production must not be called complete until:
1. GitHub Actions confirms the Giggy API key and six YouTube OAuth values are present; `GIGGY_VOICE_ID` is optional because the renderer can discover a Malayalam voice.
2. Both audience-activity CSVs contain the full 105 rows from real channel analytics.
3. A real Giggy Malayalam synthesis succeeds.
4. Both MP4s are rendered and inspected for correct audio, captions, aspect ratio and duration.
5. The two OAuth tokens are verified against the intended channel identities.
6. YouTube returns video IDs for both channels and the scheduled states are verified.
7. Both videos become publicly viewable at their scheduled times.

Until all gates pass, report the project as in progress.
