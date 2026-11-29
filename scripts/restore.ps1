param(
    [Parameter(Mandatory = $true)][string]$BackupDir,
    [string]$TargetStorageDir = "",
    [switch]$Force
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
if (-not $TargetStorageDir) {
    $TargetStorageDir = Join-Path $Root "storage"
}

$BackupDb = Join-Path $BackupDir "afterclass.db"
$UploadsZip = Join-Path $BackupDir "uploads.zip"
$PythonExe = Join-Path $Root "backend\.venv\Scripts\python.exe"

if (-not (Test-Path $BackupDb)) {
    throw "Backup database not found at $BackupDb"
}

$TargetDb = Join-Path $TargetStorageDir "afterclass.db"
if ((Test-Path $TargetDb) -and (-not $Force)) {
    throw "Target database $TargetDb already exists. Pass -Force to overwrite."
}

New-Item -ItemType Directory -Force $TargetStorageDir | Out-Null
$TargetUploads = Join-Path $TargetStorageDir "uploads"
New-Item -ItemType Directory -Force $TargetUploads | Out-Null

foreach ($suffix in @("", "-wal", "-shm")) {
    $p = "$TargetDb$suffix"
    if (Test-Path $p) { Remove-Item -Force $p }
}

Copy-Item $BackupDb $TargetDb -Force
if (Test-Path $UploadsZip) {
    Expand-Archive -Path $UploadsZip -DestinationPath $TargetUploads -Force
}

$Integrity = & $PythonExe -c "import sqlite3; c=sqlite3.connect(r'$TargetDb'); print(c.execute('PRAGMA integrity_check').fetchone()[0])"
if ($Integrity -ne "ok") { throw "Restored DB integrity check failed: $Integrity" }

Write-Host "Restore verified at $TargetStorageDir" -ForegroundColor Green
