# AfterClass Phase 2 — Redesign & Refinement Progress

## Audit Summary (Phase 1)
From inspecting `docs/screenshots/`, `frontend/src/`, and `backend/app/`:
1. **Visual & Brand:** Current UI uses generic `#0b0d12` + `zinc-900` SaaS-style cards and a generic heart icon. Needs the `#100E17` midnight / `#201C2B` elevated / `#F45B87` rose / `#B5A0F5` lavender / `#FAF6F2` warm ivory palette, light+dark themes, custom SVG brand mark, and consumer-dating editorial polish.
2. **Mobile Discovery:** Profile card is tall, pushing Pass/Like/Note buttons below the initial mobile viewport (`360x800`, `390x844`). Needs compact photographic hero + persistent action bar above bottom nav + expandable profile sheet + swipe gestures & keyboard shortcuts.
3. **Navigation:** Currently 6+ items in sidebar and mobile bottom nav. Needs 5 primary mobile tabs (**Discover, Likes, Crush, Chats, Profile**) with Hangouts & Blind Match / Weekly Pick cleanly integrated into Discover modes / secondary routes, and Admin separated cleanly.
4. **Demo Profiles & Avatars:** Currently 8 profiles with plain initials circles. Needs 32+ diverse fictional SRM KTR adult profiles with rich illustrated SVG/PNG portraits, varied departments/years/intents/music/prompts.
5. **Features to Add/Refine:**
   - P0: Design tokens (dark & light themes), custom AfterClass SVG mark, 5-tab mobile-first shell, mobile Discovery redesign (photo carousel, persistent action bar above bottom nav, swipe/keyboard, filter sheet, profile-specific photo/prompt likes, Dating/Friendship/Activities modes), security & privacy regression tests.
   - P1: Consumer Landing Page ("Your next favourite person might already be on campus."), Multi-step Onboarding flow, Secret Crush 2.0 (5 visual slots, mutual reveal animation, deduplicated reveal notifications), Likes (Incoming + Outgoing + compliments), Chat redesign (match intro, contextual starters, 5 games), 32+ illustrated demo profiles.
   - P2: Blind Match (anonymous opt-in, alias chat, mutual reveal), Weekly Pick (curated card + accept/pass), Hangouts refinement (Indian date/time e.g. `Tomorrow · 6:30 PM`, organizer approval), Photo verification workflow, Privacy controls (pause discovery, hide year/dept, exclude own dept/year, data export, session revocation).
   - P3: Daily Question, Music Taste, Date Ideas (campus spots), Admin Audit Logs & Verification Queue.

## Phase Checklist
- [ ] Phase 1: Audit & `PHASE_2_PROGRESS.md` + Git checkpoint
- [x] Phase 2: Design System (`tokens.css`, Light/Dark theme, custom SVG logo)
- [x] Phase 3: Mobile-first 5-tab Shell (`AppLayout.tsx`)
- [x] Phase 4: Consumer Landing Page (`LandingAuthPage.tsx`)
- [x] Phase 5: Multi-step Onboarding (`OnboardingPage.tsx`)
- [x] Phase 6: Discovery Redesign (intent filters, persistent action bar, photo/prompt likes, filter sheet, swipe/keyboard)
- [x] Phase 7: 32+ Fictional Demo Profiles with Illustrated Portraits
- [x] Phase 8: Secret Crush 2.0 (5 visual slots, deduplicated notification, mutual reveal)
- [x] Phase 9: Likes Redesign (Incoming, Outgoing, compliments, sorting)
- [x] Phase 10: Blind Match (backend + frontend + tests)
- [x] Phase 11: Weekly Pick Redesign (server-stable campus week, compatibility reasons, like/pass)
- [x] Phase 12: Chat Redesign (5 conversation games, contextual starters, typing/read states)
- [x] Phase 13: Campus Hangouts Refinement (campus-local dates, categories, capacity, host controls)
- [x] Phase 14: Daily Question, Music Taste, Date Ideas
- [x] Phase 15-17: Privacy Controls, Photo Verification, Admin Audit Logs
- [x] Phase 18-20: Security Audit, Full Test Suite, Desktop+Mobile Screenshots (`docs/screenshots/phase-2/`)
- [x] Phase 21: Final Documentation & Delivery


## Phase 2B delivery and verification

