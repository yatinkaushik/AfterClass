# Phase 2M · Product Differentiation and Engagement

## Roadmap

- **2M.1 Rich Personality Profiles** — curated prompts, photo storytelling, private poll choices, protected voice and an updated profile presentation.
- **2M.2 Advanced Discovery and Matching** — seven discovery collections, a daily recommendation, optional profile details, and strict or flexible matching preferences.
- **2M.3 Campus Availability and Events** — Free After Class, campus events and partners, Study Buddy, and scoped activity conversations.
- **Next task** — review the Campus Hub with fictional accounts and agree on the scope of 2M.4. Cloud deployment remains postponed.

Public source preparation is tracked separately in [Phase PUB](PUBLICATION.md).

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

## 2M.2 Advanced Discovery and Matching

Discovery now offers For You, Most Compatible, Standouts, Same Frequency, Common Ground, New Faces and Second Chance in a single collection navigator. Collections reuse profile cards, contextual likes, Super Notes, polls, protected media and the mobile action bar.

Hard eligibility applies before ranking. Collections enforce active campus and account status, completed onboarding, blocks, reports by the viewer, pause and incognito visibility, mutual age preferences, and strict preferences on both sides. Explicit friendship and activity searches keep the existing social-search behavior for gender preferences. Second Chance reads existing passes, excludes reported or blocked accounts, and removes a profile from that collection after a second pass.

Profile attributes and matching preferences have separate controls. An undisclosed or missing attribute contributes no preferred match and does not satisfy a dealbreaker. Explanations use only mutually disclosed details and existing shared music. Discovery cards omit numerical scores. Existing matches keep their legacy stored score for compatibility with their API.

Defaults for `DISCOVERY_RANKING_WEIGHTS` are intent 7, interests 4, music 3, lifestyle 2, preferred matches 3, profile content 1, rotation 4 and freshness 2. Use a JSON object to override individual weights. Matching counts are capped before summing. Standouts also favors distinct written responses and photo stories. Voice works through the original protected playback and carries zero ranking weight. New Faces uses a 30-day profile completion window and omits completion timestamps from responses. Existing profiles without a known completion date remain eligible in other collections.

Most Compatible stores one candidate, or an empty result, per campus-local day. Existing campuses use Asia/Kolkata. Authorized campus creation can specify another available IANA timezone. The daily choice rechecks eligibility on each fetch and swipe. A withdrawn or already actioned choice leaves the slot empty until midnight. Ranking favors choices outside the last five recommendations and avoids the current Weekly Pick when an alternative exists. Weekly Pick retains its independent weekly schedule and decision.

Collection requests use keyset pagination over 36-candidate batches. Daily and weekly selection each rank up to 144 candidates per request. The bounded sample can miss otherwise eligible choices on large campuses. The lead position rotates within a six-profile shortlist, and switching collections defers recently viewed profiles when alternatives are available. Small collections may overlap. No view-based popularity counts are collected.

Migration `d72a9cc80b02` adds settings, campus timezone, completion dates, a Second Chance marker and one daily record per viewer. Development seed enrichment is restricted to the 34 seeded fictional email and avatar pairs. Fresh seeds include the changes. Use `python -m app.scripts.seed --enrich-discovery-demo` from `backend` for an existing development database.

### 2M.2 verification

- Fresh and copied-checkpoint upgrades passed. Legacy column data matched in every existing table, including protected media, polls, matches, messages and swipes.
- The local database passed its integrity check at the Phase 2M.1 revision after the shutdown. The interrupted browser run and final backend run were restarted with isolated storage.
- The complete backend suite passed all 53 tests, including applicable Phase 3 and Phase 4A security regressions. New tests cover mutual eligibility, undisclosed preferences, recommendation stability and midnight rotation, visibility changes, pagination query bounds, Second Chance and contextual poll likes.
- Vitest passed both tests. TypeScript and the production build passed.
- The normal local database was backed up and migrated. All 16,526 upload hashes matched, and the legacy photo references, voice records, polls, users, matches, chats and interactions were preserved. All 34 fictional profiles were enriched. The restarted local browser verified sign-in, Most Compatible, authenticated photo access and the matching-preference editor.
- All 48 Playwright tests passed in both serial and two-worker runs, including Weekly Pick and the gesture and contextual-like regression. The latter uses an isolated fixture without seeded reciprocal likes so its Outgoing assertions do not depend on ranking order.
- Ten screenshots in `frontend/playwright-report/phase-2m2/` cover light and dark at 360×800, 390×844, 430×932, 768×1024 and 1440×900.

## 2M.3 Campus Availability and Events

Campus Hub is reached from Discovery’s Campus extras and links to the existing Hangouts and Date Ideas screens. It shares the same dark and light theme tokens and the existing notification inbox. Its four sections cover availability, events, academic discovery and invitations.

