# Phase 2N launch strategy

Launch V1 focuses on dating and meaningful connections between verified students at the same campus. The five primary destinations are Discover, Likes, Secret Crush, Chats and Profile. Notifications, settings and campus moderation remain accessible from the existing shell.

## Launch V1 core

- Campus email verification, account recovery, 18+ confirmation, privacy choices and profile preview.
- Discovery, Most Compatible, contextual likes and compliments, incoming and outgoing likes, matching, unmatching, and Secret Crush.
- Personality profiles, optional prompts, photos, captions, polls, protected voice prompts and photo verification.
- Text and voice chat, Opening Moves, Match Notes, search, reactions, replies, edits, read receipts, conversation reminders and user-authored conversation history.
- Notifications, blocks, reports, campus-scoped moderation, account export and account deletion.

Core controls have no release switches. Onboarding keeps the existing draft steps and consent checks. Students can skip optional profile details and return to them later. Music fields appear when the campus enables Music Chemistry. Skipping or disabling the editor preserves saved preferences.

## Configurable inventory and presets

All 21 switches default to disabled. Each preset is cumulative and can be customized after applying it. The last two presets currently produce the same settings because Campus Ecosystem introduces the remaining switches. Full Experience explicitly enables the entire inventory, including future flags added to it.

| Preset | Additional switches | Dependencies |
| --- | --- | --- |
| Launch V1 | Core experience only | None |
| Icebreakers and Games | Interactive games, Daily Question, Blind Match | Group Vibe Check also requires Double Dates |
| Music Experiences | Music Chemistry, Same Frequency, Pass the Aux, collaborative playlists | Same Frequency, Aux and playlists require Music Chemistry |
| Dating Experiences | Collaborative date planning, Date Roulette, Date Bucket List, private post-date reflections, Campus Date Ideas, Double Dates, Standouts, Weekly Pick, Common Ground, New Faces and Second Chance | Roulette and reflections require date planning. Bucket List requires date planning and Roulette. Group plan controls also require Double Dates. Common Ground, New Faces and Second Chance share one switch. |
| Campus Ecosystem | Campus Moments, Campus Events, Study Buddy, Hangouts, Free After Class | Campus Hub appears when Events, Study Buddy or Free After Class is on. A Moment shared to a campus conversation also requires that conversation’s feature. |
| Full Experience | All switches | All prerequisites are enabled |

## Administration

Open **Admin → Manage release features**. A verified campus administrator can choose inherited, enabled or disabled for each feature at their own campus. A verified administrator whose account email is in the server-side `FEATURE_FLAG_OPERATOR_EMAILS` list can manage global settings or another campus. Leave that list empty until an operator is explicitly assigned. The operator list comes from server configuration and requires a service restart after changes.

Global settings apply where a campus inherits. A campus can explicitly enable an inherited-off feature or disable an inherited-on feature. A preset writes a complete set for the selected scope. Applying a global preset leaves explicit campus overrides in effect. Use the scope selector, enabled-state preview, dependency labels, and scope-specific change history to confirm a release. The preview above the apply action lists the preset’s enabled features. Enabling a feature with unmet dependencies is rejected. Disabling a prerequisite suppresses its dependents while retaining their configured selections.

Revision `a3e61d24b710` adds `feature_overrides`. Each row stores a feature and a scope, with scope zero for global and positive IDs for campuses. Flag writes and their audit records commit together. The existing administrator audit table records actor, scope, timestamp, preset and before/after values. The front end reads the effective settings through an authenticated, non-cacheable API.

## Transitions and safety

- After a change commits, authenticated requests use the persisted settings. Hidden routes, actions and protected media check authorization independently of navigation. Disabling a feature sends a payload-free WebSocket refresh to affected authenticated sessions. Reconnect and periodic refresh cover interrupted clients.
- Existing matches remain core chat records, including matches originally made through Weekly Pick or Blind Match. Previously sent text remains part of the authorized conversation. Disabled playlist, Aux and Moment attachments use neutral unavailable states. Older mixed Campus Hub notices without a source kind stay hidden during a partial campus release.
- Pending invitations, games, profiles, groups, playlists, plans and posts remain stored. Their existing expiration and retention clocks continue to run. Re-enabling restores records that are still eligible and within retention. Changing a switch does not create matches, submit consent, extend expiry or send a catch-up notification.
- Personal export and deletion, core blocks and reports, and authorized moderator evidence remain available. Existing feature-specific safety actions still enforce participant or moderator scope. Already downloaded copies are outside server-side revocation.

## Verification

The new tests exercise Launch V1 and Full Experience on the same account, each individual toggle, campus isolation, administrator authority, required features, contextual visibility, retained data and in-session WebSocket refresh. Existing browser journeys explicitly initialize their isolated databases with Full Experience.

The rollout uses the existing Phase 2M.10 production container setup. Apply the additive migration before starting the updated API. The first startup with an empty override table uses Launch V1.

### Final verification

- Backend: 130 tests passed on the final patch, including the recommendation-isolation regression.
- Frontend: 2 Vitest tests passed, TypeScript and production build passed, and all 78 Playwright tests passed serially and in parallel. The Launch V1 browser check covers both themes and seven viewports from 320×568 through 1440×900, and verifies the five primary destinations and feature re-enablement.
- Docker: isolated production images passed the migration, secure local HTTPS, authenticated feature enforcement, Campus scope, dependency suppression, live WebSocket invalidation and restart persistence checks. The isolated project was stopped after verification. After the final discovery-only ranking fix, Docker Desktop’s service was stopped and its engine pipe unavailable. It was not restarted because that could change the state of existing user containers. The final backend suite passed against the updated source.
- Database: fresh and copied upgrade migrations passed SQLite integrity and foreign-key checks. The normal database advanced from `9a25ebd7c163` to `a3e61d24b710`. The phase-start snapshot contained 196 rows across 84 prior tables and 16,526 upload hashes. Those rows and media hashes were preserved, with the additive override table initialized empty.
- Security and publication: the staged patch contains only source, migration, tests, the safe environment template and documentation. No runtime media, generated assets or dependencies changed. Gitleaks found no leaks, `npm audit` and `pip-audit` found no known vulnerabilities, and the exact staged patch passed the local path, runtime exclusion and fictional-address checks.
- Discovery privacy review found that an enabled collection could still compute a hidden shared-music signal while Music Chemistry was disabled. Candidate generation now receives the effective feature setting, so that signal cannot affect collection relevance, ranking or explanations in that state. The focused regression confirms the signal disappears while it returns when explicitly enabled.

The normal local app is running with the new migration and Launch V1 defaults. Since `feature_overrides` is empty, no campus-specific release has been enabled on the normal database.