- Discovery accepts a left swipe or Left Arrow to pass and a right swipe or Right Arrow to like. The photo surface allows vertical scrolling. Keyboard shortcuts are suspended while a dialog is open or an editing field has focus.
- The filter dialog opens as a bottom sheet on narrow layouts and centers on larger screens. Intent and department changes apply together. Escape discards drafts, and Clear filters resets both fields before applying.
- Photo and prompt likes use the existing swipe API. The photo reference is the selected photo ID. The prompt reference is its question text, which follows the existing seed convention. Both references persisted through FastAPI and were returned by the outgoing likes endpoint. Incoming Likes displays the item context.
- Chromium Playwright checks passed at **360?800, 390?844, 430?932, and 1440?900** in light and dark themes. Pass, Send Note, and Like were fully in view and clickable at scroll position zero. The suite also covered active tab highlighting, the Hangouts route, filter sizing and application, touch swipes, keyboard shortcuts, and the existing campus journey.
- The production build passed with Vite's large-chunk warning. Vitest passed **2/2**, Playwright passed **8/8**, and the backend API suite passed **9/9**. Alembic upgraded a separate temporary SQLite database to head. Browser and backend verification used isolated seeded data.
- [Updated screenshots](screenshots/phase-2/) cover all four viewports in both themes, plus the 390?844 filter sheet. The captures use fictional demo profiles.


## Phase 2C delivery and verification

- Shipped the mobile-first AfterClass landing page with the existing BrandMark, a persisted light/dark theme, and a product preview featuring the original fictional Ananya and Aarav illustrations. The page explains campus discovery, Secret Crush, mutual matches, Hangouts, Incognito, blocking, reporting, and the 18+ requirement.
- Sign-in, registration, verification, and password recovery share a keyboard-accessible account dialog. Registration requires explicit age and student confirmation. The simulated outbox is scoped to the address entered in the form. New demo accounts seed only in development, and the two demo choices use a development-only endpoint instead of bundling the seeded password in the frontend.
- The Privacy, Safety, and Community guidelines links lead to the available controls and current expectations. Formal guidelines remain in development. Email delivery still uses the simulated local outbox and requires no SMTP or external credentials.
- Modified files include `LandingAuthPage.tsx`, `LandingAuthDialog.tsx`, `landing.css`, the static portraits, HTML metadata and web manifest, Playwright configuration and tests, and the backend authentication and seed paths with a demo-access regression test.
- Verified the live local registration, age confirmation, verification, sign-in, password reset, and demo login flows using isolated SQLite data. Chromium checked both themes at **360?800, 390?844, 430?932, and 1440?900**, keyboard entry and focus return, reduced motion, and console errors. A production Chromium smoke check confirmed that demo and outbox controls are absent and sampled foreground/background pairs meet 4.5:1 contrast in both themes.
- Production build passed with the existing Vite large-chunk warning. Vitest passed **2/2**, the full Playwright suite passed **13/13**, and the final focused landing and campus journey rerun passed **7/7**. Backend tests passed **10/10**. The existing local database was preserved.
- [Mobile landing](screenshots/phase-2/landing-390x844-dark.png), [desktop landing](screenshots/phase-2/landing-desktop-full-dark.png), and [mobile registration](screenshots/phase-2/landing-390x844-registration-light.png). The screenshot folder includes both themes at all four viewport sizes.

**Next task for Phase 2D** is to implement the multi-step onboarding flow for newly verified students, save progress through the existing profile API, and check that returning users with completed profiles go directly to Discovery.


## Phase 2D delivery and verification

- Implemented seven mobile-first steps for welcome, basics, discovery preferences, photos, personality, privacy, and profile preview. The preview reflects the saved department and graduation-year visibility settings, shows profile completeness, and links back to edit earlier steps.
- Continue saves each step and advances the resume point. Save and sign out persists the current valid draft without advancing. On a refresh or subsequent sign-in, the app resumes at the server?s saved step. Finished profiles and existing completed accounts go directly to Discovery.
- Basic details use the verified account?s campus and registration date of birth. These two values are read-only during onboarding. Pronouns, photos, bio, prompts, interests, hobbies, and music can be skipped. Discovery uses the saved age range; interests and hobbies share the existing interests field.
- Photos reuse the secure upload and delete endpoints, with an ownership-checked reorder endpoint. Onboarding supports six images at up to 8 MB each. Profile visibility choices can be changed later on the Profile page.
- The backend gates Discovery access and visibility on completed onboarding, including feed, swipe targeting, and profile lookup. Secret Crush and Blind Match also exclude unfinished profiles. Browser sessions survive refresh through an HttpOnly, SameSite=Strict cookie; only the theme persists to local storage. Existing browser sessions based on the old storage format require a one-time sign-in. Verification remains local through the simulated outbox.
- Modified files include `OnboardingPage.tsx`, `onboarding.css`, routing, profile settings, the API client and auth store, plus backend profile/authentication/Discovery endpoints, schemas, JWT and profile helpers, and onboarding regression tests. Step and age preferences use existing profile JSON, so this phase requires no schema migration.
- Production build passed with Vite?s existing bundle-size warning. Vitest passed **2/2**, Playwright passed **15/15**, and backend tests passed **11/11**. The tests covered signup and age-gate rejection, save and resume across refresh and sign-in, photo upload/reorder/removal and invalid upload, optional fields, returning login, and visibility before and after completion. Tests used isolated SQLite data. The existing local database was preserved.
- Chromium verified both themes at **360?800, 390?844, 430?932, and 1440?900** and checked reduced motion. Eleven screenshots use fictional data, including the [mobile welcome](screenshots/phase-2/onboarding-390x844-dark.png), [photo step](screenshots/phase-2/onboarding-390x844-photos-dark.png), and [desktop preview](screenshots/phase-2/onboarding-1440x900-preview-light.png).

