# AfterClass Phase 3 — Production Readiness Assessment

The [Phase 2M.10 release candidate](PHASE_2M10_RELEASE_CANDIDATE.md) supersedes the local measurements and runtime evidence below. The current images passed loopback Docker, local mocked SMTP, HTTPS, restart and isolated restoration. Staging infrastructure, trusted TLS, campus deliverability and institutional sign-off are still beta launch gates.

## 1. Go / No-Go Recommendation

- **Public Launch:** **NO-GO** (external institutional email SMTP credentials, TLS certificates, hosted PostgreSQL validation, multi-worker WebSocket pub/sub, and legal/operational sign-off are not yet provisioned).
- **Invitation-Only Campus Beta (Single-Host, SRM KTR):** **CONDITIONAL GO** once the external prerequisites in Section 4 are configured on the target host.

## 2. Implemented Readiness Controls

- **Strict Environment Separation (`backend/app/core/config.py`, `backend/app/main.py`)**:
  - `APP_ENV` supports `development`, `testing`, and `production`.
  - Production startup (`validate_production_settings`) fails fast if `DEBUG=true`, `SECRET_KEY` is the default or `<32` characters, `CORS_ORIGINS` or `TRUSTED_HOSTS` contains `*`, `EMAIL_PROVIDER != "smtp"`, `SMTP_HOST`/`SMTP_FROM` are missing, `WEB_CONCURRENCY != 1`, or `BETA_INVITE_ONLY=true` without `BETA_INVITE_CODES`.
  - Production disables `/docs`, `/redoc`, `/openapi.json`, `/api/v1/auth/dev-outbox`, `/api/v1/auth/dev-demo/*`, and demo account seeding.
  - Enforces `TrustedHostMiddleware`, security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `Strict-Transport-Security`), and generic 500 error responses.
- **Transactional Email Adapter (`backend/app/services/email_outbox.py`)**:
  - Added `SMTPEmailService` (STARTTLS / SSL, configurable timeout, safe error logging without codes/tokens/passwords).
  - Production cannot fall back to `LocalEmailOutboxService`.
- **Closed-Beta Controls (`backend/app/api/v1/auth.py`, `backend/app/main.py`)**:
  - `REGISTRATION_ENABLED`, `MAINTENANCE_MODE`, `BETA_INVITE_ONLY` + constant-time `BETA_INVITE_CODES`, `BETA_MAX_USERS`, and `ALLOWED_CAMPUS_DOMAINS` enforced server-side.
- **Database & Single-Worker Enforcement (`backend/app/core/database.py`)**:
  - SQLite WAL + `PRAGMA foreign_keys=ON` + `PRAGMA busy_timeout=5000`.
  - `WEB_CONCURRENCY=1` enforced for initial beta because `ws_manager` (`backend/app/websocket/manager.py`) holds connections in-process.
- **Health & Readiness**:
  - `GET /health` (liveness) and `GET /ready` (database connectivity check).

## 3. Isolated Load & Performance Measurements

Measured on the local Windows development host (`TestClient`, 8 concurrent threads, 24 requests per endpoint, isolated SQLite WAL database with 34 seeded profiles):

| Workload | Median (p50) | p95 | Max | Errors |
| --- | ---: | ---: | ---: | ---: |
| `POST /api/v1/auth/login` (Argon2id) | 386.4 ms | 471.1 ms | 488.2 ms | 0 |
| `GET /api/v1/discovery/feed` | 199.6 ms | 322.0 ms | 324.4 ms | 0 |
| `GET /api/v1/notifications` | 80.0 ms | 153.1 ms | 169.9 ms | 0 |
| `GET /uploads/<protected_photo>` | 73.3 ms | 105.6 ms | 111.2 ms | 0 |

*Note: Local loopback benchmarks do not represent public internet latency, reverse-proxy TLS overhead, or PostgreSQL production capacity.*

## 4. Remaining External Launch Blockers

1. Provision real transactional SMTP credentials (e.g., Brevo free tier, 300/day) and verify SPF/DKIM/DMARC deliverability to `@srmist.edu.in` (see [Zero-Cost Hosting Guide](ZERO_COST_HOSTING.md)).
2. Provision an OCI Always Free ARM64 (or alternative) host with persistent storage, TLS certificates (`deploy/nginx.conf`), and DNS pointing to the beta domain. *(Local Docker Compose staging with Nginx TLS, mocked SMTP, WebSockets, protected media, restart persistence, and container backup/restore was verified on Docker Desktop 29.5.3.)*
3. Generate and store production `SECRET_KEY` and `BETA_INVITE_CODES` outside source control, and initialize the clean production database with `python -m app.scripts.init_prod`.
4. Assign trained campus human moderators and complete legal/operational review of the draft Privacy Policy, Terms of Use, and Community Guidelines.
5. Verify PostgreSQL driver (`psycopg`) and migrations on staging before switching away from SQLite.
