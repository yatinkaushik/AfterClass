# AfterClass Phase 3 — Security Review

Phase 2M.10 retested the production image boundary with mocked SMTP, HTTPS and authenticated WebSockets. It added purpose checks and atomic code consumption for verification and recovery, confirmed session revocation, and audited staged publication files. The current audit results and remaining verification limits are recorded in the [release candidate report](PHASE_2M10_RELEASE_CANDIDATE.md).

## 1. Security Controls Verified

- **Authentication & Sessions (`auth.py`, `deps.py`, `jwt.py`)**:
  - Argon2id password hashing (`argon2-cffi`).
  - Host-only `HttpOnly`, `SameSite=Strict`, `Secure` (in HTTPS/production) cookies for `/api/v1/auth` and `/uploads`.
  - Session revocation persisted in `revoked_sessions`; `session_version` increments on password reset and suspension; `account_created` binding prevents ID-reuse token replay.
  - Anti-enumeration: `/auth/verify`, `/auth/resend`, and `/auth/forgot-password` return generic responses for unknown accounts, and `/auth/verify` + `/auth/reset-password` enforce rate limits and single-use `used_at` invalidation.
  - CSRF defense-in-depth: `/auth/logout` and `/auth/session` reject `Sec-Fetch-Site: cross-site` and disallowed `Origin` headers.
  - WebSocket `/api/v1/auth/ws`: validates `Origin`, rejects query-string tokens, authenticates via `HttpOnly` cookie, and re-validates session state periodically and on disconnect/revocation.
- **Authorization & Privacy (`media.py`, `admin.py`, `safety.py`, `secret_crush.py`, `blind_match.py`)**:
  - Protected `/uploads/{filename}` and `/uploads/review/{request_id}` enforce authenticated, verified, 18+, same-campus, non-blocked, non-paused, and Incognito-like rules with `Cache-Control: private, no-store` and `Cross-Origin-Resource-Policy: same-origin`.
  - Moderator endpoints (`list_reports`, `resolve_report`, `admin_list_users`, `admin_toggle_suspend`, `list_photo_verifications`, `review_photo_verification`) are restricted to `admin.campus_id` (campus isolation) and log actions to `admin_audit_logs`. Suspending a user increments `session_version` and closes active WebSockets.
  - Report categories cover `harassment`, `impersonation`, `threats`, `unwanted_sexual_content`, `fake_profile`, `underage`, `spam`, `inappropriate_content`, and `other`.
- **Upload & Input Security (`media.py`, `profile.py`, `deploy/nginx.conf`)**:
  - Still JPEG/PNG/WebP only; 8 MB backend read cap (`client_max_body_size 10m` in Nginx); max 6,000 px/side and 22 MP decompression-bomb guard; Pillow re-encode strips EXIF/GPS; opaque filenames; per-user upload rate limits.

## 2. Dependency Vulnerability Check

- **Frontend (`npm audit --omit=dev`)**:
  - Upgraded `zod` from `3.25.76` to `zod@4.x` (`GHSA-mrhx-c7xc-m3w5` resolved) and updated `LandingAuthDialog.tsx` `useForm` generic types (`z.input` / `z.output`).
  - `npm audit --omit=dev` now reports **0 vulnerabilities**.
- **Backend (`pip-audit` & `bandit`)**:
  - `pip-audit -r backend/requirements.txt` and full `.venv` `pip-audit`: **No known vulnerabilities found**.
  - `bandit -r app -ll -q`: **0 medium/high findings** (replaced `random.sample` in `blind_match.py` with `secrets.SystemRandom().sample`).
- **Phase 4A Security & Container Closures**:
  - Added `BetaInvite` table (`f1b2c3d4e5f6`) with SQLite `BEGIN IMMEDIATE` serialization so concurrent registrations cannot reuse single-use/capped invite codes or exceed `BETA_MAX_USERS`.
  - Verified cross-origin `POST/PUT/PATCH/DELETE` cookie-only requests fail (`401`/`403`), cross-origin `/logout` fails (`403`), and untrusted `X-Forwarded-Proto: https` cannot bypass `HTTPS_ONLY` when `ALLOW_PROXY_HEADERS=False`.
  - Verified containerized HTTPS Nginx + FastAPI staging stack: HTTP `301` redirect to HTTPS, `/ready` exempted from `HTTPS_ONLY` redirects, `proxy_hide_header` avoids duplicate security headers, `/docs`/`/redoc`/`/openapi.json`/`/dev-outbox`/`/dev-demo/*` return `404`, backend executes as non-root `afterclass`, protected `/uploads/*` returns `401` unauthenticated and `200` with `private, no-store` when authenticated, and `wss://.../api/v1/auth/ws` authenticates via `HttpOnly` cookie.

## 3. Verification Evidence

- Backend pytest suite: **41/41 passed** (33 core/Phase 2 + 8 Phase 3 security tests in `backend/tests/test_phase3_security.py`).
- Fresh Alembic upgrade (`alembic upgrade head` across all 6 revisions) passed on an isolated SQLite database.
- Local regression testing is **not** a substitute for an external penetration test or staging infrastructure audit prior to public launch.
