# AfterClass Database Design

- **Default Engine:** SQLite (`storage/afterclass.db`) with `PRAGMA journal_mode=WAL`, `PRAGMA foreign_keys=ON`, `PRAGMA synchronous=NORMAL`.
- **PostgreSQL Portability:** All models use standard SQLAlchemy 2.x column types (`Integer`, `String`, `Boolean`, `Date`, `DateTime(timezone=True)`, `Text`, `JSON`) and Alembic migrations with `render_as_batch=True`.

## Core Tables
- `campuses`: Multi-university registry (`slug`, `email_domain`, `spots_json`).
- `users`: Institutional email, Argon2id `password_hash`, `campus_id`, `is_verified`, `is_admin`, `is_suspended`, `birth_date`, `age_verified_18_plus`.
- `verification_tokens`: 6-digit verification codes with expiry and one-time `used_at`.
- `profiles`: Unique campus `handle`, `display_name`, `department`, `degree_level`, `graduation_year`, `intent`, `prompts_json`, `interests_json`, `personality_json`, `photos_json`, `is_incognito`.
- `swipes` & `matches`: Directional swipe history and canonical `(user1_id < user2_id)` match pairs.
- `secret_crushes`: Private target handles with `is_revealed` mutual unlock.
- `activities` & `activity_participants`: Campus hangouts and attendees.
- `messages` & `notifications`: Persistent chat history and real-time notification log.
- `blocks`, `reports`, `rate_limits`: Safety, moderation queue, and local fixed-window rate limiting.
