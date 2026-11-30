# AfterClass Data Inventory & Retention Policy

## 1. Data Inventory

| Data Category | Storage Location | Purpose | Access Scope |
| --- | --- | --- | --- |
| Account & Auth (`users`) | DB (`users`) | Login, campus & 18+ flag, suspension | Owner & campus moderators (admin fields) |
| Campus Email | DB (`users.email`) | Institutional eligibility & recovery | Owner & campus moderators |
| Profile & Preferences (`profiles`) | DB (`profiles`) | Discovery, compatibility, privacy flags | Eligible campus peers (respecting visibility) |
| Profile Photos | `storage/uploads/` + DB | Visual profile presentation | Authorized same-campus viewers (`no-store`) |
| Voice Prompts | DB (`profile_voices`) | Optional profile audio | Owner, eligible campus peers, and campus moderators reviewing a pending report |
| Likes & Swipes | DB (`swipes`) | Matching & compliments | Sender & recipient (when eligible) |
| Secret Crush | DB (`secret_crushes`) | Mutual crush matching | Owner only until mutual reveal |
| Blind Match | DB (`blind_match_*`) | Anonymous compatibility chat | Participants (anonymous until mutual reveal) |
| Chat Messages | DB (`messages`) | Matched student messaging | Match participants only |
| Reports & Audit Logs | DB (`reports`, `admin_audit_logs`) | Safety & moderation accountability | Campus moderators |
| Verification Evidence | `storage/uploads/verification/` | Manual pose check | Owner & campus moderators while `pending`; deleted on review |
| Notifications | DB (`notifications`) | In-app activity alerts | Owner only (latest 40) |
| Ephemeral Security Records | DB (`verification_tokens`, `revoked_sessions`, `rate_limits`) | Single-use codes, logout revocation, rate limits | System only |

## 2. Configurable Retention & Cleanup

`backend/app/services/retention.py` (`run_retention_cleanup`, also exposed to campus admins via `POST /api/v1/admin/retention/cleanup`) purges expired ephemeral records using configurable environment thresholds:

- `RETENTION_VERIFICATION_DAYS=7` — expired/used verification & reset tokens.
- `RETENTION_REVOKED_SESSION_DAYS=30` — expired session revocation entries.
- `RETENTION_RATE_LIMIT_DAYS=2` — stale rate-limit windows.
- `RETENTION_READ_NOTIFICATION_DAYS=90` — read in-app notifications.

Profile voice recordings stay active until their owner deletes or replaces them, a moderator removes them, or the account is deleted. Each action removes the applicable bytes from the live record. Voice reports keep an opaque reference under the existing report lifecycle. Moderators lose playback access if the audio is withdrawn or the report is resolved.

SQLite uses secure deletion on application connections. WAL files and historical database snapshots can still retain earlier recordings. Restrict access to the full database, WAL and backups, and rotate snapshots under the host’s retention policy. A restore can reintroduce previously deleted data, so review applicable deletion requests before returning a restored database to service.

## 3. Export & Account Deletion

### Campus Hub

Availability expires at the selected window end. Academic listings expire after seven days for one-time study or 28 days for recurring interest. An hourly cleanup removes expired listings. Expiry is also enforced immediately on reads, invitations and message access.

Pending invitations expire at the applicable activity or event deadline or after 48 hours, whichever comes first. Accepted conversations expire after 14 days or by the event’s end. A cancellation closes partner discovery and event conversations. The hourly cleanup and moderator retention action purge closed or expired invitations and their messages after 30 days and remove event interests 30 days after the scheduled end.

The account export includes own listings, event interests and submissions, sent invitations, and sent message text. Account deletion cascades to listings, attendance interest, invitations and messages. Published event announcements remain in the campus directory with the submitter link cleared. Copies in backups follow the host’s backup rotation.

- **Export (`GET /api/v1/profile/export`)**: Returns owner-scoped account and profile JSON including photo stories, the active poll, sent poll interactions and voice metadata. The owner can download the active WAV separately in Privacy & safety. Does not export other users' messages, moderation internals, or deleted verification evidence.
- **Deletion (`DELETE /api/v1/profile/me`)**: Permanently removes the user record, cascades dependent profile/match/crush/message/session records, invalidates active tokens/WebSockets, and deletes stored photo files. Database backups retain historical snapshots according to host backup rotation.

## 4. Indian Privacy & Online Safety Considerations (Non-Legal Summary)

- Designed around data minimization (optional prompts, EXIF/GPS stripping on all uploads, no third-party analytics/ad SDKs, no public photo URLs).
- Draft user-facing documents ([Privacy Policy Draft](PRIVACY_POLICY_DRAFT.md), [Terms of Use Draft](TERMS_OF_USE_DRAFT.md), [Community Guidelines Draft](COMMUNITY_GUIDELINES_DRAFT.md)) align with notice, consent, and grievance/moderation principles relevant in India (e.g., DPDP Act 2023 concepts and IT Rules grievance expectations), **but are drafts requiring qualified legal review before any public launch**.
