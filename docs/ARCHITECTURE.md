# AfterClass Architecture

AfterClass uses a **local-first modular monolith** architecture designed to run 100% offline on `localhost` while keeping clean interfaces for future cloud/managed upgrades.

## High-Level Components
- **Frontend (`frontend/`)**: React 19 + TypeScript + Vite + Tailwind CSS v4 + TanStack Query + Zustand + React Hook Form + Zod + Framer Motion + PWA (`manifest.webmanifest`, `sw.js`).
- **Backend (`backend/`)**: FastAPI + SQLAlchemy 2.x + Alembic + Pydantic v2 + Argon2id + PyJWT + Pillow + Native WebSockets (`/ws`).
- **Local Storage (`storage/`)**:
  - `afterclass.db`: SQLite with `PRAGMA journal_mode=WAL` and `PRAGMA foreign_keys=ON`.
  - `uploads/`: Pillow-processed, EXIF-stripped `.webp`/`.png` profile photos served at `/uploads`.
  - `email_outbox/`: Local JSON verification emails for offline registration testing.

## Replaceable Service Interfaces
- `EmailService` (`backend/app/services/email_outbox.py`): `LocalEmailOutboxService` can be swapped for SMTP / AWS SES / Postmark without touching auth routes.
- `MediaStorageService` (`backend/app/services/media.py`): `LocalImageService` can be swapped for S3 / Cloudflare R2.
- `Database` (`backend/app/core/database.py`): SQLAlchemy 2.x + Alembic `render_as_batch=True` supports switching `DATABASE_URL` to PostgreSQL.
