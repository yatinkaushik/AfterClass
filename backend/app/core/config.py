from pathlib import Path
from typing import List, Literal
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


# Project root: .../afterclass (or workspace root)
BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent
DEFAULT_STORAGE_DIR = PROJECT_ROOT / "storage"
DEV_DEFAULT_SECRET = "afterclass-local-dev-secret-change-in-production-32chars"


class Settings(BaseSettings):
    APP_NAME: str = "AfterClass"
    APP_ENV: Literal["development", "testing", "production"] = "development"
    DEBUG: bool = True
    SECRET_KEY: str = DEV_DEFAULT_SECRET
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440
    REFRESH_TOKEN_EXPIRE_DAYS: int = 14

    DATABASE_URL: str = f"sqlite:///{(DEFAULT_STORAGE_DIR / 'afterclass.db').as_posix()}"

    BACKEND_HOST: str = "127.0.0.1"
    BACKEND_PORT: int = 8000
    FRONTEND_URL: str = "http://localhost:5173"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    TRUSTED_HOSTS: str = "localhost,127.0.0.1,testserver"
    HTTPS_ONLY: bool = False
    ALLOW_PROXY_HEADERS: bool = False
    WEB_CONCURRENCY: int = 1

    UPLOAD_DIR: str = str(DEFAULT_STORAGE_DIR / "uploads")
    DISCOVERY_RANKING_WEIGHTS: dict[str, float] = Field(default_factory=dict)
    PROFILE_VOICE_MAX_BYTES: int = Field(default=960_044, ge=46, le=960_044)
    PROFILE_VOICE_UPLOADS_PER_HOUR: int = Field(default=8, ge=1, le=60)
    CHAT_VOICE_MAX_BYTES: int = Field(default=1_920_044, ge=46, le=1_920_044)
    CHAT_VOICE_UPLOADS_PER_HOUR: int = Field(default=12, ge=1, le=60)
    CHAT_VOICE_TOTAL_BYTES: int = Field(default=32_000_000, ge=46, le=256_000_000)
    CHAT_VOICE_RETENTION_DAYS: int = Field(default=90, ge=1, le=365)
    CHAT_REPORT_RETENTION_DAYS: int = Field(default=30, ge=1, le=365)
    CHAT_EDIT_MINUTES: int = Field(default=15, ge=1, le=1440)
    CHAT_WITHDRAW_HOURS: int = Field(default=24, ge=1, le=168)
    GAME_MAX_ACTIVE: int = Field(default=6, ge=1, le=16)
    GAME_INVITES_PER_HOUR: int = Field(default=5, ge=1, le=20)
    GAME_INVITE_HOURS: int = Field(default=72, ge=1, le=168)
    GAME_ACTIVE_DAYS: int = Field(default=14, ge=1, le=30)
    GAME_HISTORY_DAYS: int = Field(default=90, ge=1, le=365)
    DOUBLE_DATE_INVITE_HOURS: int = Field(default=48, ge=1, le=168)
    DOUBLE_DATE_INVITES_PER_HOUR: int = Field(default=4, ge=1, le=12)
    DOUBLE_DATE_CONFIRM_HOURS: int = Field(default=72, ge=1, le=168)
    DOUBLE_DATE_MAX_GROUPS: int = Field(default=5, ge=1, le=12)
    DOUBLE_DATE_RETENTION_DAYS: int = Field(default=90, ge=1, le=365)
    DOUBLE_DATE_PHOTO_QUOTA_BYTES: int = Field(default=8_000_000, ge=750_000, le=32_000_000)
    MOMENT_HOURS: int = Field(default=24, ge=1, le=72)
    MOMENT_ACTIVE_LIMIT: int = Field(default=5, ge=1, le=12)
    MOMENT_TEXT_LIMIT: int = Field(default=320, ge=40, le=600)
    MOMENT_PUBLISH_PER_HOUR: int = Field(default=6, ge=1, le=24)
    MOMENT_UPLOADS_PER_HOUR: int = Field(default=5, ge=1, le=16)
    MOMENT_PHOTO_QUOTA_BYTES: int = Field(default=6_000_000, ge=750_000, le=16_000_000)
    MOMENT_POLL_MIN_VOTES: int = Field(default=3, ge=3, le=10)
    MOMENT_ARCHIVE_DAYS: int = Field(default=30, ge=1, le=90)
    PLAYLIST_ACTIVE_LIMIT: int = Field(default=5, ge=1, le=12)
    PLAYLIST_TRACK_LIMIT: int = Field(default=100, ge=1, le=100)
    DATE_BUCKET_LIMIT: int = Field(default=40, ge=1, le=120)
    EXPERIENCE_RETENTION_DAYS: int = Field(default=90, ge=7, le=365)
    EMAIL_OUTBOX_DIR: str = str(DEFAULT_STORAGE_DIR / "email_outbox")

    # Email delivery
    EMAIL_PROVIDER: Literal["outbox", "smtp"] = "outbox"
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = ""
    SMTP_USE_TLS: bool = True
    SMTP_TIMEOUT_SECONDS: int = 10

    # Closed-beta operational controls
    REGISTRATION_ENABLED: bool = True
    MAINTENANCE_MODE: bool = False
    BETA_INVITE_ONLY: bool = False
    BETA_INVITE_CODES: str = ""
    BETA_MAX_USERS: int = 0
    ALLOWED_CAMPUS_DOMAINS: str = ""

    # Only verified administrators at these addresses can manage global releases.
    FEATURE_FLAG_OPERATOR_EMAILS: str = ""

    # Configurable retention (days)
    RETENTION_VERIFICATION_DAYS: int = 7
    RETENTION_REVOKED_SESSION_DAYS: int = 30
    RETENTION_RATE_LIMIT_DAYS: int = 2
    RETENTION_READ_NOTIFICATION_DAYS: int = 90

    DEFAULT_CAMPUS_SLUG: str = "srm-ktr"

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def is_production(self) -> bool:
        return self.APP_ENV == "production"

    @property
    def is_development(self) -> bool:
        return self.APP_ENV == "development"

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip().rstrip("/") for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def trusted_hosts_list(self) -> List[str]:
        return [h.strip() for h in self.TRUSTED_HOSTS.split(",") if h.strip()]

    @property
    def beta_invite_codes_map(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for item in self.BETA_INVITE_CODES.split(","):
            raw = item.strip()
            if not raw:
                continue
            if ":" in raw:
                code_part, _, limit_part = raw.rpartition(":")
                try:
                    out[code_part.strip()] = max(1, int(limit_part.strip()))
                    continue
                except ValueError:
                    pass
            out[raw] = 1
        return out

    @property
    def beta_invite_codes_set(self) -> set[str]:
        return set(self.beta_invite_codes_map.keys())

    @property
    def allowed_campus_domains_set(self) -> set[str]:
        return {d.strip().lower().lstrip("@") for d in self.ALLOWED_CAMPUS_DOMAINS.split(",") if d.strip()}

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


def validate_production_settings(cfg: Settings | None = None) -> None:
    """Fail fast if production configuration contains unsafe defaults."""
    target = cfg or settings
    if target.APP_ENV != "production":
        return

    errors: list[str] = []
    if target.DEBUG:
        errors.append("DEBUG must be false in production.")
    secret = target.SECRET_KEY.strip()
    if len(secret) < 32 or secret == DEV_DEFAULT_SECRET or secret.startswith("REPLACE_"):
        errors.append("SECRET_KEY must be a non-default secret of at least 32 characters in production.")
    if not target.cors_origins_list or "*" in target.cors_origins_list:
        errors.append("CORS_ORIGINS must specify explicit origins without '*' in production.")
    if not target.trusted_hosts_list or "*" in target.trusted_hosts_list:
        errors.append("TRUSTED_HOSTS must specify explicit hostnames without '*' in production.")
    if target.HTTPS_ONLY and not target.FRONTEND_URL.startswith("https://"):
        errors.append("FRONTEND_URL must use https:// when HTTPS_ONLY is enabled.")
    if target.EMAIL_PROVIDER != "smtp":
        errors.append("EMAIL_PROVIDER must be 'smtp' in production; simulated local outbox is disallowed.")
    if not target.SMTP_HOST.strip() or not target.SMTP_FROM.strip():
        errors.append("SMTP_HOST and SMTP_FROM must be configured when EMAIL_PROVIDER is 'smtp'.")
    if target.WEB_CONCURRENCY != 1:
        errors.append("WEB_CONCURRENCY must be 1 for the initial beta because WebSocket state is in-process.")
    if target.BETA_INVITE_ONLY and not target.beta_invite_codes_set:
        errors.append("BETA_INVITE_CODES must be configured when BETA_INVITE_ONLY is enabled.")

    if errors:
        raise RuntimeError("Unsafe production configuration: " + " ".join(errors))


settings = Settings()