**Next task for Phase 2E** is to verify the existing 34 fictional demo profiles and original portraits against a fresh isolated seed, confirm that the fixture set represents the intended Discovery modes and campus diversity, and close the demo-profile checklist item.


## Phase 2E delivery and verification

- A fresh isolated development seed produced **34 fictional profiles and 34 unique illustrated PNGs**. All 34 portraits loaded over the local HTTP media endpoint and decoded successfully. The fixture covers 14 departments, four graduation years, four relationship intentions, 45 unique interests, and variation on every personality axis. The fresh seed adds a 2029 graduation year to the five-year law and architecture examples. Demo accounts and the quick sign-ins remain development-only.
- Added a five-slot Secret Crush layout with a private handle form, available and occupied states, clear input feedback, keyboard focus management, both themes, and a reduced-motion-aware reveal. The first mutual reveal opens on the submitting student?s Crush page. The other student receives one generic inbox notification and can open the reveal from their list. Reveal actions link to the exact match conversation.
- The API checks the owner, age, campus, verification, onboarding, activity, suspension, blocks, opt-in, Incognito, and paused Discovery when resolving mutual interest. Hidden exact-handle lookups now return the same 404 as unknown handles. Pending saves return the same status and fields across valid-looking handles and store no new target account ID. Removed unrestricted Crush suggestions. New mutual match and notification writes share a transaction, with local SQLite serializing slot changes.
- Verified permissions, confidentiality, duplicate and self prevention, all five slots, rate limiting, cross-campus and opt-out behavior, block and deletion handling, and one notification per matching pair. Browser checks covered refresh, removal and re-add, direct chat navigation, reduced motion, and both themes at **360?800, 390?844, 430?932, and 1440?900**.
- Production build passed with the existing Vite bundle-size warning. Vitest passed **2/2**, Playwright passed **17/17**, and backend tests passed **14/14**. The tests used isolated SQLite data. The existing local database was preserved, and this phase requires no schema migration.
- Modified `SecretCrushPage.tsx`, `secret-crush.css`, the WebSocket refresh hook, API types, backend Secret Crush and exact-handle lookup routes, schemas and demo seed, plus regression tests. Captures include the [mobile list](screenshots/phase-2/crush-390x844-dark.png), [mobile reveal](screenshots/phase-2/crush-390x844-reveal-dark.png), and [desktop reveal](screenshots/phase-2/crush-1440x900-reveal-light.png).

### Privacy limitations

- The server stores the submitter?s outgoing handle text in the local database. The pending-save contract avoids deliberate membership signals; it does not guarantee constant-time database execution. Eligible public profiles remain intentionally visible to same-campus students through Discovery and the existing exact-handle profile endpoint.
- Mutual eligibility is checked on submission. If an attempted pair was ineligible, a fresh submission after removing a slot is needed once both students are eligible. Previously delivered mutual reveals and independently opened chats are historical. Blocking closes chat access, and ineligible or deleted accounts stop appearing as current Crush reveals.
- **Phase 2E security finding.** The WebSocket handshake carried a bearer token in its URL, which could expose the token in access logs. Phase 2G replaced that mechanism and verified the local handshake logs. See [known limitations](KNOWN_LIMITATIONS.md).

**Next task for Phase 2F** is to redesign Likes into Incoming and Outgoing views using the existing endpoints, preserve notes and photo or prompt context, and verify the block and incognito behavior in both themes.



## Phase 2F delivery and verification

