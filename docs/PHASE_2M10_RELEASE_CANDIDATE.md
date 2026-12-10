# Phase 2M.10 release candidate

The local release candidate was exercised on Windows with isolated SQLite fixtures and in Docker Desktop 29.5.3 with Linux containers. The Docker checks used loopback HTTPS with a short-lived self-signed certificate and a local SMTP sink. The prior checkpoint was `1907c8cdcf037cf8f3b249bb6be13a0041cade5a`.

## Verification scope

| Journey | Feature and integration evidence |
| --- | --- |
| Student signup and conversation | Registration, invite use, SMTP verification, password recovery, verified sign-in, onboarding drafts and privacy settings, protected media, discovery, contextual photo like, mutual match, and conversation. The complete fictional registration-to-chat path also ran through Docker. |
| Profiles and inbound discovery | Profile editing, personality prompts, voice prompts, photo captions, polls, Discovery collections, Most Compatible, Standouts, Weekly Pick, Same Frequency and Secret Crush use the existing API and browser regressions. |
| Romantic conversation and planning | Opening Moves, Match Notes, voice messages, edits, replies, reactions, deletion, interactive games, private submissions, Pass the Aux, Music Chemistry, collaborative playlists, Date Roulette, date bucket list, date plan revisions and private reflections. The scenarios use separate sessions for each participant and verify consent and visibility changes. |
| Double Dates and group planning | Friend pairing, pair profile approval, reciprocal decisions and four independent confirmations before group access. Group chat, Vibe Check, collaborative planning and participant safety have separate API and browser checks. |
| Campus participation | Campus Hub, temporary availability, Free After Class, campus events, Study Buddy and Hangouts. Study consent opens an academic conversation without creating a romantic match. Hangouts capacity and participation remain scoped to eligible students. |
| Campus Moments | Draft, publish, audience selection, protected media, poll and reactions, reply, expiry, revocation and retention. Revoked content disappears from previews and media access. |
| Safety, privacy and operational recovery | Blind Match anonymity, block, report, unmatch, moderation, suspension, notification privacy, account export and deletion, revoked sessions, network retry, reconnect, and offline recovery. The Docker flow also tested authentication and WebSocket revocation after password recovery. |

The API is FastAPI with SQLAlchemy and Alembic on SQLite WAL. The frontend is React and Vite, and Nginx terminates TLS and forwards HTTP and WebSocket traffic. The single backend worker owns active WebSockets. Protected media uses authenticated routes and stays outside frontend caching. Campus moderators review reports and photo verification evidence manually. The existing controls bound unwanted requests and upload rates, and moderator procedures still need staffing, escalation ownership and review response targets.

## Changes from the release audit

- Verification and recovery tokens now carry a purpose. Issuance invalidates earlier codes for the same flow, and a conditional database write restricts consumption to one request. Send failures on resend and recovery keep the same public response as an absent account. Existing unprefixed codes remain in the database and must be requested again.
- Both production containers run as unprivileged users. Nginx listens on internal ports 8080 and 8443 while Compose publishes the existing public ports. The HTTP redirect and HTTPS proxy use path-only access logs that omit query strings and referrers. Backend access logging is disabled in the image, with structured application logs retained. Fixture verification and recovery values were absent from the inspected container logs.
- The Windows backup now fails on traversal errors and leaves partial output under an `.incomplete` name. The Windows and container backup scripts validate SQLite foreign keys in addition to integrity, and the container script uses private backup permissions and passes file paths as data.

## Container runtime and data

Both images built and ran in an isolated Compose project with a dedicated SQLite volume and loopback bindings. The backend executed as UID 999 and Nginx as UID 101. Production startup rejected the debug fixture. HTTP redirected to TLS, health and database readiness returned 200, production docs and demo endpoints returned 404, and response cookies had `HttpOnly`, `Secure` and `SameSite=Strict`. Password recovery invalidated the prior credentials and closed its WebSocket. The test also verified cross-origin logout rejection, protected media, contextual matching, chat notifications over WSS, and playlist authorization.

Restart persistence passed. The container Linux backup was imported into a different Compose volume. Alembic, API startup, authentication, the original protected photo, and chat history worked after recovery. Only the test projects were stopped, and their volumes were retained. The normal Windows app was started separately. The local SQLite check found 195 preserved rows across 84 tables at revision `9a25ebd7c163`, and all 16,526 upload hashes match the baseline. Fresh migration and upgrade copying the previous checkpoint passed SQLite integrity and foreign key checks.

The full Windows backup restored into a new directory. The snapshot and restored SQLite database matched all original row fingerprints, passed integrity and foreign key checks, and opened at the expected revision. The ZIP and restored directory matched the full inventory. The restored app started with isolated storage, signed in a fictional account, served its protected photo and revoked media access after sign-out.

The local archive inventory accounts for 263,443,584 bytes. It includes 34 referenced photos (280,261 bytes), eight unreferenced files (64,935 bytes), 16,483 historical test files (263,098,388 bytes) and one empty placeholder. No currently referenced photo is missing. The 33 historical directories and the eight unreferenced files are candidates for a separate owner-approved review. Deduplication would require checking references against the latest inventory before making changes. The 15,963 copies beyond the first occurrence of each digest represent 131,564,107 bytes across this inventory. Keep the private path and digest inventory and all archives outside Git.

