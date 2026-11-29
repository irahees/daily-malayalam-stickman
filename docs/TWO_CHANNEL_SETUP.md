# Simuli bilingual YouTube automation

## Active production path
- GitHub Actions runs daily at 08:00 IST for generation, quality checks, and Buffer scheduling. 08:00 IST is not a publish time.
- One unused shared What If topic is rendered into two separate 2D videos.
- Simuli Malayalam narration uses Giggy TTS; simuli_english uses free local espeak-ng.
- Each video has its own language-specific title, description, scenes, and narration.
- Both videos are normalized to 1080×1920, 30 fps, with an audio stream.
- Videos are hosted as public GitHub Release MP4 assets and scheduled through Buffer only.
- YouTube Data API and YouTube OAuth credentials are not used.
- Instagram is not included in the active workflow.

## Required GitHub Actions secrets
- GIGGY_API_KEY
- BUFFER_API_KEY

Optional: GIGGY_VOICE_ID. If omitted, the renderer attempts to discover a Malayalam Giggy voice.

Buffer organization and channel IDs are pinned in the workflow and validated against the connected channel names before scheduling.

## Audience activity files
Populate audience_activity_malayalam.csv and audience_activity_english.csv independently from the matching YouTube Studio audience-activity reports.

Required format:

    day_of_week,hour_ist,activity_score
    Mon,8,12
    Mon,9,18
    ...

Each file must contain exactly 105 rows: Mon–Sun × 08:00–22:00 IST. Use real scores from that channel only. Do not copy one channel's data to the other.

The scheduler chooses same-day slots from both real datasets, with at least four hours between channels. It selects from the strongest activity combinations with a small amount of controlled variation. Missing, partial, invalid, or zero-only data causes a hard stop; fixed or guessed times are never substituted.

## No-repeat topic protection
topics.csv is the shared ledger. The pipeline checks the bilingual story bank against all used topics and reserves the selected topic only after both 2D videos render successfully. A failed Buffer call does not make the topic available for reuse.

## Verification gates
CI validates Python compilation, the scheduler, the bilingual topic bank, and absence of YouTube Data API imports from the active publisher. Render smoke tests exercise Giggy Malayalam and free English TTS and verify both MP4 streams.

Production is not complete until both real render outputs pass, Buffer confirms scheduled posts for both exact channels, and the YouTube posts are later confirmed published. A scheduled Buffer status alone is not proof of publication.