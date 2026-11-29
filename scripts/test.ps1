param([ValidateRange(0, 16)][int]$BrowserWorkers = 0)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$run = Join-Path $root ("frontend/playwright-report/check-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Force $run | Out-Null
$database = (Join-Path $run "backend.db").Replace("\", "/")
$previous = @{
    DATABASE_URL = $env:DATABASE_URL
    UPLOAD_DIR = $env:UPLOAD_DIR
    EMAIL_OUTBOX_DIR = $env:EMAIL_OUTBOX_DIR
}

Push-Location (Join-Path $root "backend")
try {
    $env:DATABASE_URL = "sqlite:///$database"
    $env:UPLOAD_DIR = Join-Path $run "uploads"
    $env:EMAIL_OUTBOX_DIR = Join-Path $run "outbox"
    & ".\.venv\Scripts\python.exe" -m pytest -q -p no:cacheprovider --basetemp (Join-Path $run "pytest")
    if ($LASTEXITCODE -ne 0) { throw "Backend tests failed." }
} finally {
    foreach ($key in $previous.Keys) { [Environment]::SetEnvironmentVariable($key, $previous[$key], "Process") }
    Pop-Location
}

Push-Location (Join-Path $root "frontend")
try {
    npm.cmd test
    if ($LASTEXITCODE -ne 0) { throw "Vitest failed." }
    npm.cmd run build
    if ($LASTEXITCODE -ne 0) { throw "TypeScript or production build failed." }
    if ($BrowserWorkers) {
        npm.cmd run test:e2e -- "--workers=$BrowserWorkers"
        if ($LASTEXITCODE -ne 0) { throw "Playwright failed." }
    }
} finally {
    Pop-Location
}

Write-Host "All requested checks passed." -ForegroundColor Green
