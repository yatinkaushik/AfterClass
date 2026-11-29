# AfterClass

**Something more than attendance.**

A local release candidate for campus dating and social discovery, initially built for **SRM Institute of Science and Technology, Kattankulathur**. See [the release candidate handover](docs/LOCAL_RELEASE_CANDIDATE.md) for coverage, performance and production blockers.

## Features
- **Campus accounts for adults** with a local email outbox for signup and recovery codes.
- **Discovery and Likes** with profile, photo and prompt likes, Super Notes, compatibility explanations, Weekly Pick, Daily Question and music filters.
- **Secret Crush and Blind Match** with private participation and mutual reveal.
- **Chat and campus activities** with real-time updates, in-app notifications, Hangouts and date ideas.
- **Profile and safety** with privacy settings, protected student photos, manual photo review, blocks, reports, export and deletion.

## Quick Start (Windows PowerShell)
```powershell
.\scripts\setup.ps1
.\scripts\start.ps1
```
Open **http://localhost:5173** and choose a fictional demo account, or register a local test account and retrieve the confirmation code with **Open local outbox**. The outbox writes to local storage. Actual institutional mail delivery requires production setup.

## Running Tests
```powershell
.\scripts\test.ps1
.\scripts\test.ps1 -BrowserWorkers 1
```
Use `-BrowserWorkers 4` for parallel Chromium tests. Each worker starts a loopback test server with a fresh SQLite database and separate upload and outbox directories. Browser tests require an installed Playwright Chromium binary.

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
