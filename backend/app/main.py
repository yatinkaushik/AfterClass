import asyncio
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timezone
import logging
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.v1.router import api_router
from app.api.v1.media import router as media_router
from app.api.v1.double_date_media import media as double_date_media_router
from app.api.v1.moment_media import media as moment_media_router
from app.core.config import settings, validate_production_settings
from app.core.database import Base, SessionLocal, engine
from app.core.logging import configure_logging
from app.scripts.seed import seed_database
from app.services.campus_hub import cleanup_campus_hub
from app.services.chat import chat_write, cleanup_chat, due_reminders
from app.services.games import cleanup_games
from app.services.double_dates import purge_double_dates, signals as double_date_signals
from app.services.moment_lifecycle import purge_moments, signals as moment_signals
from app.services.experiences import cleanup_experiences
from app.websocket.manager import ws_manager

logger = logging.getLogger("afterclass.app")


def _maintain_conversations() -> tuple[list[int], set[int], set[int]]:
    try:
        now = datetime.now(timezone.utc)
        with SessionLocal() as db:
            with db.begin():
                chat_write(db)
                cleanup_games(db, now)
                cleanup_campus_hub(db, now)
                cleanup_chat(db, now)
                _, changed = purge_double_dates(db, now)
                _, moments = purge_moments(db, now)
                cleanup_experiences(db, now)
            return due_reminders(db, now), changed, moments
    except SQLAlchemyError:
        logger.warning("Conversation maintenance could not run.")
        return [], set(), set()


async def _campus_retention() -> None:
    while True:
        await asyncio.sleep(3600)
        reminders, changed, moments = await asyncio.to_thread(_maintain_conversations)
        await double_date_signals(changed, revoke=True)
        await moment_signals(moments, revoke=True)
        for user_id in reminders:
            await ws_manager.send_to_user(user_id, "notification", {})


@asynccontextmanager
async def lifespan(_app: FastAPI):
    configure_logging(settings.DEBUG)
    validate_production_settings(settings)
    if not settings.is_production:
        Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if not settings.is_production:
            seed_database(db, include_demo=settings.is_development, include_game_examples=settings.is_development)
    finally:
        db.close()
    retention = asyncio.create_task(_campus_retention())
    try:
        yield
    finally:
        retention.cancel()
        with suppress(asyncio.CancelledError):
            await retention


def create_app() -> FastAPI:
    is_prod = settings.is_production
    application = FastAPI(
        title="AfterClass API",
        description="Something more than attendance. Privacy-first college dating & social discovery platform.",
        version="1.0.0",
        lifespan=lifespan,
        docs_url=None if is_prod else "/docs",
        redoc_url=None if is_prod else "/redoc",
        openapi_url=None if is_prod else "/openapi.json",
    )

    if is_prod:
        application.add_middleware(
            TrustedHostMiddleware,
            allowed_hosts=settings.trusted_hosts_list,
        )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @application.middleware("http")
    async def security_and_operational_middleware(request: Request, call_next):
        if settings.HTTPS_ONLY:
            forwarded_proto = request.headers.get("x-forwarded-proto") if settings.ALLOW_PROXY_HEADERS else None
            effective_scheme = forwarded_proto or request.url.scheme
            if effective_scheme != "https" and request.url.path not in {"/health", "/ready"}:
                https_url = request.url.replace(scheme="https")
                return RedirectResponse(url=str(https_url), status_code=307)

        if settings.MAINTENANCE_MODE and request.url.path not in {"/health", "/ready"}:
            return JSONResponse(
                status_code=503,
                content={"detail": "AfterClass is temporarily in maintenance mode. Please try again shortly."},
            )

        response = await call_next(request)
        if request.url.path.startswith(('/api/v1/campus-hub/', '/api/v1/matches', '/api/v1/notifications',
                                        '/api/v1/discovery', '/api/v1/activities', '/api/v1/blind-match',
                                        '/api/v1/admin/reports', '/api/v1/features', '/api/v1/admin/features',
                                        '/api/v1/games/', '/api/v1/double-dates',
                                        '/api/v1/moments', '/uploads/moments', '/api/v1/experiences')):
            response.headers.setdefault('Cache-Control', 'private, no-store')
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(self), geolocation=(), microphone=()")
        if settings.HTTPS_ONLY:
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return response

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception):
        logger.exception("Unhandled application error", extra={"extra_data": {"error_type": type(exc).__name__}})
        if settings.DEBUG:
            return JSONResponse(status_code=500, content={"detail": str(exc)})
        return JSONResponse(status_code=500, content={"detail": "An unexpected internal error occurred."})

    application.include_router(media_router)
    application.include_router(api_router)
    application.include_router(double_date_media_router)
    application.include_router(moment_media_router)

    @application.get("/health")
    def health() -> dict:
        return {"status": "ok", "app": settings.APP_NAME, "env": settings.APP_ENV}

    @application.get("/ready")
    def ready() -> JSONResponse:
        db = SessionLocal()
        try:
            db.execute(text("SELECT 1"))
            return JSONResponse(status_code=200, content={"status": "ready", "database": "ok"})
        except Exception:
            return JSONResponse(status_code=503, content={"status": "unavailable", "database": "error"})
        finally:
            db.close()

    return application


app = create_app()
