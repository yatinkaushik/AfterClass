# Known Limitations (Local-First Edition)

1. **Local Email Outbox**: Verification emails are written to `storage/email_outbox/*.json` instead of being sent over external SMTP, enabling 100% offline localhost usage.
2. **Single-Process WebSocket Registry**: `ConnectionManager` stores active WebSocket connections in-memory. Scaling to multiple backend workers later would use Redis Pub/Sub.
3. **Local Filesystem Media**: Uploaded photos are stored in `storage/uploads/`. Multi-node deployment would swap `LocalImageService` for S3/R2.
4. **Database coverage**. The release candidate was verified on SQLite in WAL mode. PostgreSQL uses the same SQLAlchemy and Alembic setup, but needs its own verification. Protected media currently relies on SQLite JSON functions for ownership lookup.


## WebSocket sessions

- AfterClass upgrades at `/api/v1/auth/ws`. Browsers send the existing host-only, HttpOnly, SameSite=Strict session cookie scoped to `/api/v1/auth`. The cookie is Secure under HTTPS and outside development. The endpoint requires an exact Origin from the configured frontend or CORS allowlist and rejects query parameters. The authenticated HTTP chat API still requires a bearer token. Origin checks protect the cookie-authenticated upgrade against cross-site WebSocket hijacking, including untrusted same-site origins.
- The server revalidates live sessions before forwarding events, on inbound traffic and at idle intervals. Logout revokes new access and refresh tokens from the same login session. Password reset invalidates previous session versions. Existing access cookies can expire normally, while legacy refresh tokens require signing in again. Account-scoped real-time hints trigger membership-checked HTTP reads. Typing requests separately validate the active conversation.
- Phase 2G verified successful and rejected handshakes, session invalidation, reconnect and credential-free localhost handshake logs. Production still requires HTTPS/WSS, production-specific origins, a strong signing secret and a reverse proxy that keeps Cookie and Authorization headers out of logs. This workspace was verified on localhost. The connection registry is in memory and requires a shared infrastructure design before multi-worker deployment.

## Protected student media

FastAPI authorizes every `/uploads` GET or HEAD, including legacy paths, against the current account and the photo reference in the database. Browser requests use a host-only, HttpOnly, SameSite=Strict cookie scoped to `/uploads`, issued from the same session as the auth cookie. The app keeps branding in the frontend public directory. A production proxy must route the entire `/uploads` prefix to FastAPI on the frontend origin. Do not serve that directory directly, cache protected responses, or log Cookie and Authorization headers.

Owners can retrieve their own photos. Other students must meet campus, age, onboarding, profile visibility, and two-way blocking checks. Incognito photos require a current positive like from their owner. A pending pose photo can be viewed by its owner and authorized moderators at the same campus. A separate moderator-only reference route serves the current cover photo during review. Authorization ends when the decision is recorded, the cover photo changes, or the account is removed.

Authorization controls future requests. Bytes already downloaded, old browser caches, screenshots, backups and copies made outside AfterClass can remain. Some older URLs contain account IDs, and existing profile surfaces may still carry stale image references until refreshed. New uploads use opaque filenames. Media references are resolved through SQLite JSON functions. Production still needs an upstream multipart body limit as the framework can spool request bodies before the image-size check.

## Account data and moderation

The private profile export covers account and profile fields. It does not include a full archive of messages, verification evidence or campus moderation records. Removing an account invalidates sessions and removes active dependent records and media access. File cleanup follows the database commit, so an OS error can leave bytes on disk without a live authorization record. Local database backups, email outbox entries, older notification text and information another student saved have separate retention. Verification records keep their decision and reason while the account exists, and evidence files are removed after review.

Photo verification is a visual check of the submitted pose and current cover photo by a campus moderator.

## Campus engagement

