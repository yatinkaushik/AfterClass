param(
    [string]$DestinationRoot = ""
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
if (-not $DestinationRoot) {
    $DestinationRoot = Join-Path $Root "storage\backups"
}

$Timestamp = Get-Date -Format "yyyyMMdd-HHmmss"
$TargetDir = Join-Path $DestinationRoot "afterclass-backup-$Timestamp"
New-Item -ItemType Directory -Force $TargetDir | Out-Null

$DbPath = Join-Path $Root "storage\afterclass.db"
$UploadsDir = Join-Path $Root "storage\uploads"
$PythonExe = Join-Path $Root "backend\.venv\Scripts\python.exe"

if (-not (Test-Path $DbPath)) {
    throw "Database not found at $DbPath"
}

$BackupDb = Join-Path $TargetDir "afterclass.db"
& $PythonExe -c "import sqlite3; src=sqlite3.connect(r'$DbPath'); dst=sqlite3.connect(r'$BackupDb'); src.backup(dst); dst.close(); src.close()"
if ($LASTEXITCODE -ne 0) { throw "SQLite backup failed." }

$Integrity = & $PythonExe -c "import sqlite3; c=sqlite3.connect(r'$BackupDb'); print(c.execute('PRAGMA integrity_check').fetchone()[0])"
if ($Integrity -ne "ok") { throw "Backup integrity check failed: $Integrity" }

if (Test-Path $UploadsDir) {
    $UploadsZip = Join-Path $TargetDir "uploads.zip"
    & $PythonExe -c "
import zipfile
from pathlib import Path
src = Path(r'$UploadsDir')
with zipfile.ZipFile(r'$UploadsZip', 'w', compression=zipfile.ZIP_DEFLATED) as zf:
    for p in src.rglob('*'):
        if p.is_file():
            zf.write(p, p.relative_to(src))
"
    if ($LASTEXITCODE -ne 0) { throw "Uploads backup failed." }
}

Write-Host "Backup complete: $TargetDir" -ForegroundColor Green
