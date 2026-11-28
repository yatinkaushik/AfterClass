$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$PidFile = Join-Path $Root "storage\.pids.json"

if (-not (Test-Path "$Root\backend\.venv\Scripts\python.exe")) {
    Write-Host "Virtual environment not found. Running setup.ps1 first..." -ForegroundColor Yellow
    & "$PSScriptRoot\setup.ps1"
}

Write-Host "Starting AfterClass Backend (http://127.0.0.1:8000)..." -ForegroundColor Cyan
$BackendProc = Start-Process -FilePath "$Root\backend\.venv\Scripts\python.exe" `
    -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000", "--ws-max-size", "16384" `
    -WorkingDirectory "$Root\backend" `
    -PassThru -WindowStyle Hidden

Write-Host "Starting AfterClass Frontend (http://localhost:5173)..." -ForegroundColor Cyan
$FrontendProc = Start-Process -FilePath "npm.cmd" `
    -ArgumentList "run", "dev" `
    -WorkingDirectory "$Root\frontend" `
    -PassThru -WindowStyle Hidden

@{
    backend_pid = $BackendProc.Id
    frontend_pid = $FrontendProc.Id
} | ConvertTo-Json | Set-Content -Path $PidFile -Encoding UTF8

Write-Host "`nAfterClass is running!" -ForegroundColor Green
Write-Host "  App:      http://localhost:5173"
Write-Host "  API Docs: http://127.0.0.1:8000/docs"
Write-Host "  Stop:     .\scripts\stop.ps1"
