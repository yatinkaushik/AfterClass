$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot

& "$PSScriptRoot\stop.ps1"

Remove-Item "$Root\storage\afterclass.db*" -Force -ErrorAction SilentlyContinue
Remove-Item "$Root\storage\email_outbox\*.json" -Force -ErrorAction SilentlyContinue

Push-Location "$Root\backend"
& "$Root\backend\.venv\Scripts\alembic.exe" upgrade head
& "$Root\backend\.venv\Scripts\python.exe" -m app.scripts.seed
Pop-Location

Write-Host "Demo database reset and re-seeded for SRM KTR!" -ForegroundColor Green
