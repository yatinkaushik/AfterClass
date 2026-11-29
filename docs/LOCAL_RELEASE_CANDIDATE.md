# AfterClass local release candidate

AfterClass runs locally for SRM Kattankulathur. Phase 2L hardens the existing application and keeps the production readiness review for Phase 3.

## Product coverage

- Landing, registration for adults, local outbox confirmation and password recovery, resumable onboarding, profile editing, account export, account deletion and sign-out.
- Discovery with visibility controls, search filters, photo and prompt likes, Super Notes, mutual matches, Weekly Pick, Daily Question and music compatibility.
- Secret Crush, anonymous Blind Match with mutual reveal, protected conversations, chat starters and in-app notifications.
- Campus Hangouts and Date Ideas with bookmarks and draft handoffs to eligible chats or Hangouts.
- Protected photos, manual pose review, reporting, blocking and local moderation.

Double Dates remain deferred. Existing pair matches and Hangouts cannot record four revocable consents and govern identity disclosure. Campus test accounts use the local outbox. Photo review is manual and notification delivery is in-app.

## Run locally

On Windows, run `.\scripts\setup.ps1` once, then `.\scripts\start.ps1` from the repo root. Open [AfterClass](http://localhost:5173). The API health endpoint is `http://127.0.0.1:8000/health`. Choose a fictional demo account or use **Open local outbox** during local registration or recovery.

Run `.\scripts\test.ps1` for backend, Vitest, TypeScript and the production build. Add `-BrowserWorkers 1` for serial Chromium or `-BrowserWorkers 4` for parallel Chromium. To run only the browser checks from `frontend`, use `npm run test:e2e -- --workers=4`. This builds a test UI with local demo buttons. Release builds use `npm run build`.

Browser test workers start their own loopback server and use fresh SQLite, media and outbox directories under the ignored `frontend/playwright-report/workers` folder. Installing the Playwright Chromium binary is a one-time prerequisite if it is missing. Worker shutdown closes the test server. Each worker executes its assigned tests sequentially. Tests with mocked network responses leave service workers blocked; the dedicated PWA test enables them.

## Verification

- Backend **33/33**, Vitest **2/2**, TypeScript and the production build passed.
- Chromium Playwright passed **32/32 serial** and **32/32 with four workers**. The final runs took about two minutes and one minute respectively. See the [phase handover](PHASE_2_PROGRESS.md).
- Fresh Alembic upgrade to `e8cc2a81be92` passed SQLite integrity and foreign key checks. This phase changed no schema. A read-only SQLite comparison confirmed that records matched across the normal app restart.
- Security regressions cover scoped HttpOnly sessions, WebSocket origin and revocation, protected and legacy media URLs, campus and block rules, Incognito, deletion, upload limits, private verification evidence, moderator authority, Secret Crush confidentiality and Blind Match anonymity. These are local regressions. Phase 3 is the production security review.
- Keyboard navigation, Escape and focus restoration, status announcements, reduced motion and mobile chat composer checks ran in Chromium. The responsive matrix uses **360x800, 390x844, 430x932, 768x1024 and 1440x900** in both themes. A long chat name and an unbroken 700-character message fit all widths. The mobile Privacy to Notifications round trip restored the original scroll position. Muted text and action accents on the two theme surfaces measured 5.59:1 or higher in spot checks. Firefox, WebKit, physical devices, wider accessibility testing and desktop OS installation UI were outside the available environment.
- Chromium reported no manifest installability errors. The PWA test verifies worker activation, deletion of the previous shell cache, offline feedback, reconnection, asset allowlisting and the absence of private API and media responses in Cache Storage. App HTML and versioned scripts use the network; only the offline page, manifest and icon are pre-cached.

[Mobile screenshot overview](../frontend/playwright-report/phase-2l/qa-mobile.png) · [Desktop screenshot overview](../frontend/playwright-report/phase-2l/qa-desktop.png). The captures show fictional fixture accounts and remain in the ignored local report directory.

## Performance

The five samples per route used fresh Chromium contexts on loopback. The benchmark blocks outside network traffic and service workers, then measures from navigation to the visible page heading. Timings are local medians. Gzip sizes are calculated from the build output and do not depend on HTTP compression.

| Measurement | Phase 2K | Phase 2L |
| --- | ---: | ---: |
| Landing JavaScript | 696.9 kB | 425.6 kB |
| Landing JavaScript, gzip | 211.3 kB | 131.9 kB |
| Landing heading, median | 175 ms | 146 ms |
| Signed-in Discovery JavaScript | 696.9 kB | 585.7 kB |
| Signed-in Discovery JavaScript, gzip | 211.3 kB | 186.8 kB |
| Discovery heading, median | 221 ms | 187 ms |
| Generated JavaScript chunks | 1 | 33 |

The landing loads one JavaScript chunk. The largest lazy chunk is Discovery at 140.9 kB. Profile and Onboarding are 18.9 and 17.1 kB. Hangouts and Chat are about 13.2 kB each. Signed-in Discovery requests 12 chunks; its layout, Discovery code and profile fetch can run in parallel. Vite’s default size check passes without changing its threshold. Reproduce with `node tests/fixtures/measure-release.mjs <baseline-dist> dist` from `frontend`.

The chat list now aggregates latest message and unread counts with one SQL query instead of two per conversation. The regression test verifies one summary query for three conversations. Activity timestamp updates are throttled to a five-minute interval. Discovery and chat history retain their limits, notifications return the latest 40, and protected media remains authorized per request. Additional indexing and list pagination should be based on larger workload measurements.

## Production readiness blockers and Phase 3 recommendations

1. Run the production security and abuse review, including deployment secrets, TLS, allowed origins, reverse proxy log redaction, protected media, upstream upload limits and the local-only demo and outbox paths.
2. Configure and verify institutional email delivery, recovery and campus eligibility in staging. Confirm age policy, consent, moderation operations, privacy notices and retention.
3. Verify database and media behavior on the intended production platform. Measure realistic loads, add justified indexes and pagination, test backups and recovery, and validate multi-worker WebSocket delivery.
4. Test real phone keyboards and safe areas, Firefox and Safari/WebKit, installation prompts, screen reader workflows and wider accessibility coverage.
5. Revisit Double Dates only with a design for four-person consent, eligibility, disclosure, revocation and reporting.

Further constraints are listed in [Known Limitations](KNOWN_LIMITATIONS.md).
