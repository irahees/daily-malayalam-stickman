# YouTube upload and dynamic scheduling

The daily batch workflow remains generation/artifact-storage only. Publishing is a separate, manually dispatched workflow and is guarded by an explicit `approved=true` input for the exact source run ID. Creating this workflow does not upload or schedule anything.

## Required GitHub Actions secrets

Configure these repository secrets without putting their values in files or logs:

- `YOUTUBE_CLIENT_ID`
- `YOUTUBE_CLIENT_SECRET`
- `YOUTUBE_REFRESH_TOKEN` — OAuth refresh token authorized for the channel below
- `YOUTUBE_CHANNEL_ID` — expected channel ID; the script checks the OAuth identity before uploading

The OAuth consent must include `youtube.upload` and `youtube.readonly`. Use Google's official OAuth flow; never paste credentials into workflow inputs.

## Audience activity data (required; no guessed times)

YouTube Data API does not expose the Studio "When your viewers are on YouTube" heatmap as a supported scheduling endpoint. Export/record genuine audience-activity observations and add `tracking/youtube_audience_activity.csv` with exactly these columns:

```csv
weekday,hour_ist,score
0,18,82
0,20,91
1,19,88
```

Use weekday numbers Monday=0 through Sunday=6, hour_ist 0–23, and a numeric activity score from the same analytics source/time window. Include at least one measured hour for every weekday. The example rows are format examples only, not audience recommendations; replace them with actual channel data. The workflow fails closed if the file is absent or incomplete.

For the six-video batch, the scheduler chooses the highest measured future hour for each of the next six local dates. It schedules one video per date, so publishing hours vary with measured weekday activity. It does not use a fixed posting time.

## Run procedure

1. Review all six MP4s and metadata in the source daily-batch artifact.
2. Ensure the OAuth secrets and genuine audience CSV are configured.
3. Manually run **Upload and dynamically schedule approved YouTube Shorts** with the source run ID and `approved=true`.
4. The script verifies the authenticated channel, validates six MP4/JSON pairs, uploads as private scheduled videos, and records returned video IDs and IST schedule times in `tracking/youtube_uploads.csv`.

The publishing workflow is separate from generation. Do not use it until the six videos and audience data have been reviewed. The script never publishes immediately; it sets a future `publishAt` while the video remains private until YouTube's scheduled release.
