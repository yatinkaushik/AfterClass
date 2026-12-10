# AfterClass Data Inventory & Retention Policy

## 1. Data Inventory

SQLite snapshots and upload archives contain private data and need the same access controls as the live store. Keep incomplete backups out of recovery selection. An isolated restore drill should compare row and media fingerprints before app startup. [Backup and recovery verification](PHASE_2M10_RELEASE_CANDIDATE.md#container-runtime-and-data)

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
| Conversation voice | DB (`chat_voice`) | Voice messages | Active eligible match participants who can still see the message |
| Conversation preferences and state | DB (`chat_preferences`, `conversation_settings`) | Opening Moves, Match Notes and private conversation settings | Owner. Opening Moves and Match Notes are also visible to eligible romantic matches. |
| Reactions and participant hides | DB (`message_reactions`, `hidden_messages`) | Reactions and private message visibility | Eligible participants see reaction totals. A hide applies only to its owner. |
| Conversation games | DB (`games`, `game_submissions`, `game_operations`, `hidden_games`, `game_notices`, `muted_campus_games`) | Invitations, progress, revealed results, saved date suggestions and participant preferences | Eligible participants see only their authorized game state. A hide applies only to its owner. |
| Double Dates | SQLite `dd_*` tables | Friend invitations, pair revisions, private decisions, group chat and media, Vibe Checks, date plans and notice references | Eligible pair or group participants, with scoped pending evidence for campus moderators |
| Report snapshots | DB (`chat_report_evidence`) | Copy of text or audio at the time it was reported | Authorized campus moderators during pending review and before expiry |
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

### Enhanced conversations

- Voice messages expire after 90 days by default (`CHAT_VOICE_RETENTION_DAYS`). The media endpoint enforces expiry immediately, and hourly maintenance or the moderator retention action removes expired bytes. The chat can keep a neutral unavailable indicator.
- The maximum WAV size is 1,920,044 bytes per message, including its 44-byte header and up to 60 seconds of audio. Defaults allow 12 uploads an hour and 32,000,000 bytes of live recordings per sender. A separate 32,000,000-byte cap per reporter bounds retained audio evidence.
- Deleting for everyone within the configurable 24-hour window clears live content and leaves a neutral placeholder. Deleting for me records a private hide. Editing is available for 15 minutes by default. Edits replace the live text. A snapshot already retained for a report stays available to authorized moderators during pending review for up to 30 days (`CHAT_REPORT_RETENTION_DAYS`). Ordinary chat users have no edit-history view.
- Account deletion cascades to romantic messages, audio, snapshots tied to that account’s reports, reactions, and private preferences. The account export provides up to 100 visible, own sent messages at a time and includes protected download links for still-authorized audio. `GET /api/v1/profile/export/chat?before_id=…` returns earlier pages.
- Existing SQLite backups and restores include chat WAVs and report copies. Protect the database, WAL and snapshots as private media. Copies already downloaded or captured by another participant cannot be remotely erased.

### Conversation games

- Defaults allow six live games per participant (`GAME_MAX_ACTIVE`) and five new invitations per sender per hour (`GAME_INVITES_PER_HOUR`). Pending invitations expire after 72 hours (`GAME_INVITE_HOURS`). Accepted games expire after 14 days (`GAME_ACTIVE_DAYS`). A Campus conversation’s earlier deadline takes precedence.
- Completed history and closed metadata have a default 90-day retention (`GAME_HISTORY_DAYS`), with earlier Campus conversation pruning where applicable. Hourly maintenance and the moderator retention action delete expired submissions, action digests and notices, and prune old sessions in bounded batches. Access checks enforce expiry immediately. Leaving a game or ending its conversation clears its live answers and plans and preserves any independently authorized report evidence for its existing retention window.
- Account deletion cascades to game data for both participants and clears associated notices. Export includes the owner’s retained submissions, question snapshots and session state. `GET /api/v1/profile/export/games?before=…` returns earlier pages of up to 50 games. Hidden history and the other participant’s submissions are excluded.
- Game data consists of bounded text, options and short state records in SQLite. No game files or new backup service are required. Use the existing database backup and restoration procedures, protect SQLite snapshots and the WAL, and reapply outstanding deletion requests after restoration.

### Double Dates

- Pending friend codes expire after 48 hours by default (`DOUBLE_DATE_INVITE_HOURS`). The default rate is four invitations an hour per sender (`DOUBLE_DATE_INVITES_PER_HOUR`). A pending group has 72 hours to receive all four confirmations (`DOUBLE_DATE_CONFIRM_HOURS`). The default group limit is five live or pending groups per pair (`DOUBLE_DATE_MAX_GROUPS`). Pending pair interest expires after 14 days, and a Group Vibe Check expires after seven days.
- Group photo uploads reuse the current 8 MiB validated still-image limit. Stored WebP files are at most 750,000 bytes, with a default 8 MB per-pair quota (`DOUBLE_DATE_PHOTO_QUOTA_BYTES`). Private unreferenced uploads expire after one day. Superseded revisions age out of ordinary storage. Group voice shares the existing per-user chat voice byte and upload limits and its 90-day default lifetime.
- The default `DOUBLE_DATE_RETENTION_DAYS` value is 90 days. Hourly maintenance and moderator cleanup remove expired invitations, group proposals, voice and Vibe Checks, old messages and plans, superseded revisions, and closed metadata. Closure clears ordinary messages, games and plans immediately. Report snapshots keep the independent pending-review evidence window. Removing a reported pair photo revokes its ordinary and review URLs.
- Exports include the owner’s invitation history, pair information, saves and passes, group settings, sent messages, own votes, game choices and plan preferences, within bounded record limits. Voice download links stay protected. Other participants’ unrevealed decisions and invitation digests are excluded. Account deletion cascades through the closed pair and related groups.
- Pair photos and group voice bytes live in SQLite with the new group tables. The existing SQLite backup and restoration process covers them. The database, WAL, and backups are private. Reapply deletion requests before returning a restored database to service.

### Campus Moments

- Live Moments expire after 24 hours by default (`MOMENT_HOURS`). Feed, detail, saved references, chat context, inbox updates and every photo request enforce expiry on read. Hourly and moderator maintenance remove expired photos, options, votes, reactions, seen state, bookmarks, grants and notices. Owner deletion clears the same ordinary content immediately.
- Owners may enable a private archive of their own authored text, including photo and music captions and poll questions. Photos, music metadata and poll choices are purged on expiry. The archive and ordinary closure records age out after 30 days by default (`MOMENT_ARCHIVE_DAYS`). Turning the archive off clears retained text. Account deletion clears authored Moments, uploads, audience entries, own participation and associated notices.
- The uploader can stage a validated still image for 15 minutes. Images are re-encoded as WebP with a 1,200-pixel longest edge and a 750,000-byte encoded ceiling. The default per-account active and staged image quota is 6,000,000 bytes (`MOMENT_PHOTO_QUOTA_BYTES`). Original image bytes, filenames and file metadata are discarded.
- Report snapshots and bounded photo evidence are stored separately and use `CHAT_REPORT_RETENTION_DAYS`. The review endpoint requires a same-campus moderator and a current pending report. Evidence access ends after resolution or expiry. The report's normal moderation record follows existing report retention.
- Export includes the owner's active posts, available private archive, settings and own eligible interactions within bounded page limits. Chat stores references that resolve against current eligibility. The independently written reply remains subject to normal chat retention.
- Moment images and report evidence are included in SQLite backups and restores. Protect the database, WAL and backups under the existing procedures, and apply expired content cleanup and outstanding deletion requests before returning a restored copy to service. Previously downloaded or captured content cannot be remotely erased.

### Music and date experiences

Migration `9a25ebd7c163` adds eight SQLite tables for playlists, contributions, track reactions, chat references, bucket items, private choices, reflections and linked notifications. Profile music continues to use the existing profile JSON. Aux rounds and date plans reuse the conversation game tables. New records contain structured text and identifiers. They add no audio or image files and are covered by the existing SQLite backup and restore.

`EXPERIENCE_RETENTION_DAYS` defaults to 90. Playlist retention runs from the last playlist or track edit, bucket items from creation, and reflections from their last edit. Music cards expire from the send time and recheck any referenced object on each read. Closed games follow `GAME_HISTORY_DAYS`, and an expired or hidden game reference resolves to “Music unavailable”. Cleanup purges expired metadata and keeps neutral chat placeholders. Ordinary chat bodies retain their existing lifecycle.

Leaving a playlist closes it for both participants. Each person can export their own retained contributions. A playlist owner may delete a playlist while it contains only their own contributions. Account deletion cascades through owned records, affected conversations and their dependent rows. Related notification previews are filtered and invalidated. Scoped moderation evidence uses the existing `CHAT_REPORT_RETENTION_DAYS` window.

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