- The mobile-first Likes page offers free access to eligible incoming profiles, with Incoming, Outgoing and Matches views ordered by their latest swipe or match event. Unread incoming likes are marked as seen when opened. Each view handles loading, errors with retry, and empty results.
- The profile sheet includes photographs, biography, dating intentions, prompts, interests, shared interests and compatibility explanations. Likes show the targeted photograph or prompt when it still exists. Incoming likes and mutual matches retain received compliments and Super Notes. Students can pass, like back or withdraw a pending outgoing like.
- Discovery and Likes share a keyboard-accessible, reduced-motion-aware reveal with both portraits. The first successful reciprocal swipe opens it. Start Conversation links to the exact match, and Continue Discovering goes to Discovery. The receiving student gets one generic notification. Secret Crush retains its own reveal and notification flow.
- The API checks campus, account status, age, onboarding, blocks, paused Discovery, Incognito and department or year exclusions. Swipe writes validate item references against the recipient's current profile. A SQLite transaction writes the swipe, match and notification together. Exact-handle lookup now returns public profile fields, and match chat access checks participant eligibility.
- Modified frontend files include `LikesPage.tsx`, `likes.css`, `InteractionDialog.tsx`, `MatchReveal.tsx`, `DiscoverPage.tsx`, the WebSocket hook and API types. Backend changes span Discovery, profile and match routes, swipe storage, schemas, notifications and profile helpers. The additive Alembic revision `a2f0e016ac42` stores when an incoming swipe was seen. Applied it to the local database and verified that existing account, profile, interaction, match, message, notification and Secret Crush records were identical before and after.
- Backend passed **17/17**, Vitest **2/2** and Chromium Playwright **20/20**. The production build passed with Vite's existing bundle-size warning. Tests used isolated SQLite databases and covered concurrent acceptance, notification deduplication, item references, compliments, blocks, deletion, campus boundaries, Incognito, unavailable profiles, exact conversation navigation, and loading, empty and retry states.
- Chromium verified light and dark themes without horizontal overflow at **360×800, 390×844, 430×932 and 1440×900**. Mobile and desktop captures of the Likes list, profile sheet and match reveal are in [the local Playwright screenshot folder](../frontend/test-results/phase-2f/). Running the Likes Playwright tests against a fresh isolated seed regenerates the captures.

### Limitations

- Existing incoming likes start unread because earlier versions did not record when they were opened. If a targeted photo or prompt is removed, the interaction keeps its type and the profile sheet shows that the item is unavailable.
- Earlier generic chat and upload infrastructure still applies. Existing conversations can remain accessible when someone pauses Discovery. A previously shared raw upload URL can still resolve through the legacy static-media handler. Phase 2G resolves the WebSocket credential exposure documented in Phase 2E.

**Next task for Phase 2G** is to replace URL-based WebSocket authentication and redesign chat.



## Phase 2G delivery and verification

- Chats now offer searchable, activity-sorted conversations with portraits, previews, timestamps, unread counts and new-match indicators. Phones open a full-screen conversation, and desktop keeps the list beside the thread. The header and composer stay in place while history scrolls. New messages follow the latest position when appropriate, with a Latest control and 40-message history pages.
- The composer supports multiline drafts, keyboard sending and retry after an interruption. A client's retry ID keeps message and notification writes idempotent. Sent means saved by the server. Read appears only for a read shared while both students allowed receipts, and Profile includes a read-receipt toggle. Typing indicators expire and are scoped to active matches.
- Locally generated campus prompts, shared-interest starters and five games fill the draft for review. Discovery and Likes continue to use the same exact conversation links and Secret Crush keeps its origin and notification behavior. Block and unmatch require confirmation, and reports use the existing moderation endpoint.
- The WebSocket now upgrades at `/api/v1/auth/ws` with the existing scoped HttpOnly cookie. It requires a configured browser Origin and an active verified session. Its account-scoped hints contain no message bodies. Typing authority is checked against the match, and chat history and sends require membership over bearer-authenticated HTTP. Logout revokes that login session and closes its socket. Password reset invalidates prior tokens and sockets for the account.
- Modified files include the chat page, reusable chat components, styles, safety dialog, layout, profile settings, real-time hook and Vite proxy. Backend changes span auth, matches, blocking, the WebSocket registry, tokens, models, schemas and message rate limiting. Alembic revision `d7e3c6fb20a1` adds session versions, send IDs, consented receipt tracking and a unique send index. The migration preserved existing local records, verified by comparing their data before and after.
- Backend passed **20/20**, Vitest **2/2**, and Chromium Playwright **23/23**. The production build passed with Vite's existing bundle-size warning. Tests used isolated SQLite databases, independent browser sessions and actual loopback WebSocket connections. Tests covered lost responses, retry deduplication, persistence, unread counts, reconnect, authorization, blocking, origins, expired and revoked tokens, and reset invalidation. Captured Uvicorn handshake logs contained the new path with no query parameters, JWTs or cookie values.
- Both themes were verified at **360×800, 390×844, 430×932 and 1440×900**. The focused mobile composer remained visible during a simulated viewport resize. [Local mobile and desktop captures](../frontend/playwright-report/phase-2g/).

### Limitations

