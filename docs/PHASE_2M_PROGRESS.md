# Phase 2M · Product Differentiation and Engagement

## Roadmap

- **2M.1 Rich Personality Profiles** — curated prompts, photo storytelling, private poll choices, protected voice and an updated profile presentation.
- **Later phases** — define scope after reviewing 2M.1. Cloud deployment remains postponed.

## Implementation

Work started from `28f3aac`. The profile editor and onboarding share 60 prompts across 12 categories. Profiles still support up to four written prompts and display existing custom questions. The editor supports selecting, replacing, reordering and removing them.

Photo stories store an optional caption and curated question with the existing photo ID. Reordering preserves that association. Replacing a photograph creates a new ID and starts a new story. Discovery reuses the existing photo likes and adds contextual comments through Super Notes.

An optional poll holds one question and three distinct choices. Selecting a choice stays on the viewer’s screen until they send a like or note. Those interactions keep a snapshot of the question and answer. Edits create a new poll ID and leave previous interactions readable. No votes, tallies or rankings are published. The private profile suggestions are local rules about missing or repeated content, brevity and conversation openings.

Discovery, Likes, Weekly Pick and the owner preview share the profile presentation. Discovery keeps the cover-photo navigation, swipe gestures, existing verification and safety controls, and persistent mobile actions. Existing demo avatars remain in place. Fresh demo data includes written prompts, photo stories and polls. To enrich existing fictional profiles in development after migrating, run `python -m app.scripts.seed --enrich-rich-demo` from `backend`. The command checks the seeded email and avatar identifiers, preserves existing photo files, and applies the enrichment at most once per eligible fictional profile.

## Voice storage and safety

The browser asks for microphone permission after the user chooses Record. AudioWorklet captures mono PCM locally with a sample-level 30-second ceiling. The user can preview or discard it before publishing. Playback starts on a separate action and uses native controls with a labelled speed selector. Browsers without the needed Web Audio features still support written and photo prompts.

The backend accepts a canonical mono 16 kHz, 16-bit PCM WAV stream with a fixed 44-byte header and consistent sample count. It rejects trailing bytes, extended headers, extra streams and mismatched formats without launching a decoder. The per-user storage cap defaults to 960,044 bytes and upload attempts default to eight per hour. Each account can have one active recording. Each replacement gets a new opaque ID. GET, HEAD and byte ranges recheck authentication and profile visibility. The service worker and reverse proxy bypass shared caching for media.

The migration stores the voice payload in SQLite, so database snapshots include the exact live version. The profile export includes the media reference and the owner can also download the WAV. Deletion, replacement and account removal take the previous recording out of the live database. A voice report identifies the exact version. An authorized campus moderator can play or remove that version while the report is pending and the clip remains active. The report remains if the recording was withdrawn, with playback unavailable. See [Data retention](DATA_RETENTION.md) for backup handling.

## Verification

- Fresh Alembic upgrade and an upgrade of a SQLite snapshot at `f1b2c3d4e5f6` passed. Compared the original columns of profiles, users, swipes, reports, matches and messages, including photo references. Both copies passed SQLite integrity and foreign-key checks.
- Complete backend suite passed with 48 tests, including Phase 3 and Phase 4A security regressions and four new rich-profile tests. The new tests cover invalid and oversized audio, quotas, current visibility on each request, byte ranges, withdrawn URLs, moderation, deletion, photo ordering and immutable poll responses.
- Vitest passed with two tests. TypeScript and the production bundle passed via `npm run build`.
- The normal local app was upgraded at `http://localhost:5173`. The pre-upgrade database snapshot passed its integrity check. All 34 fictional profiles were enriched, and every upload file hash and existing photo ID and URL matched the pre-upgrade state. The frontend, health, readiness, sign-in and worklet route passed local smoke checks. The normal local browser loaded the protected photo, caption and poll in the owner preview.
- Playwright passed all 40 tests with one worker and all 40 tests with two workers. The simulated voice capture test also passed three consecutive runs after making the Stop control wait for the worklet’s first audio frame. The Blind Match regression now waits for the block dialog to allow dismissal before asserting that Escape closes it.
- Playwright screenshots are under `frontend/playwright-report/phase-2m/`, including both themes at 360×800, 390×844, 430×932, 768×1024 and 1440×900. Recording verification uses a simulated browser audio stream. No physical microphone or device capture was tested.
- The production regression checks ran in the backend suite. Docker Engine was unavailable for a runtime nginx smoke test.

## Deferred work

Video prompts were evaluated and deferred. The existing local stack has no sandboxed video decoder or transcoder. A filename, MIME header or container header cannot establish safe decoding, true duration or metadata removal for arbitrary video. A future phase would need a constrained decode and re-encode path with resource limits, isolated execution and bounded private storage. This phase adds no video upload route.
