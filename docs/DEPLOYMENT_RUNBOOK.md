# AfterClass Deployment Runbook (Closed Beta)

## Rich profile deployment notes

Apply Alembic revision `a66170ae5c01` before starting the new application. SQLite backups now include active voice bytes, so protect the database snapshot and WAL as private media and account for up to 960,044 additional bytes per student at the default quota. The existing uploads backup continues to cover photos.

The app document permits microphone access from its own origin via `Permissions-Policy`. Keep the document in a secure context and route all `/uploads/` traffic through the backend, including voice range requests. The worklet is served from the frontend build. Configure `PROFILE_VOICE_MAX_BYTES` and `PROFILE_VOICE_UPLOADS_PER_HOUR` in the backend environment when tighter limits are needed.

## 1. Prerequisites

- Linux host with Docker & Docker Compose (or Python 3.12+ and Node 22+ for bare-metal).
- Persistent storage volume mounted at `/app/storage` (database + uploaded photos).
- TLS certificate and private key (`fullchain.pem`, `privkey.pem`) placed in `deploy/certs/`.
- The Nginx process runs as UID and GID 101. Grant it read access to the mounted certificate and key without making the key readable by other host users. On a conventional Linux bind mount, use a protected directory with group traversal and a key readable by the mapped Nginx group. Reapply access on certificate renewal and verify `nginx -t` inside the container.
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

Phase 2N requires Alembic revision `a3e61d24b710` before the updated API starts. With no override rows, the instance uses Launch V1. Set `FEATURE_FLAG_OPERATOR_EMAILS` to the intended administrator addresses only if global release management is needed. Confirm the effective campus features from **Admin → Manage release features** after deployment. [Launch strategy](PHASE_2N_LAUNCH_STRATEGY.md)

```bash
# 1. Build the single-worker backend and Nginx TLS proxy
docker compose -f deploy/docker-compose.prod.yml build

# 2. Run Alembic migrations against the persistent database
docker compose -f deploy/docker-compose.prod.yml run --rm --no-deps backend alembic upgrade head

# 3. Initialize clean campus & initial administrator (no demo users)
docker compose -f deploy/docker-compose.prod.yml run --rm --no-deps backend \
  python -m app.scripts.init_prod --campus-slug campus-demo --campus-name "Example University" --email-domain campus.example --admin-email operator@campus.example

# 4. Start the services and verify health and database readiness
docker compose -f deploy/docker-compose.prod.yml up -d
curl -fsS https://your-domain/health
curl -fsS https://your-domain/ready
```

Alternatively, use `bash deploy/deploy.sh deploy` on the Linux host.

## 4. Backup & Restore (SQLite)

- **Windows Local**: `.\scripts\backup.ps1` and `.\scripts\restore.ps1 -BackupDir <dir> [-TargetStorageDir <dir>] [-Force]`
- The Windows wrapper also supports calling `python scripts/backup-storage.py --storage storage --destination <private-backup-root>` directly with the backend virtual environment. Run in a context that can read every upload, confirm the complete archive against the read-only inventory, and keep `.incomplete` directories out of recovery selection. Restore into an empty isolated destination first and compare media hashes before starting the restored app.
- **Linux / Container Host**: `bash deploy/backup.sh /app/storage /var/backups/afterclass`
- **Backup Frequency & Retention**: Recommended daily automated backups before any migration/deploy, retaining 14 days on encrypted host storage (never committed to Git).
- **Restore**: Stop `backend`, replace `/app/storage/afterclass.db` (removing stale `-wal`/`-shm` files), restore `/app/storage/uploads/`, verify `PRAGMA integrity_check`, and restart `backend`.

## 5. Emergency Controls & Rollback

- **Emergency Registration Shutdown**: Set `REGISTRATION_ENABLED=false` in `.env` and restart `backend`.
- **Maintenance Mode**: Set `MAINTENANCE_MODE=true` in `.env` and restart `backend` (returns HTTP `503` for API routes while keeping `/health` and `/ready` active).
- **Rollback**: Check out the previous Git tag/commit, rebuild containers, and restore the pre-upgrade database backup if a schema migration occurred.