Daily Question uses a local bank and a midnight Asia/Kolkata rollover for the configured Indian campuses. Each account stores its latest answer. Today’s answer can be edited or removed, and earlier answers have no public archive. Shared answers are eligible for the usual profile interaction; a like stays in Likes after the answer itself expires. Local text checks and student reports support moderation.

Date Ideas has a configurable SRM KTR catalogue. Other campuses show an empty catalogue until ideas are supplied. Budgets are broad suggestions. Chat sharing fills a draft for an authorized conversation and Hangout sharing prefills its existing form.

In-app preferences govern new inbox entries for matches and notes, Secret Crush, messages, and Hangouts. Older entries stay in the inbox. The inbox displays its 40 most recent entries. Email and push delivery are outside this feature.

Double Dates are deferred. The existing pair match and Hangout membership records cannot represent distinct, revocable consent from four participants or control when the pairs can see one another. A future implementation needs a dedicated consent and invitation lifecycle, participant-safe reporting and eligibility rechecks.


## Blind Match anonymity

Blind Match withholds partner identities, account IDs, profile links and media URLs until both participants consent. It shares a fixed snapshot of broad compatibility and common overlapping topics. Participants can disclose identifying information in messages or infer identity from context. Independently accessible profiles and photographs follow the same eligibility checks as other student media. Blocking can change which profiles remain visible, which can support inference. Anonymous blocks stay out of the identifying block list, and campus moderators can resolve reports to the underlying accounts.

## Browser test isolation

Phase 2L reproduced the Blind Match opt-out dialog race on an isolated database with one browser. A previous queue request’s completion closed a dialog opened afterward. The app now closes only the dialog associated with the completed action, and a regression holds the earlier response until the opt-out prompt is open. Serial and parallel Playwright runs give each worker its own SQLite database, upload and outbox paths, signing key and origin. Tests with network mocks block service workers. A separate PWA test verifies the worker with private media and API traffic.

## Release coverage

Phase 2M.10 verified the Linux production containers on Docker Desktop with a local SMTP sink and self-signed TLS. The Playwright installation contained Chromium. Firefox, WebKit, real mobile browsers, assistive technology interoperability and trusted staging TLS still require verification. [Current release candidate](PHASE_2M10_RELEASE_CANDIDATE.md)

The browser checks use installed Chromium with simulated viewport sizes. Real phone keyboards and safe areas, native installation UI, Firefox, WebKit and broader screen reader testing remain release follow-ups. The service worker precaches only the public offline page, manifest and icon. Private routes and their assets require the network. Layout checks and accessibility spot checks are recorded in the [local release candidate handover](LOCAL_RELEASE_CANDIDATE.md).

Database performance checks use local fixtures. Discovery and Weekly Pick still evaluate campus candidates in application code, Likes and Hangouts lists may grow with account activity, and protected photo lookups inspect stored JSON references. Validate real workloads before selecting new indexes, pagination or storage changes.

## Phase 3 beta readiness constraints

- **Single-worker WebSocket state**: `ws_manager` stores active WebSocket connections in process memory, so `WEB_CONCURRENCY=1` is enforced for the initial beta. Horizontal scaling requires adding Redis or another pub/sub broker.
- **PostgreSQL unverified on live instance**: SQLAlchemy models and Alembic migrations target PostgreSQL compatibility, but automated verification ran against SQLite WAL; run migrations and smoke tests against a live PostgreSQL staging instance before switching.
- **Identity & age assurance**: Self-declared birth dates, institutional email verification, and manual pose review do not independently prove legal adulthood or government-issued identity.
- **ARM64 live runtime unverified**: Multi-arch Docker build compatibility was tested on Windows via QEMU `buildx` emulation, but live execution on physical ARM64 hardware (e.g., OCI Ampere A1) remains unverified until cloud provisioning.
- **External prerequisites**: Real SMTP relay credentials (e.g., Brevo), TLS certificates, hosted persistent storage (e.g., OCI Always Free), a sender-authenticatable domain/subdomain, and legal review of the draft policy documents remain external prerequisites before any closed-beta launch.