- Mobile keyboard behavior was checked with Chromium viewport simulation. Physical iOS and Android keyboards were outside this verification. Drafts and failed messages live in the open thread until sent. Older stored read flags retain their unread-count meaning, while the migration starts public receipt history with newly shared reads.
- The real-time registry remains single-process. Before public hosting, verify TLS, exact production origins and the reverse proxy's request-header and cookie logging configuration. Raw upload URLs may still resolve after the viewer loses profile access. [Known limitations](KNOWN_LIMITATIONS.md).

**Next task for Phase 2H** is to refine Blind Match for anonymous opt-in, alias chat and mutual identity reveal, reusing the conversation components where they preserve the anonymity boundary. Verify each state with two independent campus sessions.



## Phase 2H delivery and verification

- Discovery links to a mobile-first Blind Match page with explicit opt-in and opt-out, a real 15-minute waiting queue, cancellation, anonymous compatibility cards, and shared topics. Matching requires both eligible students to join independently and excludes previous Blind Match pairs. Pausing Discovery or enabling Incognito ends active anonymous participation.
- Anonymous chat reuses the regular composer and bubbles, with paginated history, local starters, generic live updates, reconnect polling and idempotent send retries. Messages and safety actions use only the authorized conversation reference. Block and report resolve the partner on the server.
- Either partner can withdraw pending reveal consent. Mutual consent atomically reveals identities, reuses or creates one normal conversation, transfers the transcript, and writes one notification. The anonymous screen links to that exact conversation. The reveal respects reduced motion.
- Modified the Blind Match API and models, profile and safety routes, chat composer, WebSocket invalidation hook, Discovery entry, and the new Blind Match page and styles. Alembic revision `cb34a0972f18` adds queue storage, anonymous block metadata, compatibility snapshots and retry IDs. Existing records were preserved.
- Backend passed **23/23**, Vitest **2/2** and Chromium Playwright **24/24**. The production build passed with Vite's existing bundle-size warning. Verification used isolated SQLite data and independent browser sessions. It covered opt-in, cancellation, opt-out, campus and account eligibility, anonymous retries and live updates, one-sided consent and withdrawal, mutual reveal, exact chat navigation, reporting, blocking and notification deduplication.
- Both themes passed without horizontal overflow at **360×800, 390×844, 430×932 and 1440×900**. [Local mobile and desktop captures](../frontend/playwright-report/phase-2h/).

### Limitations

- Students can voluntarily share identifying details in messages. Shared topics, campus context, timing, and changes in public profile visibility after a block can support inference. Blind Match does not issue profile or media links before consent. Existing raw upload URLs remain a separate access limitation.
- Legacy anonymous chats created without the new mutual queue remain stored and are excluded from active participation. Legacy preference values are preserved. Every new pairing still requires each participant to choose Find a Blind Match. Anonymous blocks are hidden from the identifying block list and have no self-service unblock action.

**Next task for Phase 2I** is to refine Hangouts and Weekly Pick, including their mobile flows, campus-specific presentation, and regression verification.


## Phase 2I delivery and verification

- Reworked Campus Hangouts into mobile-first activity browsing with 11 categories, upcoming/hosting/joined views, category filters, IST date and time, public campus meeting spots, availability, and eligible group details. Students can create, edit, cancel, report, join and leave. Hosted records retain completed and cancelled state. New or edited activities accept only campus-listed public locations; event text is checked for contact details and residential addresses.
- Hangout API authorization verifies an active, verified, onboarded adult from the same campus. Host-only edits and cancellation, blocked-account checks, idempotent joins, moderator reports and privacy-filtered participant rosters are enforced server-side. SQLite write serialization keeps concurrent joins within capacity; existing reservations remain counted if a participant becomes hidden or blocked.
- Added Weekly Pick using the existing compatibility feed. Picks are stable within a Monday-to-Monday Asia/Kolkata week, with a server-provided refresh time. A candidate is rechecked for visibility and eligibility before use; the service replaces newly ineligible candidates and avoids prior passes, matches and prior picks when choosing the next available candidate. Like and pass use the existing swipe flow, retaining mutual-match, conversation and notification deduplication behavior.
- Added the `weekly_picks` table in additive Alembic revision `e8cc2a81be92`. Application startup can create model tables before Alembic runs, so this migration validates and adopts a matching pre-created table rather than failing or changing it. A consistent local backup was made at `storage/backups/afterclass-pre-phase-2i-2026-11-29.db` before migration. The revision was tested against an isolated copy of the existing records with the new table removed, and against the existing database. All 20 pre-existing table datasets remained unchanged; the migrated table is empty.
- Modified backend activity and discovery APIs, schemas, models, migration and API tests. Frontend changes cover Activities, Weekly Pick, Discovery and Likes navigation, shared profile details, API types, campus time formatting and responsive feature styles. Added Playwright coverage for hangout lifecycle/loading states and Weekly Pick persistence/empty/error states.
- Backend passed **26/26**, Vitest **2/2**, Chromium Playwright **28/28** with one worker, and the production build passed with the existing Vite bundle-size warning. The Playwright run used a fresh isolated SQLite database. Hangout creation tests now use the category combobox's accessible role; a prior long numeric test-title suffix was correctly rejected by the backend's private-phone-number guard and has been removed. The separate fresh-database run also avoided cross-test interference observed when the suite used parallel workers.
- Both themes passed without horizontal overflow at **360x800, 390x844, 430x932 and 1440x900**. Captures for Hangouts and Weekly Pick are saved locally in [the Phase 2I Playwright screenshot folder](../frontend/playwright-report/phase-2i/). Representative captures: [mobile Hangouts](../frontend/playwright-report/phase-2i/hangouts-390x844-dark.png), [desktop Weekly Pick](../frontend/playwright-report/phase-2i/weekly-pick-1440x900-light.png).

