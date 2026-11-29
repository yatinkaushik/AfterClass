# AfterClass Deployment Runbook (Closed Beta)

## 1. Prerequisites

- Linux host with Docker & Docker Compose (or Python 3.12+ and Node 22+ for bare-metal).
- Persistent storage volume mounted at `/app/storage` (database + uploaded photos).
- TLS certificate and private key (`fullchain.pem`, `privkey.pem`) placed in `deploy/certs/`.
- External transactional SMTP credentials (AfterClass does **not** assume SRM provides SMTP; use an authorized transactional SMTP relay).

## 2. Environment Configuration

1. Copy `.env.production.example` to `.env` in the repository root.
2. Generate a strong signing key:
   ```bash
   python -c "import secrets; print(secrets.token_hex(32))"
   ```
3. Set `APP_ENV=production`, `DEBUG=false`, `HTTPS_ONLY=true`, `ALLOW_PROXY_HEADERS=true`, `WEB_CONCURRENCY=1`, explicit `CORS_ORIGINS` and `TRUSTED_HOSTS`, `EMAIL_PROVIDER=smtp`, SMTP settings, and `BETA_INVITE_ONLY=true` with `BETA_INVITE_CODES`.
4. **Never** commit `.env` or `deploy/certs/` to Git.

## 3. Startup & Migrations

```bash
# 1. Build and start services (single-worker backend + nginx TLS proxy)
docker compose -f deploy/docker-compose.prod.yml up -d --build

# 2. Run Alembic migrations against the persistent database
docker compose -f deploy/docker-compose.prod.yml exec backend alembic upgrade head

# 3. Verify health and database readiness
curl -fsS https://your-domain/health
curl -fsS https://your-domain/ready
```

## 4. Backup & Restore (SQLite)

- **Backup** (safe while running in WAL mode using SQLite `.backup` API):
  ```bash
  docker compose -f deploy/docker-compose.prod.yml exec backend \
    python -c "import sqlite3; src=sqlite3.connect('/app/storage/afterclass.db'); dst=sqlite3.connect('/app/storage/backup.db'); src.backup(dst); dst.close(); src.close()"
  ```
  Also back up `/app/storage/uploads/` alongside the database snapshot.
- **Restore**: Stop `backend`, replace `/app/storage/afterclass.db` (and remove stale `-wal`/`-shm` files from the old DB), restore `/app/storage/uploads/`, and restart `backend`.

## 5. Emergency Controls & Rollback

- **Emergency Registration Shutdown**: Set `REGISTRATION_ENABLED=false` in `.env` and restart `backend`.
- **Maintenance Mode**: Set `MAINTENANCE_MODE=true` in `.env` and restart `backend` (returns HTTP `503` for API routes while keeping `/health` and `/ready` active).
- **Rollback**: Check out the previous Git tag/commit, rebuild containers, and restore the pre-upgrade database backup if a schema migration occurred.
