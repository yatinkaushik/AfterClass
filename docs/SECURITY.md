# AfterClass Security & Privacy Controls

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
   - **Incognito Discovery**: Users with `is_incognito=True` are excluded from the general discovery feed and handle lookups; they are only visible to users they explicitly like.
   - **Secret Crush**: Unrevealed entries never notify or expose the target.
   - **EXIF Stripping**: Pillow re-encodes uploaded photos to WebP, stripping GPS/camera EXIF metadata.
   - **Bidirectional Blocking**: Blocking hides profiles, deactivates matches, and prevents activity/crush interactions.
6. **Content Guardrails**:
   - Local moderation guardrail checks bios, prompts, hangouts, swipe notes, and chat messages.
