# Known Limitations (Local-First Edition)

1. **Local Email Outbox**: Verification emails are written to `storage/email_outbox/*.json` instead of being sent over external SMTP, enabling 100% offline localhost usage.
2. **Single-Process WebSocket Registry**: `ConnectionManager` stores active WebSocket connections in-memory. Scaling to multiple backend workers later would use Redis Pub/Sub.
3. **Local Filesystem Media**: Uploaded photos are stored in `storage/uploads/`. Multi-node deployment would swap `LocalImageService` for S3/R2.
4. **PostgreSQL**: SQLite (WAL mode) is used by default because PostgreSQL is not installed locally; SQLAlchemy 2.x + Alembic are configured for seamless PostgreSQL migration.