Free After Class uses explicit, temporary listings. Preset windows use campus-local time. Custom windows support quarter-hour increments, begin within a week and last at most 48 hours. Free Now lasts two hours. Listings are editable, pausable and removable. Students who share availability see compatible activity and window overlaps and can filter by activity, window, intention or a disclosed shared interest. Free text rejects common contact, private room, coordinate and personal schedule formats. The app collects no device location.

Study Buddy requires both students to have an active voluntary study listing. A one-time study listing lasts seven days, and a recurring interest lasts 28 days. Academic eligibility uses campus membership, age and safety status, blocks, reports, pause and Incognito settings, and existing same-department or same-year exclusions. It does not use romantic preferences. Campus invitations require recipients to accept explicitly, including friendship and dating activity invitations. Dating additionally checks existing mutual dating preferences. Activity conversations live in Campus Hub and cannot create romantic matches or add either participant to Chats.

Requests expire within 48 hours or sooner if the activity window ends. A pair may have only one live invitation or connection and must wait seven days before a repeat invitation. Sending is capped at five invitations per hour and eight pending invitations. An accepted conversation lasts up to 14 days and event conversations close by the event’s end. Either student can end the connection. Blocking, reporting the peer, suspension, pause, Incognito and account deletion prevent continued access. Inbox alerts for invitations, accepted invitations, event changes or cancellations and initial conversation messages respect the existing activity preference.

Campus events start as drafts visible only to the submitter and campus moderators. Moderators can edit, publish and cancel within their campus. Public venues come from that campus’s configured list. An optional HTTPS event link is displayed as an external link. Interest is private by default, and partner browsing requires explicit opt-in from both students and compatible intentions. Withdrawing interest or disabling partner discovery ends pending invitations for that event. Cancellation ends partner discovery and associated conversations.

Migration `e83b0ca91703` adds five tables for listings, events, attendance interest, invitations and activity messages. Existing tables and media formats remain intact. The four local demo events are labelled fictional and include published, expired and cancelled examples. Existing demos can be enriched with `python -m app.scripts.seed --enrich-campus-demo` from `backend`. The command matches known fictional emails and demo avatar IDs and applies demo changes at most once per profile.

### Upload storage audit

`python scripts/audit-media.py` from the repository root performs a read-only scan. The database and upload path can be supplied with `--database` and `--uploads`. The report contains counts and sizes without filenames or media contents.

| Category | Files | Bytes |
| --- | ---: | ---: |
| Referenced profile photographs | 34 | 280,261 |
| Active verification evidence | 0 | 0 |
| Historical test artifacts in 33 populated directories | 16,483 | 263,098,388 |
| Unreferenced root images | 8 | 64,935 |
| Repository placeholder | 1 | 0 |
| Total | 16,526 | 263,443,584 |

All referenced photographs resolve. The audit found 15,963 duplicate copies beyond the first copy of each digest, accounting for 131,564,107 bytes. There were no duplicate copies among current referenced photographs and no verification records or SQLite voice payloads in this local database. The unreferenced root images and historical test directories were preserved.

Current Playwright workers already use separate database, upload and outbox directories. Pytest’s injected fixtures isolated requests, but app startup could still use the normal database and storage. The pytest configuration now assigns a disposable database, uploads directory and outbox before backend imports. Startup and request isolation are tested separately from the historical audit.

For a cleanup dry run, first take a consistent database and uploads backup and confirm that both can be restored. Run the audit against each copy using its matching database. Review historical test directory names, files classified as unreferenced, verification records, and all current profile references. Treat identical digests as evidence of duplicate content only, since different referenced paths can still be required. A cleanup plan should list exact paths, compare the manifest against a fresh audit immediately before any move, and preserve a quarantine copy until a restore check passes. Any move or deletion requires separate authorization. The audit does not move, delete or rewrite files.

### 2M.3 verification

- Fresh and copied-checkpoint upgrades passed integrity and foreign-key checks. All original columns matched in the 24 legacy tables.
- Focused backend tests passed for availability, concurrent requests and acceptance, spam limits, event consent and cancellation, blocking, suspension, deletion, and pytest startup isolation.
- The complete backend suite passed 59 tests, including production security regressions, Hangouts, and Discovery. Vitest passed both tests, and TypeScript and the production bundle passed.
- The loopback app was backed up, upgraded and restarted. All 16,526 upload hashes matched the Phase 2M.2 manifest, and all protected legacy records matched the database snapshot. A browser smoke test passed sign-in, the Discovery entry to Campus Hub, availability, Study Buddy, fictional event states and authenticated photo access.
- All 56 Playwright tests passed with one worker and with two workers. Eleven screenshots in `frontend/playwright-report/phase-2m3/` cover both themes at 360×800, 390×844, 430×932, 768×1024 and 1440×900, with an additional mobile availability view.

Activity conversations refresh while open in Campus Hub. They use the original in-app activity notification preference and a separate conversation list in Invitations. Demo announcements and time-limited listings are seeded once, then expire on the same rules as other listings.
