# AfterClass

**Something more than attendance.**

AfterClass is a campus-exclusive dating, discovery and social connection platform designed for verified adult university students. It gives students ways to meet around shared interests and everyday campus life, from comparing profile prompts to finding someone for coffee, a club event or exam revision. Romantic matches, social plans and academic invitations each have their own consent flow.

**Stack** · `React` `TypeScript` `Vite` `FastAPI` `SQLAlchemy` `SQLite`

## What’s implemented

AfterClass opens in Launch V1 with verified campus discovery, personality profiles, likes, matches and conversations. Administrators can release additional experiences by campus. The feature inventory below includes the retained optional experiences. [Launch strategy and presets](docs/PHASE_2N_LAUNCH_STRATEGY.md)

| Area | Features |
| --- | --- |
| Accounts | Institutional email verification, an 18+ gate, campus-scoped onboarding, and closed-beta registration and invitation controls |
| Personality profiles | Written prompts, photo captions, photo-specific likes and comments, protected voice prompts, and polls that can accompany a like or note |
| Discovery | Most Compatible, Standouts, Same Frequency, Common Ground, New Faces and Second Chance alongside For You. Matching preferences support disclosure controls and dealbreakers. Music compatibility uses shared preferences, and Weekly Pick offers a separate recommendation. |
| Matches and conversations | Incoming and outgoing likes, mutual matching, Secret Crush, Blind Match, private Opening Moves and Match Notes, voice messages, reactions, contextual replies, editing, withdrawal, message search, and opt-in reminders |
| Conversation games | Vibe Check, Two Truths and a Lie, Build a Date, Rapid Fire, Would You Rather, and Guess My Favourite, with private answers, mutual reveal and replay |
| Double Dates | Private friend codes, jointly approved pair profiles, pair discovery, four-person consent, protected group chat, Group Vibe Check, and jointly approved date plans |
| Campus Moments | Temporary text, protected photos, polls, music links and campus activity posts with audience controls, private saves, reactions and contextual replies |
| Music and dates | Optional music profiles and Same Frequency overlap, Pass the Aux, collaborative playlists, 60 date ideas, Date Roulette, a shared bucket list, revision-specific plan consent, and private reflections |
| Campus life | Hangouts, Free After Class, moderated Campus Events, opt-in event partner discovery, Study Buddy, Daily Question, and campus date ideas |
| Safety and access | Blocking, reporting, pause and incognito modes, data export and deletion, a campus moderation dashboard, and an installable PWA with an offline fallback |

## Product preview

All screenshots use isolated fictional demo profiles, illustrated avatars, and fictional campus activity.

![AfterClass landing page in the dark theme](docs/assets/screenshots/landing-dark.webp)

| Discovery | Campus Hub |
| --- | --- |
| [Mobile discovery](docs/assets/screenshots/discovery-mobile.webp) · [Rich personality profile](docs/assets/screenshots/rich-profile.webp) · [Most Compatible](docs/assets/screenshots/most-compatible.webp) | [Campus Hub](docs/assets/screenshots/campus-hub.webp) · [Free After Class](docs/assets/screenshots/free-after-class.webp) · [Study Buddy](docs/assets/screenshots/study-buddy.webp) · [Campus Events](docs/assets/screenshots/campus-events.webp) |
| [Messaging](docs/assets/screenshots/messaging.webp) · [Blind Match](docs/assets/screenshots/blind-match.webp) | [Light theme](docs/assets/screenshots/landing-light.webp) |

## Architecture and stack

- **Client** · React, TypeScript, Vite and Tailwind CSS, with a web app manifest and service worker.
- **Server** · Python, FastAPI, SQLAlchemy and Alembic. SQLite stores application data. WebSockets deliver chat and notification updates.
- **Operations** · Docker and Nginx provide production-style container and reverse-proxy templates. The supported local workflow runs directly on loopback.
- **Tests** · Pytest, Vitest and Playwright Chromium.

Launch V1 uses non-unique display names and five navigation tabs. Unread counts appear on Likes and Chats. Open the notification centre from Profile for account and safety notices. See the [mobile testing notes](docs/PHYSICAL_MOBILE_FOLLOWUP.md) for chat recovery, private identity and device verification limits.

