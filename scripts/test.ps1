$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot

Write-Host "=== Running Backend Pytest ===" -ForegroundColor Cyan
Push-Location "$Root\backend"
& "$Root\backend\.venv\Scripts\pytest.exe" -v
Pop-Location

Write-Host "`n=== Running Frontend Vitest & Build ===" -ForegroundColor Cyan
Push-Location "$Root\frontend"
npm test
npm run build
Pop-Location

Write-Host "`nAll tests and builds passed!" -ForegroundColor Green
