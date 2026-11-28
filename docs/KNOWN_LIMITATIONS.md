# Known Limitations (Local-First Edition)

1. **Local Email Outbox**: Verification emails are written to `storage/email_outbox/*.json` instead of being sent over external SMTP, enabling 100% offline localhost usage.
2. **Single-Process WebSocket Registry**: `ConnectionManager` stores active WebSocket connections in-memory. Scaling to multiple backend workers later would use Redis Pub/Sub.
3. **Local Filesystem Media**: Uploaded photos are stored in `storage/uploads/`. Multi-node deployment would swap `LocalImageService` for S3/R2.
4. **PostgreSQL**: SQLite (WAL mode) is used by default because PostgreSQL is not installed locally; SQLAlchemy 2.x + Alembic are configured for seamless PostgreSQL migration.

5. **Production security blocker ? WebSocket authentication.** The browser sends a bearer token in the WebSocket handshake URL query. Server or reverse-proxy handshake logging can record that credential. Before public deployment, move authentication off the logged URL or use a short-lived, single-use WebSocket credential with mandatory URL redaction. Verify the full handshake log path before exposing the service.
