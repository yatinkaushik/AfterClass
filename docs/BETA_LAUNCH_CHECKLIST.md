# AfterClass Closed-Beta Launch Checklist

- [x] `APP_ENV=production` startup validation blocks unsafe defaults (`SECRET_KEY`, `DEBUG`, `*` CORS/hosts, `outbox` email, `WEB_CONCURRENCY > 1`).
- [x] API docs (`/docs`, `/redoc`, `/openapi.json`) and dev endpoints (`/dev-outbox`, `/dev-demo/*`, demo seeding) disabled in production.
- [x] Configurable SMTP email adapter (`SMTPEmailService`) implemented and tested with mocks; production cannot fall back to local outbox.
- [x] Closed-beta server controls implemented (`REGISTRATION_ENABLED`, `MAINTENANCE_MODE`, `BETA_INVITE_ONLY`, `BETA_MAX_USERS`, `ALLOWED_CAMPUS_DOMAINS`).
- [x] Campus isolation enforced for moderators across reports, user suspension, and photo verification review.
- [x] Retention cleanup service and admin endpoint (`POST /api/v1/admin/retention/cleanup`) implemented.
- [x] Dockerfiles, Nginx TLS reverse proxy config, `docker-compose.prod.yml`, and `.env.production.example` prepared.
- [x] Security, backend (41/41), Vitest (2/2), Playwright parallel (32/32), and isolated load tests passed.
- [ ] **External**: Provision production host, persistent storage, and TLS certificates.
- [ ] **External**: Provision transactional SMTP credentials and test real delivery to `@srmist.edu.in`.
- [ ] **External**: Generate production `SECRET_KEY` and `BETA_INVITE_CODES` in `.env`.
- [ ] **External**: Complete legal/operational review of draft Privacy Policy, Terms of Use, and Community Guidelines.
- [ ] **External**: Assign campus moderators and verify backup/restore on the target host.