### Limitations

- Hangouts use one scheduled start time and have no duration, waitlist or host-approval flow. Completion is derived from that start time. Activity text checks catch common contact and residential-address patterns; they cannot classify every possible way of sharing private information. Participant names are visible only to hosts and joined participants.
- Weekly Pick can show an empty state when no eligible compatible profile exists. A pass is excluded from later Weekly Picks. The campus week boundary is Monday 00:00 IST. The existing raw-media URL access limitation remains documented under [known limitations](KNOWN_LIMITATIONS.md).

**Next task for Phase 2J** is to complete Profile, Privacy Settings and Protected Media Access. Phase 2J has not started.


## Phase 2J delivery and verification

- Redesigned Profile with a photo carousel, completeness indicator, public preview, editing for academic details, bio, interests, prompts and music, and photo upload, replacement, ordering and removal. Privacy & safety groups the current visibility, Incognito, participation, academic visibility, Discovery preferences, read receipts, blocked accounts and account actions, including sign-out on mobile. Changes persist server-side. Hidden department and graduation year also stop qualifying a profile for those Discovery filters.
- Replaced the public static upload mount with a read-only, authorized FastAPI route at the existing paths. It checks a revocable session and exact current photo ownership before reading the file. Owners and eligible same-campus students can view standard profile photos under current visibility, blocking, age and onboarding rules. Incognito requires a positive like from the photo owner. Blind Match continues to omit media references before mutual reveal. When an old photo becomes unavailable, chat and Hangouts avatars can fall back to initials.
- Browsers receive a host-only HttpOnly, SameSite=Strict credential scoped to `/uploads`, using the same revocable login as the existing auth cookie. Protected responses disallow shared caching and cross-origin embedding. URLs carry no credentials. Login and restore provision the cookie, and logout clears it. Session tokens bind to the account creation record so a deleted account's token stays invalid if SQLite reuses its numeric ID.
- Student photo uploads accept still JPEG, PNG and WebP up to 8 MB, 6,000 pixels per side and 22 megapixels. The server checks actual image content, rejects malformed and disguised uploads, decodes and re-encodes images without EXIF or GPS, assigns opaque filenames, and rate limits uploads. It checks ownership on replace, reorder and removal. Decoder logs avoid printing source metadata.
- Manual verification uses a private pose photo and current cover photo. Evidence is accessible only to its owner and authorized moderators at the same campus during review. The admin queue compares the photographs, records an audited decision, and requires a reason for rejection. Students see pending, approved and rejected states and can resubmit after rejection. Changing the cover invalidates a pending or approved check.
- Backend changes span media delivery and image storage, auth and session validation, profile and Discovery settings, safety and admin routes, schemas and API tests. Frontend changes include Profile, its styles and shared preview, avatar fallback, the admin review queue, API types, Vite's filesystem scope and Playwright coverage for profile, privacy and the updated upload validation message.
- The existing database and photo storage were reused in place. Phase 2J requires no schema migration. The normal app restarted locally at `http://127.0.0.1:5173` with the API on port `8000`. A SQLite comparison confirmed that the schema and existing records matched before and after startup.
- Backend passed **29/29**, Vitest passed **2/2**, serial Chromium Playwright passed **29/29**, and the production build passed with the existing Vite bundle size warning. The regression tests used isolated SQLite and upload directories. They covered authenticated, anonymous and stale media requests, filter and privacy changes, format and size validation, EXIF and GPS removal, upload rate limiting, verification moderation and account deletion. The normal app smoke check returned 200 for an existing photo under its owner's session and 401 before authentication and after mobile sign-out.
- Profile and Privacy & safety were captured in both themes at **360x800, 390x844, 430x932 and 1440x900**, with no horizontal overflow. See [mobile Profile](../frontend/playwright-report/phase-2j/profile-390x844-dark.png) and [desktop Privacy & safety](../frontend/playwright-report/phase-2j/privacy-1440x900-light.png) in the local screenshot set.

