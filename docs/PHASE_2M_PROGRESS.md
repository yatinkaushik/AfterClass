# Phase 2M · Product Differentiation and Engagement

## Roadmap

- **2M.1 Rich Personality Profiles** — curated prompts, photo storytelling, private poll choices, protected voice and an updated profile presentation.
- **2M.2 Advanced Discovery and Matching** — seven discovery collections, a daily recommendation, optional profile details, and strict or flexible matching preferences.
- **2M.3 Campus Availability and Events** — Free After Class, campus events and partners, Study Buddy, and scoped activity conversations.
- **2M.4 Enhanced Conversations** — private conversation introductions, voice messages, message interactions, search, and reminders.
- **2M.5 Interactive Dating Games** — six asynchronous games, conversation invitations, private progress, mutual reveal and replay.
- **2M.6 Double Dates** — friend pairing, shared profiles, four-person consent, group chat, icebreakers and date planning.
- **2M.7 Campus Moments** — temporary campus posts with audience controls, protected photos, private activity and conversation context.
- **2M.8 Music and Date Experiences** — disclosed music preferences, private song exchanges and playlists, a date idea catalogue, shared plans and optional reflections.
- **Next task** — Product Polishing. Cloud deployment remains postponed.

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

## 2M.4 Enhanced Conversations

Romantic chat adds private Match Notes, up to three Opening Moves drawn from nine categories or written by the user, and context-aware starter drafts. A sent answer keeps its question even after the owner changes or removes the original. Suggestions use disclosed interests, shared artists, visible prompts, consented Daily Question posts, and the existing campus event partner eligibility rules. Users choose and edit any suggestion before sending.

The desktop split pane and full-screen mobile thread share the same composer, message options and theme tokens. Options include one reaction per participant, quoted replies, editing, deletion, and message reporting. Old quotes and search hits can open a single authorized message without paging through the whole history. Archived and muted conversations remain active. Search covers visible text within one match or across eligible matches.

The recorder reuses the profile voice worklet and WAV encoder. Voice messages have a 60-second maximum, a timer and audio-level meter, permission fallback, local preview, progress and retry. Playback uses native controls with seek and speed, starts only on request, and pauses any other AfterClass audio. Campus Hub keeps scoped text chat and adds type-specific starter drafts and confirmation when ending a connection. Anonymous Blind Match remains text-only until mutual identity reveal.

The opt-in reminder runs with existing hourly maintenance. It respects the global notification preference and private thread settings, and sends a generic reminder once for eligible incoming activity until there is new activity. Muting, archiving, blocking, suspended or inactive accounts, and a closed conversation prevent an alert. Reminders never set a response deadline.

