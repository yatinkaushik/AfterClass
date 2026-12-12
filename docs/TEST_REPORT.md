# AfterClass Test Report

Release evidence and earlier milestones are listed in the [Phase 2M handover](PHASE_2M_PROGRESS.md).

## Mobile Round 2

See the [mobile verification report](PHYSICAL_MOBILE_FOLLOWUP.md#round-2--delivery-and-loading) for baseline measurements, proxy setup, identity changes, migration and remaining physical checks.

- Pytest passed 135 tests with one Starlette test-client deprecation warning. A unique temporary base directory avoided Windows fixture directory permissions. Vitest passed all four tests. TypeScript and production build passed.
- Serial Chromium passed 79 of 82 on the initial run. The three affected tests passed together in a one-worker rerun. The navigation assertion now checks labels and counts separately, the multi-session test owns its unread fixture, and the date test passed after an isolated server startup timeout.
- Parallel Chromium passed 81 of 82 initially. One discovery test hit the same 25-second isolated server startup deadline during overlapping workloads. It passed in a two-worker rerun with all five landing tests on the final copy. All 82 distinct cases passed in each mode including retries. No application assertion was removed to excuse a timeout.
- Launch V1 navigation was exercised at widths 320, 360, 390, 430, 768, 1024 and 1440 in light and dark themes. Coverage includes contextual comments, protected context withdrawal, session recovery, visible sign-out, duplicate display names, reveal privacy, unread counts and missed messages after foreground restoration.
- npm audit and pip-audit reported no known vulnerabilities in the checked dependencies. No dependency or bundled asset changes. Physical-device confirmation remains outstanding.

## Launch Simplification and Feature Flags

Phase 2N verifies Launch V1 and the full product using isolated fixtures. The final backend run passed 130 tests, including a regression confirming disabled music preferences do not influence enabled discovery collections. Vitest passed 2 tests, TypeScript and the production build passed, and all 78 Playwright tests passed serially and in parallel. `npm audit` and `pip-audit` reported no known vulnerabilities. The staged Gitleaks scan found no leaks. Isolated production Docker checks covered launch defaults, administrator scope, dependencies, HTTPS, authenticated feature changes, WebSocket invalidation and restart persistence. Fresh and upgrade migrations passed. The normal database retained all 196 pre-migration rows, with 16,526 upload hashes unchanged. [Phase 2N launch strategy](PHASE_2N_LAUNCH_STRATEGY.md)

## Final Verification and Release Candidate

The Phase 2M.10 backend suite passed 125 tests, including independent verification and recovery lifecycles and uniform recovery responses during provider failures. A targeted rerun confirmed that concurrent likes create one match. Both Vitest tests, TypeScript, the production Vite build, and all 77 Chromium cases in each of the serial and parallel runs passed. The release report includes the browser results, container checks, storage fingerprints and isolated recovery evidence. [Phase 2M.10 release candidate](PHASE_2M10_RELEASE_CANDIDATE.md)

## Product Polishing and Experience Refinement

Phase 2M.9 adds regressions for signed-in skip navigation, Campus extras, route focus, keyboard access to optional onboarding fields, and account-form loading over a delayed chunk request. The release matrix includes 320×568 and 1024×768 alongside the five original viewport sizes. A signed-in offline test covers the public fallback, absence of cached private photos, online recovery, and media revocation after sign-out. See the [Phase 2M.9 handover](PHASE_2M_PROGRESS.md#2m9-product-polishing-and-experience-refinement) and the [acceptance review](PHASE_2M9_ACCEPTANCE.md).

## Music and Date Experiences

The backend cases exercise normalized disclosed music, canonical outbound links without network calls, private Aux and Roulette submissions, optimistic playlist ordering, authorized chat references, date plan revisions, mutual approval and occurrence, and private reflections. Tests inspect authenticated WebSocket frames and API responses before and after reveal, membership or profile disclosure changes. They also cover notification settings, moderation evidence, account export and deletion, retention, and isolated file storage.

The browser cases use fictional accounts in separate cookie and WebSocket sessions. They cover keyboard focus, shared playlist updates, unavailable chat references, Aux reveal, date revision approval and mutually shared interest. The layout check covers 360×800, 390×844, 430×932, 768×1024 and 1440×900 in both themes. Captures are local in the ignored `frontend/playwright-report/phase-2m8/` directory.

## Campus Moments

The backend suite includes 19 new cases covering publication, quotas, current audience checks, storage isolation, poll and reaction privacy, connection consent, reply expiry, scoped moderation, and account export and deletion. The WebSocket checks observe only empty authorized invalidations and confirm that an ineligible account receives no event. The general suite also runs the existing production startup, security and readiness regressions.

The browser suite covers the draft and preview flow, audience changes, private saves and reactions, poll thresholds, chat context revocation and keyboard focus. The Moments feed and protected photo viewer were exercised at 360×800, 390×844, 430×932, 768×1024 and 1440×900 in both themes. Captures use isolated fictional accounts and are stored in the ignored `frontend/playwright-report/phase-2m7/` directory.

## 1. Backend Automated Tests (`pytest`)
Command: `backend\.venv\Scripts\pytest.exe -v`  
Result: **8 passed, 0 failed**

| Test | Scope | Status |
|---|---|---|
| `test_health_and_campuses` | Health endpoint & SRM KTR campus listing | PASSED |
| `test_registration_18_plus_and_domain_and_outbox_verification` | 18+ age gate, `@srmist.edu.in` domain check, local outbox verification | PASSED |
| `test_discovery_incognito_and_mutual_match` | Incognito privacy rule, free likes received, mutual match creation | PASSED |
| `test_secret_crush_mutual_reveal` | Mutual Secret Crush reveal & match creation | PASSED |
| `test_photo_upload_and_delete` | Pillow upload, EXIF stripping, WebP generation, deletion | PASSED |
| `test_activities_and_messaging_and_admin` | Campus Hangouts create/join, chat messaging, admin stats & report resolution | PASSED |
| `test_security_privacy_and_access_controls` | One-sided crush privacy, incognito handle 403, unauthorized chat 404, block isolation, prod dev-outbox 404 | PASSED |
| `test_password_reset_undo_weekly_pick_and_account_deletion` | Weekly pick, undo pass, outbox password reset, account deletion | PASSED |

## 2. Frontend Unit Tests (`vitest`) & Build
Command: `npm test && npm run build` (in `frontend/`)  
- Vitest: **2 passed, 0 failed** (`tests/app.test.tsx`)
- TypeScript (`tsc -b`) & Vite build: **Passed** (`dist/` generated)

## 3. End-to-End Browser Tests (`playwright`)
Command: `npx playwright test` (in `frontend/`)  
Result: **2 passed, 0 failed** (`tests/e2e.spec.ts`)
- Full campus user journey (Landing -> Demo Login -> Discover -> Secret Crush Mutual Reveal -> Hangouts -> Chat -> Admin) with **0 console errors** and **0 failed network requests**.
- Multi-user independent browser contexts + mobile viewport (`390x844`) layout check.

## 4. Captured Screenshots

Historical captures are retained locally in `docs/screenshots/`. Current browser runs save captures under `frontend/playwright-report/`.
- `01-landing.png`
- `02-discover.png`
- `03-secret-crush.png`
- `04-hangouts.png`
- `05-chat.png`
- `06-admin.png`
- `07-mobile-discover.png`

## 5. Physical mobile session and contextual comment regression (12 December 2026)

- Backend: **132 passed**. Includes a fresh two-account registration/verification/onboarding and photo-comment → reciprocal match → chat journey; profile removal makes the referenced media context unavailable without deleting the comment.
- Vitest: **4 passed**. Confirms session state survives interrupted API and session-restoration requests.
- Playwright: **80 passed serially and 80 passed with two workers**. Covers visible Profile/Privacy & Safety sign-out, accessible confirmation, server session revocation, session recovery after transient API interruption, and the chat display for an original contextual prompt comment.
- TypeScript and production build: passed.
- Fresh Alembic upgrade to `c2d6a8f11740`: passed.
- These are isolated automated tests, not a physical-device verification. The user must retest the LAN deployment after its backend and frontend are restarted.
