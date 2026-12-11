from pathlib import Path
import os
from secrets import token_hex
import socket
import sys
from threading import Thread

from fastapi import HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

# Playwright passes a fresh directory. Never fall back to the normal local store.
BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
storage = Path(sys.argv[1]).resolve(strict=True)
if any(storage.iterdir()):
    raise RuntimeError("Playwright requires an empty, isolated storage directory.")
dist = Path(sys.argv[2]).resolve(strict=True)
listener = socket.socket()
listener.bind(("127.0.0.1", 0))
origin = f"http://127.0.0.1:{listener.getsockname()[1]}"
os.environ.update(
    APP_ENV="development", DEBUG="false", FRONTEND_URL=origin, CORS_ORIGINS=origin,
    SECRET_KEY=token_hex(32),
    FEATURE_FLAG_OPERATOR_EMAILS="aarav.cse@demo.afterclass.example",
    DATABASE_URL=f"sqlite:///{(storage / 'worker.db').as_posix()}",
    UPLOAD_DIR=str(storage / "uploads"), EMAIL_OUTBOX_DIR=str(storage / "outbox"),
)

from alembic import command
from alembic.config import Config

command.upgrade(Config(str(BACKEND / "alembic.ini")), "head")

from app.core.database import SessionLocal
from app.models.feature_flags import FeatureOverride
from app.services.features import PRESETS

with SessionLocal.begin() as db:
    db.add_all(FeatureOverride(scope_id=0, feature=key, enabled=enabled)
               for key, enabled in PRESETS["Full Experience"].items())

from app.main import app

app.mount("/assets", StaticFiles(directory=dist / "assets"), name="test_ui_assets")
app.mount("/portraits", StaticFiles(directory=dist / "portraits"), name="test_ui_portraits")
public_files = {"icon.svg", "manifest.webmanifest", "sw.js", "offline.html", "icon-192.png", "icon-512.png", "profile-voice-worklet.js"}


@app.get("/{path:path}", include_in_schema=False)
def test_frontend(path: str, request: Request):
    if path in public_files and (dist / path).is_file():
        return FileResponse(dist / path, headers={"Cache-Control": "no-cache"})
    if "text/html" not in request.headers.get("accept", "") or path.split("/")[0] in ("api", "uploads"):
        raise HTTPException(404)
    return FileResponse(dist / "index.html", headers={
        "Cache-Control": "no-store",
        "Permissions-Policy": "camera=(self), geolocation=(), microphone=(self)",
    })


server = uvicorn.Server(uvicorn.Config(app, log_level="warning", ws_max_size=16384))


def stop_on_parent_exit():
    sys.stdin.read()
    server.should_exit = True


Thread(target=stop_on_parent_exit, daemon=True).start()
print(f"AFTERCLASS_TEST_URL={origin}", flush=True)
server.run(sockets=[listener])
