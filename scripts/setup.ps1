$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

Write-Host "=== AfterClass Local Setup ===" -ForegroundColor Cyan

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example"
}

New-Item -ItemType Directory -Force -Path "storage\uploads", "storage\email_outbox" | Out-Null

if (-not (Test-Path "backend\.venv")) {
    Write-Host "Creating Python virtual environment..."
    python -m venv "backend\.venv"
}

Write-Host "Installing backend dependencies..."
& "$Root\backend\.venv\Scripts\pip.exe" install -r "$Root\backend\requirements.txt"

Write-Host "Running database migrations & seeding SRM KTR demo data..."
Push-Location "$Root\backend"
& "$Root\backend\.venv\Scripts\alembic.exe" upgrade head
& "$Root\backend\.venv\Scripts\python.exe" -m app.scripts.seed
Pop-Location

Write-Host "Installing frontend dependencies..."
Push-Location "$Root\frontend"
npm install
Pop-Location

Write-Host "`nSetup complete! Run .\scripts\start.ps1 to launch AfterClass." -ForegroundColor Green
