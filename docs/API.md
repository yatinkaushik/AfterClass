# AfterClass API Reference

Base URL: `http://127.0.0.1:8000/api/v1`  
Interactive Swagger UI: `http://127.0.0.1:8000/docs`

## Endpoints
### Campuses
- `GET /campuses` — List active universities/campuses.

### Auth & Verification
- `POST /auth/register` — Register with institutional email, 18+ birth date confirmation, and campus handle.
- `POST /auth/verify` — Verify 6-digit code and receive JWT access + refresh tokens.
- `POST /auth/resend` — Re-issue verification code to local outbox.
- `POST /auth/login` — Authenticate with Argon2id password verification.
- `POST /auth/refresh` — Refresh access token.
- `GET /auth/dev-outbox` — *(Development only)* Inspect local verification emails.

### Profile & Media
- `GET /profile/me` / `PUT /profile/me` — Read/update bio, intent, prompts, interests, personality sliders, and incognito mode.
- `POST /profile/photos` — Upload photo (Pillow validates, strips EXIF, saves WebP + thumbnail).
- `DELETE /profile/photos/{photo_id}` — Delete photo.

### Discovery & Matching
- `GET /discovery/feed` — Personality-ranked campus discovery feed (supports `intent`, `department`, `graduation_year`, `interest`).
- `GET /discovery/likes-received` — View all incoming likes for free.
- `POST /discovery/swipe` — Record `like`, `pass`, or `super_note`; creates `Match` + WebSocket alert on mutual like.

### Secret Crush
- `GET /secret-crush` — List private Secret Crushes (up to 5).
- `POST /secret-crush` — Add campus `@handle`; triggers Mutual Reveal + Match if reciprocal.
- `DELETE /secret-crush/{crush_id}` — Remove Secret Crush.

### Activities (Campus Hangouts)
- `GET /activities` / `POST /activities` — Browse or host campus hangouts.
- `POST /activities/{id}/join` / `POST /activities/{id}/leave` / `DELETE /activities/{id}` — Join, leave, or cancel hangouts.

### Matches, Chat & WebSockets
- `GET /matches` / `DELETE /matches/{id}` — List active matches or unmatch.
- `GET /matches/{id}/messages` / `POST /matches/{id}/messages` — Read/send messages with real-time WebSocket push.
- `WS /ws?token=<access_token>` — Real-time `new_message`, `new_match`, `secret_crush_reveal`, `notification`, and `typing` events.

### Safety & Admin
- `POST /safety/block/{user_id}` / `DELETE /safety/block/{user_id}` / `GET /safety/blocks`
- `POST /safety/report`
- `GET /admin/stats`, `GET /admin/reports`, `POST /admin/reports/{id}/resolve`
- `GET /admin/campuses`, `POST /admin/campuses`, `PATCH /admin/campuses/{id}/toggle`
