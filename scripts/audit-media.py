"""Scan a local AfterClass SQLite database and uploads directory without writing to either."""
import argparse
from collections import Counter
from contextlib import closing
import hashlib
import json
from pathlib import Path, PurePosixPath
import sqlite3
from urllib.parse import unquote, urlsplit


def audit(database: Path, uploads: Path, *, include_files: bool = False) -> dict:
    profile_names = set()
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        for (value,) in db.execute("SELECT photos_json FROM profiles"):
            for photo in json.loads(value or "[]"):
                for key in ("url", "thumb_url"):
                    path = PurePosixPath(unquote(urlsplit(photo.get(key, "")).path))
                    if str(path.parent) == "/uploads":
                        profile_names.add(path.name)
        requests = db.execute("SELECT image_id, image_url, status FROM photo_verification_requests").fetchall()
        voice_count, voice_bytes = db.execute("SELECT count(*), coalesce(sum(length(audio)), 0) FROM profile_voices").fetchone()

    evidence_names = {
        PurePosixPath(urlsplit(url).path).name
        for _, url, status in requests if status == "pending"
    }
    historical_evidence_names = {PurePosixPath(urlsplit(url).path).name for _, url, _ in requests}
    groups = Counter()
    sizes = Counter()
    hashes = Counter()
    active_groups = Counter()
    active_paths = set()
    test_directories = set()
    files = []
    for path in sorted(uploads.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        relative = path.relative_to(uploads)
        count = len(relative.parts)
        if count == 1 and path.name in profile_names:
            group = "profile_photos"
        elif (count == 1 or (count == 2 and relative.parts[0] == "verification")) and path.name in evidence_names:
            group = "verification_evidence"
        elif path.name == ".gitkeep":
            group = "repository_placeholders"
        elif count > 1 and relative.parts[0].startswith("phase2"):
            group = "historical_test_artifacts"
            test_directories.add(relative.parts[0])
        else:
            group = "unreferenced_files"
        size = path.stat().st_size
        groups[group] += 1
        sizes[group] += size
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        hashes[(digest, size)] += 1
        if include_files:
            files.append({"path": relative.as_posix(), "category": group, "bytes": size, "sha256": digest})
        if group in ("profile_photos", "verification_evidence"):
            active_groups[(digest, size)] += 1
            active_paths.add(path.name)
    summary = {
        "files_by_category": dict(groups),
        "bytes_by_category": dict(sizes),
        "files": sum(groups.values()),
        "bytes": sum(sizes.values()),
        "duplicate_files_beyond_first": sum(n - 1 for n in hashes.values()),
        "duplicate_bytes_beyond_first": sum((n - 1) * size for (_, size), n in hashes.items()),
        "active_duplicate_files_beyond_first": sum(n - 1 for n in active_groups.values()),
        "missing_referenced_names": len((profile_names | evidence_names) - active_paths),
        "historical_test_directories": len(test_directories),
        "verification_records": len(requests),
        "verification_reference_names_including_reviewed": len(historical_evidence_names),
        "sqlite_voice_recordings": voice_count,
        "sqlite_voice_payload_bytes": voice_bytes,
    }
    if include_files:
        summary["inventory"] = files
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=Path("storage/afterclass.db"))
    parser.add_argument("--uploads", type=Path, default=Path("storage/uploads"))
    parser.add_argument("--inventory", action="store_true", help="Include relative filenames and SHA-256 hashes. Keep this output private.")
    args = parser.parse_args()
    if not args.uploads.is_dir():
        parser.error("The requested uploads directory does not exist.")
    print(json.dumps(audit(args.database, args.uploads, include_files=args.inventory), indent=2))
