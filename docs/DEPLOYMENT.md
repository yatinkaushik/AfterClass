# AfterClass Local & Future Deployment Guide

## Windows (PowerShell) Quick Start
```powershell
.\scripts\setup.ps1
.\scripts\start.ps1
```
- Frontend: `http://localhost:5173`
- Backend API & Swagger: `http://127.0.0.1:8000/docs`
- Stop servers: `.\scripts\stop.ps1`
- Reset & re-seed SRM KTR demo data: `.\scripts\reset-demo.ps1`

## Cross-Platform (macOS / Linux)
```bash
cp .env.example .env
mkdir -p storage/uploads storage/email_outbox

# Backend
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
python -m app.scripts.seed
uvicorn app.main:app --host 127.0.0.1 --port 8000 &

# Frontend
cd ../frontend
npm ci
npm run dev
```

## Future Production Upgrades
1. **PostgreSQL**: Set `DATABASE_URL=postgresql+psycopg://user:pass@host:5432/afterclass` in `.env` and run `alembic upgrade head`.
2. **Transactional email**: The production configuration uses the existing SMTP implementation. The development outbox is restricted to `APP_ENV=development`.
3. **Object storage**: A future object-storage adapter must preserve the authorization checks on every media request.

## Docker and Nginx

`deploy/docker-compose.prod.yml` is a closed-beta template. It requires a populated, untracked environment file, TLS certificates and SMTP settings. For an isolated configuration check, point `docker compose` at a temporary copy with fictional environment values and run `docker compose -f deploy/docker-compose.prod.yml config --quiet`. Build the services without starting listeners with `docker compose -f deploy/docker-compose.prod.yml build`. The local PowerShell and shell walkthroughs above run without certificates or email credentials. [Deployment runbook](DEPLOYMENT_RUNBOOK.md)
