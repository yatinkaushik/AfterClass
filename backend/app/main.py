from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.database import Base, SessionLocal, engine
from app.core.logging import configure_logging
from app.scripts.seed import seed_database


@asynccontextmanager
async def lifespan(_app: FastAPI):
    configure_logging(settings.DEBUG)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db, include_demo=settings.APP_ENV == "development")
    finally:
        db.close()
    yield


app = FastAPI(
    title="AfterClass API",
    description="Something more than attendance. Privacy-first college dating & social discovery platform.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/uploads", StaticFiles(directory=str(settings.upload_path)), name="uploads")
app.include_router(api_router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "app": settings.APP_NAME, "env": settings.APP_ENV}
