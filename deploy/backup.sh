#!/usr/bin/env bash
set -euo pipefail

# Consistent SQLite + uploads backup inside Docker or bare-metal storage.
STORAGE_DIR="${1:-/app/storage}"
BACKUP_ROOT="${2:-/var/backups/afterclass}"
STAMP="$(date -u +%Y%m%d-%H%M%S)"
TARGET="${BACKUP_ROOT}/afterclass-backup-${STAMP}"

mkdir -p "${TARGET}"
umask 077

python3 -c "import sqlite3; src=sqlite3.connect('${STORAGE_DIR}/afterclass.db'); dst=sqlite3.connect('${TARGET}/afterclass.db'); src.backup(dst); dst.close(); src.close()"
python3 -c "import sqlite3; c=sqlite3.connect('${TARGET}/afterclass.db'); assert c.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'"

if [ -d "${STORAGE_DIR}/uploads" ]; then
  tar -czf "${TARGET}/uploads.tar.gz" -C "${STORAGE_DIR}" uploads
fi

echo "Backup created at ${TARGET}"