The [architecture guide](docs/ARCHITECTURE.md) diagrams the system, authentication, messaging, matching and protected media.

## Local development

Install Git, Python 3.11 or newer, and Node.js 22.12 or newer on the 22 LTS line, or Node.js 24 LTS. In PowerShell, from a fresh clone:

```powershell
git clone https://github.com/yatinkaushik/AfterClass.git
Set-Location AfterClass
.\scripts\setup.ps1
.\scripts\start.ps1
```

Setup copies `.env.example` to a local `.env` when absent, creates the Python virtual environment, installs dependencies, applies Alembic migrations, and seeds a fresh SQLite database with fictional accounts, games, events, playlists and date plans. Start opens loopback listeners for the [web app](http://localhost:5173) and [development API](http://127.0.0.1:8000/docs). Open the app and select a demo account in the sign-in dialog. For registration testing, use a made-up address on the selected campus domain and read the verification code from the development outbox. The outbox writes to disk. No SMTP account is needed.

To run the migration and fictional seed commands separately, work from `backend/` after setup:

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.scripts.seed
Set-Location ..
```

Stop local servers with `.\scripts\stop.ps1`. Keep runtime configuration and data outside Git. The [development and container guide](docs/DEPLOYMENT.md) includes macOS and Linux commands and describes the closed-beta Docker templates.

## Verification

```powershell
.\scripts\test.ps1
Push-Location frontend
npx playwright install chromium
npm.cmd run test:e2e -- --workers=1
npm.cmd run test:e2e -- --workers=2
Pop-Location
```

The test script runs Pytest, Vitest, TypeScript checks and the Vite production build. Browser workers get separate SQLite databases, upload directories and local outboxes. [Test report](docs/TEST_REPORT.md)

Phase 2M.9 refines mobile Discovery, keyboard navigation, onboarding and shared experience layouts. The release checks cover seven Chromium viewport sizes in both themes. [Acceptance review](docs/PHASE_2M9_ACCEPTANCE.md) · [Phase verification and measurements](docs/PHASE_2M_PROGRESS.md#2m9-verification)

The Phase 2M.10 release candidate passed local production container checks over HTTPS with mocked SMTP. The report records the feature journeys, measured performance, data recovery and remaining beta launch requirements. [Release candidate report](docs/PHASE_2M10_RELEASE_CANDIDATE.md)

## Security and privacy

- Session restoration and protected media use scoped HttpOnly, SameSite cookies. Cookie endpoints check request origins, and WebSockets authenticate the session cookie and verify the origin.
- API authorization enforces campus membership, account state, privacy settings and blocking. Photos and voice recordings are served through authenticated routes.
- Reporting, manual moderation, account deletion and database-backed rate limits support campus safety.
- The service worker keeps a public offline fallback. Private routes and media require a connection, even when the browser still has a valid session.
- Production rejects the development signing key, requires SMTP configuration, and disables demo sign-in and the local outbox. Closed-beta controls support invitation-only registration, campus allowlists, registration limits and maintenance mode.

[Security and privacy architecture](docs/SECURITY.md) · [Data retention](docs/DATA_RETENTION.md) · [Report a vulnerability](SECURITY.md) · [Third-party notices and asset provenance](THIRD_PARTY_NOTICES.md)

## Status and roadmap

AfterClass is under active development. The application has never been publicly deployed. SRMIST is the initial campus context for the prototype. AfterClass is an independent project with no official university affiliation or endorsement. The project makes no claim of student adoption or production traffic. Physical-device testing and verification on the target staging infrastructure remain outstanding.

| Track | Planned work |
| --- | --- |
| Release | Cloud Staging and Invite-only Beta |

[Phase 2M handover](docs/PHASE_2M_PROGRESS.md) · [Known limitations](docs/KNOWN_LIMITATIONS.md)

AfterClass’s source has no open-source license. Third-party components retain their respective licenses. [Third-party notices](THIRD_PARTY_NOTICES.md)
