# AfterClass

**Something more than attendance.**

AfterClass is a campus-exclusive dating, discovery and social connection platform, initially designed for **SRM Institute of Science and Technology, Kattankulathur**. It is under active development and has not been publicly deployed. The local app uses fictional demo accounts and campus events for development and testing.

## Features
- **Campus accounts for adults** with campus email verification and a local development outbox for signup and recovery codes.
- **Rich profiles** with curated prompts, photo captions, private poll responses and protected 30-second voice prompts.
- **Discovery and Likes** with seven collections, a campus-local daily recommendation, permission-aware explanations, Weekly Pick, Daily Question, contextual likes and Super Notes.
- **Matching preferences** with independent disclosure controls, optional preferences and server-enforced dealbreakers.
- **Secret Crush and Blind Match** with private participation and mutual reveal.
- **Campus Hub** with Free After Class availability, moderated events, opt-in event partners, Study Buddy, Hangouts and Campus Date Ideas. Students accept invitations explicitly before opening a separate activity conversation.
- **Chat and safety** with WebSocket updates, in-app notifications, protected student media, manual photo review, blocking, reports, data export and account deletion.

## Technology stack

React, TypeScript, Vite and Tailwind CSS on the frontend. FastAPI, SQLAlchemy, Alembic and SQLite on the backend. Testing uses pytest, Vitest and Playwright Chromium.

## Local setup on Windows

Install Git, Python 3.11 or newer, and Node.js 22 with npm. From the repository root, run these commands in PowerShell.

```powershell
.\scripts\setup.ps1
.\scripts\start.ps1
```

Open [the local app](http://localhost:5173) and choose a fictional demo account, or register a local test account and use **Open local outbox** for the confirmation code. The setup script creates `.env` from `.env.example` if it is absent, installs dependencies, applies migrations and seeds development data. The API runs on port 8000. Use `.\scripts\stop.ps1` to stop the app.

## Running tests

The test script runs the backend suite, Vitest, TypeScript and the production build. Install Playwright Chromium once from `frontend/` with `npx playwright install chromium` before running browser tests.

```powershell
.\scripts\test.ps1
.\scripts\test.ps1 -BrowserWorkers 1
.\scripts\test.ps1 -BrowserWorkers 2
```

Backend startup and browser workers use isolated SQLite databases, uploads and outboxes. Browser reports and screenshots are kept locally under `frontend/playwright-report/`.

## Project structure

| Path | Purpose |
| --- | --- |
| `frontend/src/` | Pages, components, styles and client state |
| `frontend/tests/` | Vitest and Playwright coverage |
| `backend/app/` | API, authorization, matching, moderation, notifications and data models |
| `backend/migrations/` | Additive Alembic migrations |
| `backend/tests/` | API, migration-adjacent and security regression coverage |
| `scripts/` | Local setup, startup, testing, backup and read-only media audit |
| `deploy/` | Container and reverse-proxy configuration for future staging |
| `docs/` | Product, architecture, security and phase handovers |

## Security and privacy

The API checks campus membership and account eligibility server-side. Media requests require authentication and enforce visibility, blocking and suspension rules. Event attendance interest stays private until students opt into partner discovery. Activity conversations require explicit acceptance and stay separate from romantic matching.

The built-in demo password and signing key are development fixtures. Production configuration rejects the default signing key, requires configured mail delivery and disables demo sign-in. Keep real environment settings, databases, media, outboxes and backups in local or separately managed private storage. See [Security and Privacy](docs/SECURITY.md) and [Data Retention](docs/DATA_RETENTION.md).

## Development status and roadmap

Phase 2M.1 delivered rich personality profiles. Phase 2M.2 delivered advanced discovery and matching. Phase 2M.3 delivered Campus Hub and a read-only storage audit. The next planned step is to review Campus Hub with fictional accounts and define the scope of Phase 2M.4. See the [Phase 2M handover](docs/PHASE_2M_PROGRESS.md) for current coverage and limitations.

## Documentation
- [Product Requirements](docs/PRODUCT_REQUIREMENTS.md)
- [Architecture](docs/ARCHITECTURE.md)
- [API Reference](docs/API.md)
- [Database Design](docs/DATABASE.md)
- [Security & Privacy](docs/SECURITY.md)
- [Deployment & Cross-Platform](docs/DEPLOYMENT.md)
- [Test Report](docs/TEST_REPORT.md)
- [Known Limitations](docs/KNOWN_LIMITATIONS.md)
- [Local Release Candidate](docs/LOCAL_RELEASE_CANDIDATE.md)
- [Phase 3 Production Readiness](docs/PRODUCTION_READINESS.md)
- [Phase 3 Security Review](docs/SECURITY_REVIEW.md)
- [Deployment Runbook](docs/DEPLOYMENT_RUNBOOK.md)
- [Moderation Runbook](docs/MODERATION_RUNBOOK.md)
- [Data Retention Policy](docs/DATA_RETENTION.md)
- [Beta Launch Checklist](docs/BETA_LAUNCH_CHECKLIST.md)
