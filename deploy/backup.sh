#!/usr/bin/env bash
set -euo pipefail

# Consistent SQLite + uploads backup inside Docker or bare-metal storage.
STORAGE_DIR="${1:-/app/storage}"
BACKUP_ROOT="${2:-/var/backups/afterclass}"
STAMP="$(date -u +%Y%m%d-%H%M%S)"
TARGET="${BACKUP_ROOT}/afterclass-backup-${STAMP}"

umask 077
mkdir -p "${BACKUP_ROOT}"
mkdir "${TARGET}"

python3 - "${STORAGE_DIR}/afterclass.db" "${TARGET}/afterclass.db" <<'PY'
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

source = Path(sys.argv[1]).resolve(strict=True)
with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as db:
    with closing(sqlite3.connect(sys.argv[2])) as snapshot:
        db.backup(snapshot)
        if snapshot.execute("PRAGMA integrity_check").fetchone() != ("ok",):
            raise RuntimeError("SQLite snapshot integrity check failed.")
        if snapshot.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise RuntimeError("SQLite snapshot contains invalid foreign keys.")
PY

if [ -d "${STORAGE_DIR}/uploads" ]; then
  tar -czf "${TARGET}/uploads.tar.gz" -C "${STORAGE_DIR}" uploads
fi

echo "Backup created at ${TARGET}"
