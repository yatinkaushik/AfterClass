param([string]$DestinationRoot = "")

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
if (-not $DestinationRoot) {
    $DestinationRoot = Join-Path $Root "storage\backups"
}

$PythonExe = Join-Path $Root "backend\.venv\Scripts\python.exe"
& $PythonExe (Join-Path $PSScriptRoot "backup-storage.py") --storage (Join-Path $Root "storage") --destination $DestinationRoot
if ($LASTEXITCODE -ne 0) { throw "AfterClass backup failed." }
