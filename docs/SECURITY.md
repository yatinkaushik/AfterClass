# AfterClass Security & Privacy Controls

For responsible disclosure, use the [repository’s security policy](../SECURITY.md).

## Enhanced conversations

Romantic chat routes share the same eligibility check for participants, active match, campus, account standing, age, onboarding, and bidirectional blocks. The server authorizes every message page, individual message, search result, quote, preference view, and voice playback request. Report evidence uses a separate campus moderator route and is available during pending review until its retention deadline. Existing anonymous and activity conversations retain their distinct authorization rules.

Voice messages accept only canonical mono 16 kHz PCM WAV. The server validates the exact RIFF header, byte count and decoded sample duration before insertion. Audio URLs require an active session on every full, HEAD and range request. Responses use private no-store caching. No recorded filename, browser identifier, transcript, or public object URL is stored.

SQLite serializes message writes, limits, edits, reactions, withdrawals, and scoped hides. One reaction per message and user is enforced in the database. Send retries use a client UUID and a keyed digest. Withdrawals clear message content, opening snapshots, audio and reactions and remove its linked notifications. Participant-only hides apply to that user’s timeline, search, quotes, audio and linked notifications. Notification bodies stay generic.

WebSocket frames carry invalidation IDs and flags through existing session validation. Frames never contain message bodies or recordings. The client redacts deleted messages and their quotes from its conversation and search caches, and reloads authorized data after reconnecting. Downloaded content, cached historical backups, screenshots, and recordings made by participants remain subject to the [retention policy](DATA_RETENTION.md).

## Conversation games

Game endpoints require bearer authentication and reuse the existing romantic or accepted Campus conversation authorization. Each game is scoped to the exact conversation and both participants. Blocking, suspension, account deletion, ended connections and cancelled events revoke access. Campus pause and Incognito rules still apply. Campus and Study Buddy expose only the non-romantic Rapid Fire and Would You Rather questions. Anonymous Blind Match has no game scope.

The response builder emits only the current viewer’s own unrevealed answer and the public information needed for their turn. Mutual survey and date choices require both submissions and a reveal. The lie, its explanation, and the favourite remain private until their round is revealed. A custom favourite’s guess is visible only to its author during judging. The app uses private no-store game responses and clears game caches on revocation and reconnection. The existing session- and origin-checked WebSocket sends empty game invalidations. The in-app inbox links to the authorized conversation and keeps its game notices generic. Global preferences, mute and archive settings apply.

