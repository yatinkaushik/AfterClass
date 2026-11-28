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
npm install
npm run dev
```

## Future Production Upgrades
1. **PostgreSQL**: Set `DATABASE_URL=postgresql+psycopg://user:pass@host:5432/afterclass` in `.env` and run `alembic upgrade head`.
2. **SMTP / SES**: Implement `EmailService` in `backend/app/services/email_outbox.py` and disable `DEBUG` so `/api/v1/auth/dev-outbox` is disabled.
3. **Object Storage**: Implement `MediaStorageService` in `backend/app/services/media.py` for S3/R2.