Migration `4d01b2f851ed` adds six tables for preferences, conversation settings, reactions, hides, live WAVs, and report evidence, plus nullable metadata and a message paging index. It preserves the existing chat and user tables. Defaults allow 12 voice uploads per hour, 32 MB of live voice per sender, and a separate 32 MB evidence cap per reporter. Recordings expire after 90 days by default. Report evidence has a separate 30-day retention and campus moderator scope. Backups already include the additional SQLite tables. [Data inventory and limits](DATA_RETENTION.md#enhanced-conversations)

The WebSocket sends `conversation_updated` on content changes, `message_visibility_changed` on removal, and `conversation_closed` on termination. It sends IDs and flags and leaves the data read to authenticated HTTP. Scoped cache redaction and reconnect refresh remove unavailable previews. Moderators can page through earlier reports, and pending authorized reports can display bounded chat snapshots. Fresh fictional seeds include Opening Moves, private notes, a reply, an edited message, reactions, and an archived conversation. The normal database is upgraded without demo reseeding.

### 2M.4 verification

- Pytest passed all 66 tests, including the enhanced conversation and production security regressions. Coverage includes voice validation and quotas, authorization and revocation, concurrent reactions and withdrawal, idempotent retry, private quotes and search, archive and mute behavior, report evidence, retention, export, and account deletion.
- Both Vitest tests, the TypeScript check, and the Vite production build passed. All 59 Playwright tests passed with one worker and with two workers. Browser coverage includes synchronization, reconnect, failed upload retry, permission denial, unsupported recording, and playback. The recording tests use simulated input.
- Light and dark themes passed at 360×800, 390×844, 430×932, 768×1024, and 1440×900. Ten screenshots are stored locally in the ignored `frontend/playwright-report/phase-2m4/` directory. Physical microphone and mobile hardware testing remain outstanding.
- Fresh and copied-database upgrades passed SQLite integrity and foreign-key checks. The backed-up normal database upgrade preserved every legacy field across 29 tables and all 16,526 upload hashes, including the historical test files. The normal loopback app passed readiness and the chat route rejected guest access.
- npm audit reported zero vulnerabilities and pip-audit reported no known vulnerabilities in the installed Python environment. Docker Compose validation passed with placeholder settings. The Docker engine was unavailable for container regression runs.

## 2M.5 Interactive Dating Games

Chat and accepted Campus Hub conversations share one Games hub. Romantic matches can invite a partner to any of six games. Campus and Study Buddy conversations get Rapid Fire and Would You Rather with non-romantic question categories. Games use their own cards and history inside the conversation. Players can decline, withdraw, leave, hide their history or return to chat at any time. Anonymous Blind Match keeps its existing functionality until mutual identity reveal.

| Game | How it plays |
| --- | --- |
| Vibe Check | 60 questions across 10 categories. Choose or skip five or ten prompts, then compare only the questions both players answered. |
| Two Truths and a Lie | Alternate authors over two or four rounds. The author writes three statements and privately identifies the invented one. The guesser gets the statements. The reveal includes the answer and optional explanation. |
| Build a Date | Pick private preferences in seven categories and reveal a joint suggestion. Firm conflicts require a revision or an optional finish without agreement. A revision invalidates both confirmations. Both players confirm the same revision before the plan can be saved and shared into chat. |
| Rapid Fire | 52 short-text and choice prompts across eight categories. Five- and ten-question rounds reveal after both players answer or skip every question. |
| Would You Rather | 56 original choices. Answer independently over five or ten questions and compare shared and different choices. |
| Guess My Favourite | Alternate authors over two or four rounds across ten categories. Pick a curated option or write a custom favourite. The author judges free-text guesses as correct, close or different before the reveal. |

The v1 content library uses stable question IDs and stores a question and option snapshot per game. New survey rounds prefer questions outside the eight most recent games of that kind in the conversation. Results are factual comparisons and include optional discussion starters. Build a Date uses generic activity options and explicit mutual confirmation. Players arrange any actual meeting themselves.

Migration `9cc6ea3d51b7` adds six tables for sessions, submissions, action retries, history hides, notification links and private Campus game-notification settings. Serialized SQLite writes and uniqueness constraints prevent duplicate live invitations and submissions. The server checks scope, turn, expiry and plan revision. Its WebSocket events refresh authorized HTTP state and omit game answers. The notification center uses generic invitation, turn, reveal and completion notices, with the existing romantic mute and archive settings and a Campus conversation toggle. [Game architecture](ARCHITECTURE.md#conversation-games) · [Game authorization](SECURITY.md#conversation-games) · [Limits and retention](DATA_RETENTION.md#conversation-games)

Fresh development seeds include eight game examples between two existing fictional accounts. The normal database receives the additive schema upgrade and keeps its existing content. Games store text and identifiers in SQLite and use its existing backup process.

### 2M.5 verification

- Pytest passed all 80 tests, including the existing production security regressions. Game coverage includes all six rulesets, concurrent final answers and reveal, replay, invitation quotas and expiry, answer secrecy in HTTP and real WebSocket frames, plan revisions, campus isolation, activity consent, lifecycle revocation, moderation, export, deletion and retention.
- Both Vitest tests, TypeScript and the production bundle passed. All 63 Playwright tests passed with one worker and with two workers. Browser coverage includes resuming after refresh and reconnect, retrying a failed submission, mutual plan confirmation, private hides, keyboard focus and the Study Buddy catalogue.
- Chromium verification covered light and dark at 360×800, 390×844, 430×932, 768×1024 and 1440×900. Fourteen screenshots stay in the ignored `frontend/playwright-report/phase-2m5/` directory. Physical-device testing remains outstanding.
- Fresh and legacy-database upgrades passed integrity and foreign-key checks. The normal SQLite upgrade preserved 195 rows across all 35 existing tables and all 16,526 upload hashes, including the historical test files. The restarted loopback frontend and database passed readiness, and guest game requests returned 401 with private no-store caching.
- npm audit and pip-audit reported no known vulnerabilities. Docker Compose configuration passed with example settings. Container runtime tests remain outstanding because the Docker engine was unavailable.

## 2M.6 Double Dates

Double Dates opens from Discovery. Friends pair using a 256-bit one-use code shared directly. A signed-in, eligible campus peer claims the code and reviews the invitation before accepting. A shared profile goes live when both friends approve the same revision. Either can pause discovery or dissolve the pair. A draft can be reviewed while the previous approved version remains visible. Publishing changes invalidates outstanding pair interest and pending group confirmations.

Pair discovery loads bounded campus pages and checks all four accounts and all cross-pair preferences before presenting a card. It ranks eligible cards within a page using disclosed interests and activity overlap. Saves and passes belong to the person who chose them. One friend can propose interest, and both friends must approve before the other pair sees it. Reciprocal completed interest creates a proposal with four independent confirmations. A decline closes the proposal quietly. The chat opens atomically after the fourth current confirmation.

Confirmed groups have a private text and voice conversation with search, replies, reactions, time-limited edits and withdrawal, private hides, unread indicators, mute, archive, reporting and departure. Group typing signals and individual read receipts are omitted. Existing two-person conversations keep their own permissions and behavior. The group uses the existing recording controls, WAV validation, range playback, upload quota and moderation queue. Optional pair photographs are re-encoded with metadata removed. Both types of media recheck access on every request.

The group hub includes 32 original conversation starters and optional suggestions based on disclosed shared interests. A five-question Group Vibe Check reveals once all four people answer or skip. Group planning collects six private categories, presents options that honor firm preferences, and supports a participant-entered public venue name. Every revision needs four new approvals. Agreed plans can be saved, shared in chat or cancelled. An agreed plan records the group’s choice of activity. Participants arrange any meeting themselves.

Blocking, departure, pair dissolution, suspension or account deletion can revoke the whole group. The normal closure removes ordinary group content and retains separately scoped moderation evidence. A pair-only pause stops discovery and pending decisions while leaving already confirmed groups available. Pausing an individual profile or entering Incognito closes its groups and pauses its pair. Notifications are generic. WebSocket updates contain no profiles, messages, answers or votes. [Double Dates architecture](ARCHITECTURE.md#double-dates) · [Security](SECURITY.md#double-dates) · [Retention](DATA_RETENTION.md#double-dates)

Migration `c3674c5fae11` adds 23 tables and keeps the existing user, match, chat, game and activity schemas. Fresh development fixtures use only existing fictional accounts and approved procedural avatars. The fixtures include a claimed invitation, published profiles, an interest awaiting approval, proposed and confirmed groups, messages, a Vibe Check and saved and proposed plans. The normal local database is upgraded without seeding those examples.

The Phase 2M.5 two-player game engine remains scoped to two participants. Group Vibe Check uses its own four-person state and reveal rules. A broader multiplayer conversion is deferred.

### 2M.6 verification

- Pytest passed 93 tests, including existing two-person conversations and production security regressions. New tests exercise one-use friend codes, concurrency, pinned profile and consent revisions, four-person eligibility, group media, withdrawal and search privacy, WebSocket payloads, sealed Vibe Check choices, plan conflicts, blocking and departure, account deletion and retention.
- Both Vitest tests, TypeScript, and the production build passed. The isolated Chromium runs covered both themes at 360×800, 390×844, 430×932, 768×1024 and 1440×900. The 24 local screenshots in `frontend/playwright-report/phase-2m6/` include pair discovery, four-person review, group chat, Vibe Check and the planner. Physical devices and microphones remain untested.
- All 67 Playwright tests passed with one worker and with two workers. One intermediate parallel run timed out in the existing 360×800 Rich Profile test. The full two-worker rerun passed.
- Fresh and copied-database upgrades passed integrity and foreign-key checks. The normal upgrade preserved 195 rows across all 41 existing tables and all 16,526 upload hashes. The restarted local frontend and database passed readiness. Guest Double Dates API and group voice requests returned 401 with private no-store caching.
- npm audit and pip-audit reported no known vulnerabilities. The Docker Compose template passed configuration validation with example settings. The Docker engine was unavailable for container runtime tests.


## 2M.7 Campus Moments

Phase 2M.7 adds a dedicated hub at `/moments` and a three-item Discovery preview. Recent, Unseen, Saved and My Moments keep the feature optional. The composer previews text, one protected photo, polls with two to four distinct choices, music metadata, and general campus activities. Music links are canonical HTTPS links for Spotify, Apple Music or YouTube Music. The server does not fetch them. Local drafts use account-scoped tab storage for text and settings. Logout or account switching clears the draft, and reopened photo drafts ask the user to select the file again.

The default audience is current romantic matches. Campus sharing requires confirmation and applies the existing mutual Discovery rules to eligible students. A selected audience has up to 20 named recipients drawn from current matches or accepted one-to-one Campus Hub connections. Each grant pins the relationship used for authorization. Expired events and ended relationships revoke access. Changes that widen an audience require explicit confirmation. Students can disable participation, hide a post or mute an author. Bookmarks and seen state are private. During an anonymous Blind Match the Moments feed is paused for the entire account, which avoids revealing an anonymous partner through changes to an individual card.

The server applies expiry and audience authorization to feeds, bookmarks, direct links, photo requests, chat references, inbox updates and export references. The feed considers recent posts, shared disclosed interests and authorized connections, and alternates authors within each bounded candidate page. Chronological sorting is available. The data model records no public view counts, aggregate reaction counts or voter identities. Poll results display only for authors and participants who have voted, after at least three eligible votes by default. Voters may change one stored choice until expiry. The poll content stays fixed after publication.

Connected participants can exchange six private reactions or reply in the exact existing chat. Wider audience viewers can confirm a contextual like and optionally send a short note through Likes. A contextual like by itself cannot create a match or open a chat. Ordinary explicit reciprocation remains available through Likes. Chat replies store a live context link and preserve independently written reply text. Revoked or expired links display a neutral placeholder. Group chats are outside the selected audience and reply scope.

In-app reaction, reply, contextual-like, poll and moderation notices are generic and preferences apply. Poll updates are opt-in. Publishing does not create inbox notifications. Content-free, session-checked `moment_changed` and `moment_access_changed` events prompt authorized clients to refresh or clear cached content. The client also removes expired feed items and chat context using the server-provided deadlines.

Migration `c88a7462a371` adds 12 tables at revision `c3674c5fae11` with no changes to legacy tables. The new rows contain posts, preferences, selected grants, photo bytes, poll options and votes, private reactions and viewing state, muted authors, notice links, reply links and report evidence. The existing SQLite backup covers the new storage. Hourly and moderator maintenance remove expired interactions and photo bytes. The optional private archive keeps only authored text and captions. Reports can retain separate scoped evidence for the existing report window. [Retention details](DATA_RETENTION.md#campus-moments)

| Setting | Default |
| --- | --- |
| `MOMENT_HOURS` | 24 hours |
| `MOMENT_ACTIVE_LIMIT` | 5 active posts per account |
| `MOMENT_TEXT_LIMIT` | 320 characters |
| `MOMENT_PUBLISH_PER_HOUR` | 6 successful new posts per account |
| `MOMENT_UPLOADS_PER_HOUR` | 5 upload attempts per account |
| `MOMENT_PHOTO_QUOTA_BYTES` | 6,000,000 active and staged photo bytes per account |
| `MOMENT_POLL_MIN_VOTES` | 3 eligible votes |
| `MOMENT_ARCHIVE_DAYS` | 30 days |

Fresh fictional development databases include all five types, an archived example, varied audiences, a private reaction and a bookmark. The postcard is drawn by the demo seeder using Pillow. Existing normal databases start with empty Moment tables. Video Moments and music playback are deferred. Collaborative playlists and Pass the Aux belong to Phase 2M.8.

### 2M.7 verification

- Pytest passed all 112 tests, including 19 Campus Moments cases and the existing production security and readiness regressions. Vitest passed both tests. TypeScript and the production build passed.
- A fresh database migrated through all revisions to `c88a7462a371`. An isolated copy of the normal database upgraded from `c3674c5fae11` and preserved all 195 rows across 64 existing tables. Both database integrity and foreign-key checks passed.
- The normal upgrade used a verified SQLite backup and preserved the same 195 legacy rows and all 16,526 upload hashes from Phase 2M.6. After startup, the backend health and database readiness checks passed, the Moments route served the frontend, and unauthenticated feed and protected-photo requests returned HTTP 401.
- All 70 Playwright cases passed with one worker and again with two workers. The three Moments scenarios also passed a focused serial rerun against the final frontend build. Headless Chromium verified both themes at 360×800, 390×844, 430×932, 768×1024 and 1440×900. The 22 fictional screenshots remain in ignored local test output.
- npm audit and pip-audit reported no known vulnerabilities. Docker Compose configuration validation passed using the checked-in production template in an isolated directory. The Docker engine was unavailable, so production runtime regressions used the backend suite.
- The staged Gitleaks scan found no leaks. The review covered source, migrations, tests and documentation. Private runtime data, database snapshots, build outputs and generated screenshots were excluded.

## 2M.8 Music and Date Experiences

Discovery's Campus extras and eligible chats link to the music and date hubs. Music profiles retain artists, genres and the original anthem field. Members can add, reorder or remove favourite tracks and albums, a current track, concert memories and six curated prompt choices. Disclosure can be changed without erasing the owner's entries. Same Frequency compares normalized artist and genre labels, title–artist pairs, anthems and eligible shared music interests. It leaves ordinary discovery scoring independent of music participation.

Pass the Aux uses the two-person game engine and a versioned library of 42 original themes. A pair can choose three or five rounds. The designated theme chooser can change the theme before a submission arrives. Each person submits metadata or skips privately. Once both have acted, either can reveal the round. Revealed picks support reactions, editable chat starters, explicit chat sharing, playlist additions, and replay. Game notifications contain generic status text.

Playlists belong to one live romantic conversation. Both members can edit the title and description, contribute, react and reorder the full current track ID set against its version. Duplicate matching normalizes the track, artist and optional edition. Distinct editions can coexist. Each participant controls removal of their own contributions. Either can archive or close the playlist. The owner can delete a playlist while it contains only their own tracks. Closing revokes ordinary access for both. A saved playlist contribution is separate from its source chat card.

Music cards in romantic chat resolve the current playlist or a revealed exchange through the conversation's authorization checks. An accepted Campus Hub conversation supports standalone track metadata. Missing, withdrawn or expired sources use the existing neutral chat treatment or “Music unavailable.”

Music links are optional. Server validation accepts direct HTTPS routes on `open.spotify.com`, `music.apple.com`, `www.youtube.com` or `youtube.com`, `music.youtube.com`, `youtu.be`, `soundcloud.com`, artist subdomains of `bandcamp.com`, and `www.jiosaavn.com` or `jiosaavn.com`. Canonicalization preserves only the relevant track or album path and required identifiers. The API validates and stores text. The browser opens a link only when the user chooses it. AfterClass adds no provider accounts, playback, fetching, artwork, lyrics or recordings.

The date hub links the existing Campus Date Ideas and Build a Date flows to a reusable versioned library of 60 original ideas across 12 categories. Users can browse the generic catalogue and bookmark ideas without a match. Filters include activity, category and indicative budget. The library describes general activities, settings and planning considerations.

Date Roulette uses an independently submitted set of optional firm and flexible choices from each participant. It tests each idea with one general time window, one setting and one food option at a time. It discards combinations that fail either person's firm rules. Among the remaining possibilities, it ranks by the number of satisfied preferences and breaks ties with a deterministic hash of the session and candidate details. Rerolls set aside previously rejected ideas for that session. A conflict shows an empty state and leaves preferences unchanged until a participant voluntarily edits their own choices.

The bucket list supports curated or custom suggestions, private saves and independently expressed interest. A mutual badge requires both to express interest. A proposal reuses the existing game plan and exact revision consent. A material revision removes existing approvals. Either participant can withdraw pending consent or cancel an agreed plan. Completion requires each participant to explicitly confirm that the activity took place.

A reflection is optional for an agreed or completed plan. An author can edit or delete their own answers and notes. The other person receives only the mutual-interest result after both say the activity happened, express interest in meeting again and choose to share that interest. Any new meeting requires a separate proposal and confirmation.

Migration `9a25ebd7c163` adds eight SQLite tables for experience metadata. They store structured text and identifiers. Defaults are five active playlists per match, 100 tracks per playlist, 40 bucket suggestions per match and 90 days of experience retention. `PLAYLIST_ACTIVE_LIMIT`, `PLAYLIST_TRACK_LIMIT`, `DATE_BUCKET_LIMIT` and `EXPERIENCE_RETENTION_DAYS` configure those values. Game invitations, active windows and history use the existing `GAME_*` limits. The API rate-limits writes and uses the existing notification preferences and conversation mute and archive state. Updates send content-free invalidation hints, then HTTP rechecks access. [Storage and consent](DATA_RETENTION.md#music-and-date-experiences)

Fresh isolated demos include fictional artist preferences, a playlist, pending and completed Aux sessions, a Roulette suggestion and proposed and agreed dates. The normal upgrade started the new tables empty. External playback and playlist sync remain provider-side. Double Dates planning uses its four-person consent flow.

### 2M.8 verification

- Pytest passed all 123 tests, including 11 new experience cases and the existing 11 production security and readiness regressions. Vitest passed both tests. TypeScript and the production build passed.
- Playwright passed all 76 tests with one worker and all 76 with two workers. Music and date views passed at 360×800, 390×844, 430×932, 768×1024 and 1440×900 in both themes. Browser coverage includes keyboard focus, realtime reconnection, mutual reveal, incompatible date constraints and removal of revoked content. Representative fictional captures are in the ignored `frontend/playwright-report/phase-2m8/` directory. The viewport checks used Chromium simulation.
- Fresh migration created 84 application tables. The isolated and normal upgrades passed SQLite integrity and foreign key checks and preserved all 195 rows across the 76 legacy tables. The verified normal backup preceded the additive migration. All 16,526 upload hashes matched the Phase 2M.7 manifest.
- The normal loopback application restarted successfully. Health and readiness passed. The two frontend routes returned HTTP 200 and unauthenticated requests for the library, scoped music and scoped dates returned HTTP 401.
- npm audit and pip-audit reported zero known vulnerabilities. The production Compose configuration validated with placeholder settings. Container runtime checks remain outstanding because the Docker engine was unavailable.
- Gitleaks found zero leaks in the staged changes. The staged privacy and asset review covered 73 source, migration, test and documentation files. It verified the eleven approved screenshots and excluded runtime data and generated captures.

## 2M.9 Product Polishing and Experience Refinement

The local work starts from `ac90ed61df45b52c498736b6caa9320a392122c6`. The baseline audit captured 20 routes in both themes at 360×800, 390×844, 430×932, 768×1024, and 1440×900. All 200 baseline views loaded without page-level horizontal overflow. The visual review identified a crowded Discovery header, desktop navigation taking the left quarter of the tablet, and inconsistent heading scales on the experience pages. The keyboard review focused on signed-in landmarks, disclosures, route changes, and chat actions.

- Discovery groups its existing campus entry points in one shortcut row and preserves contextual actions and filters. The photo card starts 87 pixels higher at 390×844. The name and age now fit above the fixed action buttons in the sampled view.
- The signed-in shell adds a skip link, page titles, an active navigation indicator, and a notification preview that closes when focus or a click moves outside it. Tablet layouts use the bottom navigation through 1023 pixels. Campus Hub, Campus Moments, Double Dates, music and dates use the same heading scale. Chat keeps 44-pixel header controls on compact phones.
- The landing page defers the account form until a visitor opens it. Discovery retains its swipe distance and direction rules with native pointer events and a reduced-motion-aware CSS transition. The unused animation dependency was removed. The local Vite watcher excludes generated browser reports and test results.
- The read-only preservation check compared all 195 SQLite rows across 84 tables and all 16,526 upload hashes before and after the local restart. Isolated fresh and upgrade databases reached `9a25ebd7c163`. The approved repository screenshots and existing local media were preserved.

### 2M.9 verification

- All 123 backend tests and both Vitest tests passed. TypeScript and the production build passed. The acceptance build passed all 77 Chromium tests serially and in parallel. A separate serial run passed all four Double Dates cases after the keyboard test was updated to wait for the date plan control to become enabled.
- The paired visual audit recorded 200 views per build across 20 routes and ten viewport and theme combinations. Both builds loaded every view with the expected theme and zero page-level horizontal overflow. The ignored `frontend/playwright-report/phase-2m9/` directory contains the measurements and fictional before-and-after captures.
- The restarted local app served the landing page and signed-in entry routes. The API and SQLite readiness checks passed. Anonymous requests for profile, matches, and music experience data each returned HTTP 401.
- npm audit and pip-audit reported zero known vulnerabilities. Docker Compose configuration passed with example settings. Container runtime verification requires an available Docker engine.
- Gitleaks found zero leaks in the working diff. The privacy and asset review confirmed that all eleven approved screenshots are preserved and private runtime files and generated captures are excluded.

### 2M.9 before and after

Both builds ran in the same paired Chromium benchmark, using five fresh contexts per route, isolated fictional data, loopback requests, and blocked external requests and service workers. The timing ends when the route heading is visible. The gzip values are calculated from the JavaScript requested at that point.

| Measurement | Phase 2M.8 | Phase 2M.9 local build |
| --- | ---: | ---: |
| Landing JavaScript | 462,960 bytes | 325,946 bytes |
| Landing JavaScript, gzip | 145,759 bytes | 103,864 bytes |
| Landing median to heading | 173 ms | 110 ms |
| Discovery JavaScript | 660,590 bytes | 398,220 bytes |
| Discovery JavaScript, gzip | 215,882 bytes | 133,082 bytes |
| Discovery median to heading | 326 ms | 262 ms |
| Discovery photo starts at 390×844 | 474 px | 387 px |
| Discovery name and age end at 390×844 | 793 px | 706 px |

The mobile Pass button starts at 720 px in both samples. The new notification badge's text and surface colours measure 6.50:1 in dark mode and 6.84:1 in light mode. Chromium reported zero installability errors for both builds. Timing describes this local run. Physical phones, screen readers, and container runtime testing remain release follow-ups.

The final acceptance build measured 103,887 bytes gzip for landing and 133,104 bytes for Discovery. The earlier paired measurement above uses the same machine and conditions for the before and after runs. The final spot check confirmed the JavaScript savings and zero installability errors.

### Acceptance follow-up

The supplied brief and evidence are tracked in the [26-item acceptance review](PHASE_2M9_ACCEPTANCE.md). The follow-up adds 320×568 and 1024×768 checks, a delayed account-form check, and an offline test with an active session. The 80 additional views matched the expected theme and fit their viewport. Onboarding adds step-specific guidance, focuses invalid fields and groups optional music fields using the existing server draft contract. Campus Hub explains each participation type, and the music and dates pages announce failed loads. Date ideas provide a direct reset when no ideas match the selected filters.

Run the read-only media audit from the repository root. The optional inventory contains private relative filenames and hashes. Write it to an ignored local directory and keep it out of Git.

```powershell
.\backend\.venv\Scripts\python.exe scripts/audit-media.py
.\backend\.venv\Scripts\python.exe scripts/audit-media.py --inventory > frontend/playwright-report/media-cleanup-inventory.json
```

| Upload category | Files | Bytes |
| --- | ---: | ---: |
| Referenced profile photos | 34 | 280,261 |
| Unreferenced files | 8 | 64,935 |
| Historical test artifacts | 16,483 | 263,098,388 |
| Repository placeholder | 1 | 0 |
| Total | 16,526 | 263,443,584 |

The audit found zero missing referenced names, duplicate active files or pending verification evidence. Across the inventory, 15,963 copies beyond the first matching digest consume 131,564,107 bytes. A duplicate match or an unreferenced classification is evidence for manual review before considering cleanup. The scan leaves every file in place.

## 2M.10 Final Verification and Release Candidate

The release verification covered the existing feature journeys, security and moderation boundaries, performance, database integrity, and isolated recovery. The production Compose images ran locally as unprivileged users behind HTTPS with a mocked SMTP sink. Windows and container recovery passed into separate storage. The normal app startup and all 195 database rows and 16,526 upload hashes were verified after the exercise.

The audit scoped email verification and recovery codes by purpose, made code use atomic, removed sensitive URL fields from production access logs, and made Windows backup traversal failures visible. The release report records the test evidence, performance measurements, readiness matrix and remaining gates for an invite-only beta. [Phase 2M.10 release candidate](PHASE_2M10_RELEASE_CANDIDATE.md)