### Limitations and follow-up

- Notification delivery preferences have no existing backend control. Account export covers profile and account data. Backup, outbox, cached and independently saved copies have separate retention. See [known limitations](KNOWN_LIMITATIONS.md).
- The Playwright baseline uses one worker against isolated data. Phase 2L should investigate the previous parallel Blind Match timing failure near queue cancellation and the opt-out dialog.

**Next task is Phase 2K** for Daily Question, Music Taste and Date Ideas.

## Phase 2K delivery and verification

- Added Daily Question with an offline question bank, midnight IST rollover, private drafts, optional sharing, answer edits and removal, moderation and report/block actions. The server checks campus, age, onboarding, visibility, Incognito and two-way blocking before showing or liking an answer. The existing swipe flow handles answer likes and matched students can use the question as a chat starter.
- Expanded compatibility explanations to cover shared favourite artists, genres and a track, as well as shared interests, personality preferences and relationship intentions. Discovery supports a music filter and replaces the displayed percentage with concrete reasons. Academic fields no longer contribute to the ranking. Eligible chats suggest starters based on shared music.
- Added a configurable SRM KTR Date Ideas catalogue with public meeting spots, category and free idea filters, private bookmarks, and draft handoffs to authorized chats and Hangouts. Project timestamps and budget categories are local; the catalogue carries no live venue prices or availability.
- Added an inbox with read and unread filters, individual and bulk marking, contextual links and server-enforced in-app preferences. Match and note, Secret Crush, message, and Hangout notifications use the preference gate inside their existing event transactions. WebSocket notifications invalidate the inbox without sending content. Legacy message previews are presented as generic chat notices.
- Double Dates are deferred because Hangout participation is separate from consent to reveal either pair’s identities or relationship. See [known limitations](KNOWN_LIMITATIONS.md).
- Backend changes include Discovery, matching, messages, Hangouts, Crush and notification routes, the campus engagement catalogue, schemas, notification service, demo notice and API regressions. Frontend changes include the engagement and notification pages, secondary navigation, Discovery filters, Likes and profile details, Chat and Hangout draft integration, shared styling and the engagement Playwright flow.
- Answers, bookmarks and preferences reuse existing profile storage. No migration was required. A SQLite comparison confirmed that the normal app restart kept the schema and existing records intact.
- Backend passed **32/32**, Vitest **2/2**, serial Chromium Playwright **30/30**, and the production build passed with its existing bundle size warning. Verification used isolated SQLite data and included sending a date idea in an authorized chat. Chromium checked both themes at **360x800, 390x844, 430x932 and 1440x900**. Representative captures include [mobile Daily Question](../frontend/playwright-report/phase-2k/daily-390x844-dark.png), [desktop Date Ideas](../frontend/playwright-report/phase-2k/ideas-1440x900-light.png) and [mobile Notifications](../frontend/playwright-report/phase-2k/notifications-390x844-light.png). The normal local app opened all three pages after restart.

**Next task is Phase 2L**, including investigation of the recorded parallel Blind Match timing issue.

## Phase 2L local release candidate

- Audited signup through the local outbox, recovery, onboarding, signed-in product screens and account closure. Browser verification includes exporting and deleting a newly registered fictional account. Profile privacy tabs now keep their state in the URL, and back navigation restored the same scroll position in the mobile check. Notification preview closes with Escape and returns focus. Header controls and toast dismissal use 44 px targets. The Daily Question checkbox keeps its own width after route styles load.
- Reproduced the Phase 2K Blind Match race using one browser and isolated data. Completion of the queue cancellation dismissed the newer opt-out dialog. The handler now dismisses only its initiating dialog. A controlled Playwright response proves the opt-out remains open. Browser workers use separate loopback servers, databases, media, outboxes and signing keys. The dedicated PWA spec enables its service worker while network-mocked tests run without one.
- Split frontend routes and loaded signed-in Discovery modules in parallel with the profile check. Replaced the global toast animation dependency with CSS that respects reduced motion. The landing’s JavaScript fell from **696.9 to 425.6 kB** and gzip from **211.3 to 131.9 kB**. The build passes Vite’s unchanged chunk limit. Local Chromium timings and major chunks are in the [release handover](LOCAL_RELEASE_CANDIDATE.md).
- Batched match list summaries and throttled repeated activity timestamp writes. Auth, chat history and protected media keep their existing access checks. No schema changes were required. The isolated database reached Alembic head and passed integrity and foreign key checks. The existing schema and records matched across the normal localhost restart.
- The service worker clears the previous shell cache. It precaches only the public offline page, manifest and icon. Chromium verified installability checks, offline feedback, reconnection and private media exclusion. Real devices and additional browser engines remain follow-ups.
- Final checks passed on isolated data. Backend **33/33**, Vitest **2/2**, serial Chromium **32/32**, four-worker Chromium **32/32**, TypeScript and production build. Both themes passed the five viewport sizes. [Mobile QA captures](../frontend/playwright-report/phase-2l/qa-mobile.png) · [Desktop QA captures](../frontend/playwright-report/phase-2l/qa-desktop.png).
- Relevant files include the app route shell, Blind Match, Profile and notification controls, shared form and toast styles, PWA files, match and auth backend paths, Playwright fixtures and release specs, the test runner and documentation.

