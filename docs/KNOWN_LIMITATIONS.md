# Known Limitations (Local-First Edition)

1. **Local Email Outbox**: Verification emails are written to `storage/email_outbox/*.json` instead of being sent over external SMTP, enabling 100% offline localhost usage.
2. **Single-Process WebSocket Registry**: `ConnectionManager` stores active WebSocket connections in-memory. Scaling to multiple backend workers later would use Redis Pub/Sub.
3. **Local Filesystem Media**: Uploaded photos are stored in `storage/uploads/`. Multi-node deployment would swap `LocalImageService` for S3/R2.
4. **PostgreSQL**: SQLite (WAL mode) is used by default because PostgreSQL is not installed locally; SQLAlchemy 2.x + Alembic are configured for seamless PostgreSQL migration.


## WebSocket sessions

- AfterClass upgrades at `/api/v1/auth/ws`. Browsers send the existing host-only, HttpOnly, SameSite=Strict session cookie scoped to `/api/v1/auth`. The cookie is Secure under HTTPS and outside development. The endpoint requires an exact Origin from the configured frontend or CORS allowlist and rejects query parameters. The authenticated HTTP chat API still requires a bearer token. Origin checks protect the cookie-authenticated upgrade against cross-site WebSocket hijacking, including untrusted same-site origins.
- The server revalidates live sessions before forwarding events, on inbound traffic and at idle intervals. Logout revokes new access and refresh tokens from the same login session. Password reset invalidates previous session versions. Existing access cookies can expire normally, while legacy refresh tokens require signing in again. Account-scoped real-time hints trigger membership-checked HTTP reads. Typing requests separately validate the active conversation.
- Phase 2G verified successful and rejected handshakes, session invalidation, reconnect and credential-free localhost handshake logs. Production still requires HTTPS/WSS, production-specific origins, a strong signing secret and a reverse proxy that keeps Cookie and Authorization headers out of logs. This workspace was verified on localhost. The connection registry is in memory and requires a shared infrastructure design before multi-worker deployment.

## Raw media URLs

The static `/uploads` handler serves files directly. Profile and chat APIs enforce eligibility, but a previously obtained raw URL can still resolve independently of those checks. Raw-media authorization is unresolved. Existing notification rows retain their stored content, including previews created by earlier versions.


## Blind Match anonymity

Blind Match withholds partner identities, account IDs, profile links and media URLs until both participants consent. It shares a fixed snapshot of broad compatibility and common overlapping topics. Participants can disclose identifying information in messages or infer identity from context. Independently available public profiles and raw upload URLs retain their existing access rules. Blocking can change which public profiles remain visible, which can support inference. Anonymous blocks stay out of the identifying block list, and campus moderators can resolve reports to the underlying accounts.
