# AfterClass

**Something more than attendance.**

A privacy-first, college-exclusive dating and social discovery platform built for **SRM Institute of Science and Technology, Kattankulathur** (and architected for multi-campus expansion).

## Features
- **Verified Institutional Accounts (18+)**: Campus email domain verification (`@srmist.edu.in`) with a local dev email outbox viewer.
- **Campus Discovery**: Personality-based compatibility scoring, department/intent filters, free icebreaker notes, and free "Likes Received".
- **Secret Crush**: Add up to 5 campus `@handles` privately — revealed only on mutual interest.
- **Incognito Discovery**: Stay hidden from the main deck; only people you like can see you.
- **Campus Hangouts**: Friendship & activity discovery around campus spots like Java Green, Tech Park, UB, and Estancia.
- **Real-Time Chat & Notifications**: Native WebSockets for instant messaging, match alerts, and Secret Crush reveals.
- **Safety & Admin Dashboard**: EXIF-stripped Pillow photo uploads, Argon2id hashing, instant block/report, and a local moderation dashboard.

## Quick Start (Windows PowerShell)
```powershell
.\scripts\setup.ps1
.\scripts\start.ps1
```
Open **http://localhost:5173** and click a demo account (`aarav.cse@srmist.edu.in` or `ananya.ece@srmist.edu.in`) or register a new `@srmist.edu.in` account and grab the verification code from the **Local Email Outbox** button.

## Running Tests
```powershell
.\scripts\test.ps1
```

## Documentation
- [Product Requirements](docs/PRODUCT_REQUIREMENTS.md)
- [Architecture](docs/ARCHITECTURE.md)
- [API Reference](docs/API.md)
- [Database Design](docs/DATABASE.md)
- [Security & Privacy](docs/SECURITY.md)
- [Deployment & Cross-Platform](docs/DEPLOYMENT.md)
- [Test Report](docs/TEST_REPORT.md)
- [Known Limitations](docs/KNOWN_LIMITATIONS.md)
