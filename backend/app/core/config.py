from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


# Project root: .../afterclass (or workspace root)
BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent
DEFAULT_STORAGE_DIR = PROJECT_ROOT / "storage"


class Settings(BaseSettings):
    APP_NAME: str = "AfterClass"
    APP_ENV: str = "development"
    DEBUG: bool = True
    SECRET_KEY: str = "afterclass-local-dev-secret-change-in-production-32chars"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440
    REFRESH_TOKEN_EXPIRE_DAYS: int = 14

    DATABASE_URL: str = f"sqlite:///{(DEFAULT_STORAGE_DIR / 'afterclass.db').as_posix()}"

    BACKEND_HOST: str = "127.0.0.1"
    BACKEND_PORT: int = 8000
    FRONTEND_URL: str = "http://localhost:5173"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    UPLOAD_DIR: str = str(DEFAULT_STORAGE_DIR / "uploads")
    EMAIL_OUTBOX_DIR: str = str(DEFAULT_STORAGE_DIR / "email_outbox")

    DEFAULT_CAMPUS_SLUG: str = "srm-ktr"

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def upload_path(self) -> Path:
        p = Path(self.UPLOAD_DIR)
        if not p.is_absolute():
            p = (BACKEND_DIR / p).resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def email_outbox_path(self) -> Path:
        p = Path(self.EMAIL_OUTBOX_DIR)
        if not p.is_absolute():
            p = (BACKEND_DIR / p).resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p


settings = Settings()
