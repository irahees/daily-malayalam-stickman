# PROJECT BRIEF: "What if" Video Automation

Repository: `daily-malayalam-stickman`

You are a senior automation engineer. Build a fully automated "What if" video pipeline inside the existing GitHub repository `daily-malayalam-stickman`. Work autonomously: do not ask me questions or for approval. Make reasonable decisions yourself, document them in README.md, and deliver everything in one go. If you cannot access the repo directly, output the complete file tree and the full contents of every file.

## GOAL

Every day, automatically create and schedule one new "What if" video for each of my two YouTube channels (Malayalam and English), plus a Short and an Instagram Reel from each. No topic may ever repeat across both channels. Publish times must differ every day and be chosen from audience-activity data, not a fixed time. The system must improve itself from performance data.

## STACK

Python + GitHub Actions + OpenAI API + YouTube Data API v3 + YouTube Analytics API + Instagram Graph API. Publish directly through the platform APIs (do NOT use Buffer).

## DAILY PIPELINE

1. **Trigger:** GitHub Actions runs once daily at a fixed early time (6:00 AM IST) plus manual `workflow_dispatch`. This run does the heavy work only (topics, scripts, video creation, quality gate). It does not decide publish times.
2. **Topic backlog:** keep at least 14 approved future topics so one failed day never leaves a gap.
3. **Topic research:** generate fresh "What if" ideas with the OpenAI API, informed by the performance feedback loop.
4. **Duplicate check:** compare against a permanent `topics.csv` ledger (topic_id, topic, language, title, video_id, platform, publish_at, status, created_at, views, ctr, avg_view_duration, engagement_24h). Use semantic similarity (embeddings), not just exact text. Reject and regenerate if too similar. One topic is used across both channels and never reused.
5. **Scripts and SEO:** Malayalam script and English script (natural spoken style, not literal translation), plus title (<70 chars), description, tags, thumbnail text, and playlist for each.
6. **Quality gate (before any upload):**
   - a second LLM pass fact-checks the script and flags wrong or exaggerated claims; speculative scenarios must be labeled as speculative;
   - check length, hook strength in the first 15 seconds, risky words, and repeated phrasing versus the last 20 scripts;
   - if it fails, regenerate up to 3 times; if it still fails, skip the video, log it, and send an alert.
7. **Video creation:** 2D animated videos. Malayalam uses Giggy voice (provider configurable via config/env), English uses a free TTS engine. Assemble with FFmpeg. Add auto-generated subtitles (Malayalam and English), normalize audio, and vary hooks, scene structures, and visual styles so videos do not look mass-produced.
8. **Thumbnails:** generate thumbnails with large readable text (Malayalam font support) and 2 title variants for testing.
9. **Shorts and Reels:** cut a vertical 30 to 45 second version from each video for YouTube Shorts and Instagram Reels.
10. **Upload:** upload to YouTube with `privacyStatus=private` and `publishAt` set to the time chosen by the publish-time engine. Separate OAuth credentials per channel. Set captions, playlist, category, language, the "altered or synthetic content" disclosure where YouTube requires it, and a pinned comment.
11. **Records:** update `topics.csv` and commit it back after each run.

## SMART PUBLISH-TIME ENGINE

- Choose a different publish time every day, per video and per platform (YouTube video, YouTube Short, Instagram Reel).
- **Data sources:** Instagram Graph API Insights (online_followers, hourly and daily activity) and YouTube Analytics API (views by hour and day of week, first-24-hour performance of past videos).
- **Method:**
  - Build a rolling 28-day heatmap of audience activity by day of week and hour (IST).
  - Each day, pick from the top 3 to 5 slots, weighted by score, with about 20 percent exploration of other slots so it keeps learning and is not predictable.
  - Publish roughly 1 to 2 hours before the audience peak.
  - Minimum gaps: at least 4 hours between the Malayalam and English video, and never two posts on the same platform within 3 hours.
  - Store the chosen slot and its 24-hour result in `topics.csv` and update the heatmap weekly.
- **Cold start:** until 14 days of data exist, rotate between default slots (12:30 PM, 6:30 PM, 8:30 PM IST).
- **Config in `config.yaml`:** allowed window (7 AM to 11 PM IST), minimum gaps, exploration rate.
- **Scheduling:** YouTube uses `publishAt`. For Instagram, use a scheduled GitHub Actions job that publishes via the Instagram content publishing API at the chosen slot.
- Note: there is no public Instagram algorithm schedule, so times must be learned from my own audience data.

## SELF-IMPROVEMENT LOOP

- Weekly job pulls analytics (views, CTR, average view duration, retention, engagement).
- Rank topic types, title styles, hooks, and time slots by performance, and feed a short summary into the topic and script prompts ("more of what worked, less of what did not").
- Commit a weekly report to `reports/YYYY-MM-DD.md` and send it through the alert channel.
- Optional A/B title swap after 48 hours if CTR is low.

## RELIABILITY

- Retries with exponential backoff on every external call.
- Idempotent, resume-safe runs: a retried run must never create duplicate uploads. Track each step's state per video.
- Track YouTube API quota and stop safely before the limit.
- Failure alerts (email or Telegram, configurable) with a clear error message and the failed step.
- Monthly cost cap: track OpenAI and TTS spend, warn at 80 percent, pause generation at 100 percent.
- Structured logs saved as workflow artifacts.

## CONFIG AND SECRETS

- All keys and tokens in GitHub Secrets (OpenAI key, YouTube OAuth client and refresh tokens for both channels, Instagram token, voice settings, alert settings). Never hardcode secrets.
- `config.yaml` for publishing rules: allowed time window, minimum gaps, exploration rate, video length, tone, categories, cost cap, review mode.
- Optional review mode: when on, videos upload as private and I get a notification to approve; when off, everything is fully automatic. Default: off.
- One-time `setup_oauth.py` script to generate YouTube refresh tokens for both channels, and clear steps for the Instagram Business account and Meta app setup.

## COPYRIGHT AND POLICY SAFETY

- Use only original, licensed, or royalty-free images, music, and sound effects. Log asset sources.
- Follow YouTube and Instagram policies on AI-generated content and avoid repetitive-content patterns.

## DELIVERABLES

- Full working code, folder structure, `requirements.txt`, and GitHub Actions workflows (daily pipeline, per-slot publisher, weekly analytics).
- A `--dry-run` mode that does everything except uploading.
- `README.md` with a short step-by-step list of the one-time manual setup (YouTube OAuth, YouTube API audit/verification request, Meta app and Instagram setup, API keys, voice settings, publishing rules) and how to monitor failures.
- Unit tests for the duplicate check, ledger logic, quality gate, publish-time engine, and idempotency.
- Build in phases, YouTube first, then Instagram, and clearly mark what is complete.

## WORKING STYLE

Never ask me questions or for approval. Decide, state assumptions briefly, and deliver the complete result in one go.