**Next task is Phase 3**, starting with the production security and readiness review described in the [local release candidate handover](LOCAL_RELEASE_CANDIDATE.md).

## Phase 3 production security and operational readiness

- Enforced strict production startup validation (`APP_ENV=production`), disabled API docs and dev-only endpoints/seeding, added `TrustedHostMiddleware`, security headers, HTTPS proxy redirect, and generic 500 error handling.
- Added `SMTPEmailService` (STARTTLS/SSL, mocked in automated tests, no fallback to local outbox in production), anti-enumeration responses and rate limits on `/verify`, `/resend`, and `/reset-password`, single-use link verification, and CSRF `Sec-Fetch-Site`/`Origin` checks on cookie-authenticated auth endpoints.
- Added closed-beta controls (`REGISTRATION_ENABLED`, `MAINTENANCE_MODE`, `BETA_INVITE_ONLY`, `BETA_MAX_USERS`, `ALLOWED_CAMPUS_DOMAINS`), campus-isolated moderator actions, expanded report categories, SQLite `PRAGMA busy_timeout=5000`, single-worker beta enforcement (`WEB_CONCURRENCY=1`), and configurable retention cleanup (`POST /api/v1/admin/retention/cleanup`).
- Prepared `.env.production.example`, `backend/Dockerfile`, `frontend/Dockerfile`, `deploy/nginx.conf`, `deploy/docker-compose.prod.yml`, draft policy documents, and Phase 3 operational/security runbooks.
- Verified with **41/41** backend pytest tests (including 8 new Phase 3 security tests), **2/2** Vitest tests, **32/32** parallel Playwright tests, TypeScript/production build, fresh Alembic upgrade (`e8cc2a81be92`), and an 8-thread isolated beta load benchmark (0 errors).

## Phase 4A security closure and zero-cost deployment preparation

- Upgraded `zod` to `4.x` (`npm audit --omit=dev`: **0 vulnerabilities**) and updated `LandingAuthDialog.tsx` form resolver types (`z.input` / `z.output`).
- Added `BetaInvite` table (`f1b2c3d4e5f6`) with SQLite `BEGIN IMMEDIATE` serialization for atomic single/multi-use invite redemption and concurrent `BETA_MAX_USERS` enforcement, plus admin invite endpoints (`GET/POST /api/v1/admin/beta-invites`).
- Added clean production initialization (`backend/app/scripts/init_prod.py`), consistent backup/restore scripts (`scripts/backup.ps1`, `scripts/restore.ps1`, `deploy/backup.sh`, `deploy/deploy.sh`), and `docs/ZERO_COST_HOSTING.md` (OCI Always Free + Brevo SMTP + Let's Encrypt).
- Verified cross-origin CSRF/proxy spoofing protections, atomic concurrent invite redemption, clean production staging flow with mocked SMTP, backup/restore into isolated storage, and full backend/frontend/Playwright test suites.
- Completed local Docker Desktop (`29.5.3`) production container & security verification: `pip-audit` (**0 vulnerabilities**), `bandit -ll` (**0 medium/high issues**), `afterclass-backend:staging` and `afterclass-frontend:staging` builds, `docker compose config`, isolated HTTPS Nginx + mocked SMTP + `alembic upgrade head` + `init_prod` + non-root `afterclass` + protected media + TLS WebSocket (`wss://`) + container restart persistence + container backup/restore, and `linux/arm64` QEMU `buildx` build steps for both Dockerfiles. Also fixed `/ready` `HTTPS_ONLY` redirect exemption in `main.py`, `proxy_hide_header` security header deduplication and `/docs|redoc|openapi.json` `404` rules in `deploy/nginx.conf`, and `create_all` production guard in `main.py`/`init_prod.py`.
