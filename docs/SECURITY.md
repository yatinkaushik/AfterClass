# AfterClass Security & Privacy Controls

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
