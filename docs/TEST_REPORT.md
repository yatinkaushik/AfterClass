# AfterClass Test Report

The current test counts and verification details are in the [Phase 2M.5 verification report](PHASE_2M_PROGRESS.md#2m5-verification). The records below document earlier checkpoints.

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