Game writes use the existing local rate limiter and text safety checks. They validate the submitting actor, turn and game state. Unique keys and transactional updates handle retries, simultaneous submissions and plan confirmations. A game report places the reporter’s description and any already-visible counterpart content in the existing campus moderation queue. Report evidence is bounded and restricted to pending authorized review. [Game data retention](DATA_RETENTION.md#conversation-games)

## Production and test boundaries

Campus administrators manage releases only for their own campus. Global and cross-campus release writes require a verified administrator explicitly named in `FEATURE_FLAG_OPERATOR_EMAILS`. The API checks effective flags on protected product routes and media. Change history is scoped, and export, deletion, core reporting and moderation evidence retain their existing authorization. [Release controls and transitions](PHASE_2N_LAUNCH_STRATEGY.md#administration)

Email verification and password recovery check separate token purposes and consume codes with an atomic update. After updating from Phase 2M.9, request new verification or recovery links for any pending instructions. Provider failures on recovery and resend preserve the public response. The SMTP adapter records delivery failures without recording messages or codes.

The production reverse proxy runs as an unprivileged user and logs request paths without queries or referrers. The backend image keeps structured application logs and disables raw access logs. The loopback release exercise checked these controls with fictional verification and recovery messages. [Release candidate security evidence](PHASE_2M10_RELEASE_CANDIDATE.md#changes-from-the-release-audit)

Production startup rejects the built-in development signing key, blank keys and the old replacement placeholder. Production requires SMTP configuration and disables both local outbox and demo sign-in routes. The shared demo password is rejected for seeded identities outside development, including identities from older local databases. Fresh demo accounts use a reserved example domain.

Keep populated environment files, protected media, databases, logs and backups outside Git. Pytest and Playwright create separate database and media directories. The read-only storage audit in the [Phase 2M handover](PHASE_2M_PROGRESS.md#upload-storage-audit) can inspect local uploads without moving or deleting files.

The service worker precaches only the offline document, manifest and icon. It leaves `/api`, `/uploads` and `/ws` to the browser network stack. Phase 2M.9 exercises the offline fallback while a valid session remains on the device, then confirms sign-out revokes the original photo URL. Conversation and experience revocations continue to clear affected in-memory queries. The onboarding polish continues to use the existing server draft and upload endpoints.

## Double Dates

Only active adult campus accounts with visible profiles can pair, discover or join groups. One-time friend codes use 32 cryptographically random bytes and are stored as SHA-256 digests. Claiming requires a verified session, scopes the invitation to that recipient and discloses no profile details. Acceptance consumes the code. Unqualified, expired, wrong-campus, withdrawn and reused codes receive the same unavailable response. Code lookups charge quota even when the lookup fails.

Pair discovery applies same-campus, block, report, account and visibility checks across all four people. All cross-pair comparisons respect the existing strict preferences. Pair profile review and pending group confirmation bind to exact revision numbers. The server derives the actor from the session. A group stays pending until four distinct users confirm. An approved profile and a confirmed group are separate decisions.

Room access checks both pairs, all four immutable seats, current account and campus eligibility, and every blocking relationship. Group message and reply queries also require the same group and respect each viewer’s hides. Search and quoted previews filter removed content. Media routes apply these checks to full, HEAD and range requests. Voice messages share the existing WAV format, duration, rate and storage limits. Group photos use canonical WebP and protect both uploaded group photos and member thumbnails. Moderators use the existing scoped queue and pending evidence endpoints.

Group WebSocket and notification events carry no private selections, names, content or reasons for closure. The browser clears affected data on revocation and loads authorized state again on reconnect. Vibe Check seals choices until the fourth submission. The planner exposes aggregate suggestions and each participant’s own preferences and approval. Firm conflicts prevent agreement. A changed suggestion removes all prior approvals.

Leaving a group or dissolving a pair removes the corresponding group’s ordinary content for everyone. Blocking and loss of account eligibility use the same neutral closure. A pair-only discovery pause invalidates pending proposals and leaves confirmed groups accessible. An individual profile pause or Incognito closes affected groups. Groups never continue with three participants. Existing downloads or screenshots remain outside server control. [Double Dates retention](DATA_RETENTION.md#double-dates)

## Campus Hub

Campus listings require an active, verified adult account with a completed profile. Cross-campus users, blocked or reported peers, suspended accounts and profiles in Pause or Incognito are excluded. Dating invitations apply mutual romantic preferences. Study Buddy requires independent visibility from both students and uses a separate invitation and conversation store. An activity invitation cannot create a romantic match.

A private event RSVP is owner-only. Event partner discovery requires bilateral opt-in, compatible intention and an active, published event. Moderators can manage only their own campus directory. Private submissions stay visible to the submitter and campus moderators, including after rejection. Event links are HTTPS links and the backend never fetches the page.

Accept, decline, withdraw and end operations verify participant roles. SQLite serializes invitation creation, acceptance, safety changes and chat writes. An opaque request ID does not grant access. Each message operation requires an accepted, currently eligible connection. Campus reports use the existing moderation queue and include the reporter’s description and the invitation reference. New activity responses send a private no-store cache policy.

## Discovery preferences and recommendations

Discovery uses the same campus, account, blocking and incognito rules for every collection. Dealbreakers on either profile require a matching, disclosed value. A missing or private value contributes no preference match. Explicit social browsing keeps the friendship and activity filters that existed before this release. Recommendation interactions recheck current eligibility server-side, including the active day for Most Compatible and the current pass for Second Chance.

Private answers and matching rules are owner-scoped. A discovery response contains disclosed attributes and shared reasons, without exact completion timestamps, private rules, or numerical scores. Second Chance excludes a student the viewer has reported even if the report was dismissed. Only the viewer's own report history participates in that filter.

The daily recommendation record keeps the current campus-local day and up to five recent candidate IDs per viewer. It is removed on account deletion. Eligibility is rechecked before a stored candidate can be displayed or acted on. Voice uses the existing authenticated media path and contributes no ranking weight.

## Campus Moments

- Live reads require a verified adult with a visible profile in the same active campus. The audience gate checks the current match or selected Campus Hub connection, mutual Discovery requirements where applicable, blocks, reports, suspension, account deletion, hide and mute state. Campus publishing and audience expansion require explicit consent. Anonymous Blind Match pauses the entire Moments feed for participants.
- Uploads have account rate and byte limits. JPEG, PNG and WebP are decoded to validate the bytes, then resized and re-encoded with metadata removed. The photo and avatar endpoints authorize each GET and HEAD with the existing session boundary and send private, no-store responses. Evidence has a separate pending-review, same-campus moderator check.
- Polls permit one current vote per eligible account through a unique database key. The author and voters see aggregates after the configured threshold. Bookmarks and seen state are viewer-only. Private reactions are visible to the actor and an authorized author. The automatic notification path uses generic text without post content or identities.
- Contextual likes use the existing swipe flow and require explicit identity disclosure. An incoming like can be reciprocated through the ordinary Likes flow. Replies require the exact live one-to-one connection. Chat stores an access-checked reference that resolves to an unavailable placeholder after revocation or expiry.
- A SQLite write reservation handles publication retries, quotas, audience changes, vote replacement and deletion atomically. WebSocket events use empty payloads, and HTTP authorizes the refreshed content independently. Session revocation also closes invalid sockets. [Campus Moments data handling](DATA_RETENTION.md#campus-moments)

## Music and date experiences

- Music overlap uses voluntarily disclosed labels, normalized locally. Hiding music removes it from discovery filters, explanations and shared-profile views. Conversation suggestions also respect existing pause and incognito rules. Ordinary discovery scoring is independent of music overlap.
- Private playlists, Aux rounds, date preferences, bucket lists, plans and reflections require a current eligible romantic match. Accepted Campus Hub chats can share a standalone track card. Group chats and unrevealed Blind Match sessions have no new music or date operations.
- Aux submissions remain private through the ready state. Reveal checks both participants' submissions against the current question snapshot. Roulette returns a suggested idea using both sets of constraints and keeps each person's choices private. Only the reflection author can see their notes or individual responses. Mutual interest requires two explicit opt-ins.
- A write transaction reserves the SQLite writer before checking quotas, version numbers or memberships. Uniqueness keys protect retries. Playlist reorder checks the full current track ID set and revision. Changing proposed plan details clears approvals. Both participants must confirm the exact current revision.
- Outbound links accept canonical direct HTTPS paths on supported music providers. Validation strips tracking parameters, rejects redirect paths, credentials and misleading hosts, and performs no network requests. Client links open only after a user's action with opener and referrer isolation. [Supported links and data handling](PHASE_2M_PROGRESS.md#2m8-music-and-date-experiences)
- Track and idea reports capture bounded visible excerpts under existing campus moderation. Account exports include the requester's own game submissions and optional reflections, as well as their own music and date contributions. Blocking, suspension, unmatching and account deletion invalidate shared access. The WebSocket sends content-free notifications and invalidations. HTTP independently checks each read, including eligibility and retention.

## Rich profile media

Voice audio uses a bounded raw upload, an exact PCM WAV schema, one recording per account and a database-backed upload limit. The service validates the complete header and sample count before accepting bytes. It stores no original filename, device metadata or transcript. The protected media route reauthorizes every full, HEAD and range request against the current session and profile visibility. Review access requires a pending report and a verified moderator in the same campus.

Poll choices are local until sent as a contextual swipe. The stored question and answer describe that specific interaction, with no vote ledger or count. Text moderation applies to photo captions, poll content and comments. Voice moderation is manual and version-specific.

1. **Institutional Verification & 18+ Gate**:
   - Registration enforces `age_confirmed_18_plus == True` and verifies `birth_date` is at least 18 years old.
   - Email domain must match the selected campus (`@srmist.edu.in` for SRM KTR).
2. **Password Hashing**:
   - **Argon2id** via `argon2-cffi` (`time_cost=3`, `memory_cost=65536`, `parallelism=2`).
3. **Session & Token Security**:
   - Signed JWT access & refresh tokens (`PyJWT` HS256) with strict expiry.
   - Suspended or unverified users are rejected at dependency level (`get_current_verified_user`).
4. **Local Rate Limiting**:
   - Database-backed fixed-window rate limiter (`rate_limits` table) on `/auth/register`, `/auth/login`, and `/auth/resend`.
5. **Privacy-by-Design**:
   - **Incognito Discovery**: Incognito profiles are excluded from general discovery and Secret Crush name choices. Existing connection and explicit-like visibility rules still apply.
   - **Secret Crush**: Unrevealed entries never notify or expose the target.
   - **EXIF Stripping**: Pillow re-encodes uploaded photos to WebP, stripping GPS/camera EXIF metadata.
   - **Bidirectional Blocking**: Blocking hides profiles, deactivates matches, and prevents activity/crush interactions.
6. **Content Guardrails**:
   - Local moderation guardrail checks bios, prompts, hangouts, swipe notes, and chat messages.

### Browser session recovery

Browser sessions use same-origin `HttpOnly`, `SameSite=Strict` cookies for the access and refresh tokens. Refresh tokens share the access session ID, so revoking that session invalidates every token in the session. The `/auth/session` endpoint is non-cacheable and renews the browser cookies only after checking account verification, suspension, account generation, token version and session revocation. A network failure or WebSocket interruption is not treated as proof of logout; the client retains its current auth state and offers retry. A confirmed anonymous/invalid session, password reset, suspension or explicit sign-out still revokes or clears the session.
