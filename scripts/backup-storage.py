"""Create a SQLite snapshot and ZIP of uploads, failing if any directory cannot be read."""

from argparse import ArgumentParser
from contextlib import closing
from datetime import datetime, timezone
import os
from pathlib import Path
import sqlite3
from stat import S_ISREG
from zipfile import ZIP_DEFLATED, ZipFile


def fail_walk(error: OSError) -> None:
    raise error


def backup(storage: Path, destination: Path) -> Path:
    storage = storage.resolve(strict=True)
    uploads = storage / "uploads"
    destination = destination.resolve()
    if destination.is_relative_to(uploads.resolve()):
        raise ValueError("The backup destination must be outside uploads.")

    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
    target = destination / f"afterclass-backup-{stamp}"
    temporary = destination / f"{target.name}.incomplete"
    temporary.mkdir(parents=True, exist_ok=False)
    database = storage / "afterclass.db"
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as source:
        with closing(sqlite3.connect(temporary / database.name)) as snapshot:
            source.backup(snapshot)
            if snapshot.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                raise RuntimeError("SQLite snapshot integrity check failed.")
            if snapshot.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise RuntimeError("SQLite snapshot contains invalid foreign keys.")

    with ZipFile(temporary / "uploads.zip", "x", compression=ZIP_DEFLATED) as archive:
        for parent, _, filenames in os.walk(uploads, onerror=fail_walk):
            for filename in filenames:
                path = Path(parent) / filename
                if S_ISREG(path.stat().st_mode):
                    archive.write(path, path.relative_to(uploads))
    return temporary.rename(target)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--storage", type=Path, required=True)
    parser.add_argument("--destination", type=Path, required=True)
    args = parser.parse_args()
    print(f"Backup complete: {backup(args.storage, args.destination)}")
