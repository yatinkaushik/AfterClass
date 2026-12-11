# AfterClass Closed-Beta Launch Checklist

- [ ] Confirm effective Launch V1 features for the invite-only campus and document any explicit campus overrides. Review the [Phase 2N rollout](PHASE_2N_LAUNCH_STRATEGY.md).

The Phase 2M.10 candidate was tested locally with production images, isolated volumes, mocked SMTP and a self-signed TLS certificate. Confirm physical device workflows, provide assigned campus moderation coverage and exercise recovery on the proposed host before sending invitations. [Release readiness matrix](PHASE_2M10_RELEASE_CANDIDATE.md#readiness-matrix)

- [x] `APP_ENV=production` startup validation blocks unsafe defaults (`SECRET_KEY`, `DEBUG`, `*` CORS/hosts, `outbox` email, `WEB_CONCURRENCY > 1`).
- [x] API docs (`/docs`, `/redoc`, `/openapi.json`) and dev endpoints (`/dev-outbox`, `/dev-demo/*`, demo seeding) disabled in production.
- [x] Configurable SMTP email adapter (`SMTPEmailService`) implemented and tested with mocks; production cannot fall back to local outbox.
- [x] Closed-beta server controls implemented (`REGISTRATION_ENABLED`, `MAINTENANCE_MODE`, `BETA_INVITE_ONLY`, `BETA_MAX_USERS`, `ALLOWED_CAMPUS_DOMAINS`).
- [x] Campus isolation enforced for moderators across reports, user suspension, and photo verification review.
- [x] Retention cleanup service and admin endpoint (`POST /api/v1/admin/retention/cleanup`) implemented.
- [x] Dockerfiles, Nginx TLS reverse proxy config, `docker-compose.prod.yml`, `.dockerignore`, and `.env.production.example` prepared and validated (`docker compose config`).
- [x] Frontend `zod` upgraded to v4 (`0` `npm audit --omit=dev` vulnerabilities); Python `pip-audit` (**0 vulns**) and `bandit -ll` (**0 medium/high issues**) passed.
- [x] Atomic `BetaInvite` redemption (`f1b2c3d4e5f6`), clean `init_prod.py`, and backup/restore scripts verified.
- [x] Containerized HTTPS staging stack verified: non-root `afterclass`, `alembic upgrade head`, `init_prod`, invite-only registration, mocked SMTP, `HttpOnly`/`Secure` cookies, protected media, TLS WebSocket, restart persistence, and container SQLite/uploads backup/restore.
- [x] Security, backend, Vitest, and Playwright parallel suites passed.
- [ ] **External**: Provision OCI Always Free (or alternative) host, persistent storage, and TLS certificates (see `docs/ZERO_COST_HOSTING.md`).
- [ ] **External**: Provision transactional SMTP credentials and test real delivery to `@srmist.edu.in`.
- [ ] **External**: Generate production `SECRET_KEY` and `BETA_INVITE_CODES` in `.env`.
- [ ] **External**: Complete legal/operational review of draft Privacy Policy, Terms of Use, and Community Guidelines.
- [ ] **External**: Assign campus moderators and verify backup/restore on the target host.
