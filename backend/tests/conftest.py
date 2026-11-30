"""Isolate application startup as well as dependency-injected requests."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory


def pytest_configure(config):
    storage = TemporaryDirectory(prefix="afterclass-pytest-")
    root = Path(storage.name)
    previous = {key: os.environ.get(key) for key in ("DATABASE_URL", "UPLOAD_DIR", "EMAIL_OUTBOX_DIR")}
    os.environ.update(
        DATABASE_URL=f"sqlite:///{(root / 'startup.db').as_posix()}",
        UPLOAD_DIR=str(root / "uploads"),
        EMAIL_OUTBOX_DIR=str(root / "outbox"),
    )

    def cleanup():
        from app.core.database import engine
        engine.dispose()
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        storage.cleanup()

    config.add_cleanup(cleanup)
