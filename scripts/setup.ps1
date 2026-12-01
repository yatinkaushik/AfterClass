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
    if ($LASTEXITCODE -ne 0) { throw "Python virtual environment setup failed." }
}

Write-Host "Installing backend dependencies..."
& "$Root\backend\.venv\Scripts\pip.exe" install -r "$Root\backend\requirements.txt"
if ($LASTEXITCODE -ne 0) { throw "Backend dependency installation failed." }

Write-Host "Running database migrations & seeding SRM KTR demo data..."
Push-Location "$Root\backend"
try {
    & "$Root\backend\.venv\Scripts\python.exe" -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) { throw "Database migration failed." }
    & "$Root\backend\.venv\Scripts\python.exe" -m app.scripts.seed
    if ($LASTEXITCODE -ne 0) { throw "Fictional demo seeding failed." }
} finally {
    Pop-Location
}

Write-Host "Installing frontend dependencies..."
Push-Location "$Root\frontend"
try {
    npm.cmd ci
    if ($LASTEXITCODE -ne 0) { throw "Frontend dependency installation failed." }
} finally {
    Pop-Location
}

Write-Host "`nSetup complete! Run .\scripts\start.ps1 to launch AfterClass." -ForegroundColor Green