## Performance

The production build measured 103,887 gzip bytes for initial landing JavaScript and 133,104 for Discovery, matching Phase 2M.9. The largest separate chunks were the account form at 41,434 gzip bytes, Double Dates at 13,590, Games at 11,582, and Moments at 8,627. In five fresh Chromium contexts per route, median time to the visible heading was 127 ms for landing and 279 ms for Discovery when the regression suite was idle. A concurrent run had medians of 196 ms and 430 ms. Chromium reported zero installability errors.

The loopback HTTPS workload used four clients and fictional data. Login had 12 requests and each other route had 24. The sample produced zero errors. Idle memory just before the run was 81.66 MiB for the API and 10.96 MiB for Nginx. SQLite matching and game writes, group approvals, playlist edits and date revisions have concurrency and idempotency regression coverage. The table reports elapsed request time and throughput for this machine and data set.

| Endpoint | Median ms | p95 ms | Requests/s |
| --- | ---: | ---: | ---: |
| Login | 1296.8 | 1468.9 | 3.1 |
| Discovery | 148.2 | 238.1 | 24.8 |
| Notifications | 87.8 | 129.8 | 45.7 |
| Chat history | 149.0 | 260.0 | 24.5 |
| Protected media | 52.3 | 80.1 | 72.7 |
| Campus Moments | 83.6 | 131.9 | 45.2 |
| Shared music | 114.9 | 168.8 | 31.6 |
| Shared dates | 106.2 | 208.5 | 33.7 |

## Regression and publication checks

The release candidate passed 125 backend tests, including the Phase 3 and Phase 4A production security cases. The focused simultaneous-like rerun passed after strengthening that case. Two Vitest tests, TypeScript, the production build, and all 77 Chromium tests in each of the serial and parallel runs passed. npm and pip audits reported zero known dependency vulnerabilities. The Bandit run reported zero medium or high findings. The public checkpoint is gated on a Gitleaks scan of the exact staged patch and excludes local configuration, certificates, databases, media, backup and test output. Dependency notices and approved assets carry forward from the base release without additional assets or dependency changes.

## Readiness matrix

| Area | Result | Evidence or remaining work |
| --- | --- | --- |
| Functional completeness | PASS | Fictional end-to-end workflows and feature suite coverage above. |
| Frontend quality | PASS | Seven Chromium viewport sizes and both themes. Existing local screenshots cover compact mobile, tablet and desktop layouts. |
| Accessibility | PARTIAL | Keyboard and focus, touch target, contrast, validation, dialog and reduced motion checks. Assistive technology interoperability needs manual testing. |
| Backend correctness | PASS | Full Pytest, migration, safety and transactional regression coverage. |
| Security | PASS | Local application boundary checks, scoped codes and single-use consumption, container guards, audits, TLS, cookie, logging and revocation checks. |
| Privacy | PASS | Authorization, media and cache checks cover campus, session, block, deletion and audience changes. |
| Consent | PASS | Opt-ins, anonymous boundaries, personal and group approvals, and revised proposals verified. |
| Moderation | PARTIAL | Campus-scoped reporting, review, evidence and suspension verified. Human beta response coverage remains a launch prerequisite. |
| Performance | PASS | Bounded HTTPS load and Chromium bundle measurements. Target host and realistic account volumes require staging validation. |
| Database integrity | PASS | Fresh and upgrade migrations, integrity, foreign keys and live fingerprint checks. |
| Backup and restore | PASS | Windows and Docker restores passed. The Windows recovery matched all 195 rows and 16,526 upload hashes before startup. |
| Docker runtime | PASS | Current local Linux images, isolated TLS, non-root execution, local SMTP, WSS, persistence and recovery verified. |
| PWA | PASS | Chromium installability, manifest, cache updates, offline fallback and private-media revocation checked. |
| Browser compatibility | PARTIAL | Installed Chromium passed. Firefox and WebKit were absent from the installed Playwright browser set. |
| Physical devices | NOT TESTED | Native installation, mobile browser behavior and screen reader testing remain open. |
| Documentation | PASS | Current evidence, recovery and prerequisites recorded. |
| Public repository hygiene | PASS | Phase PUB exclusions and approved assets remain in place. The staged-path and secret checks gate the checkpoint. |
| Cloud infrastructure | NOT TESTED | Staging on the intended host and capacity checks require an approved deployment. |
| Real SMTP | NOT TESTED | Mocked SMTP only. Relay configuration and campus deliverability remain open. |
| Trusted TLS | NOT TESTED | Local self-signed TLS passed. Verify the staging certificate chain and renewal. |
| Legal and institutional requirements | BLOCKED | Institutional review, policy approval and a named escalation owner require human sign-off. |
| Real-user beta validation | NOT TESTED | Testing used isolated fictional accounts. |

Before an invite-only beta, secure the target host and storage, configure trusted TLS and a transactional relay, and run both a recovery drill and representative browser and accessibility journeys on that host. Assign campus moderators, schedule follow-up for abuse reports, and obtain institutional and policy sign-off before invitations go out. Reachability checks for replaced historical GitHub objects remain separate from the current publication audit. [Beta checklist](BETA_LAUNCH_CHECKLIST.md) · [Deployment runbook](DEPLOYMENT_RUNBOOK.md) · [Publication history](PUBLICATION.md)
