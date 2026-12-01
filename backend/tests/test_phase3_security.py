from datetime import date, datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.core.config import DEV_DEFAULT_SECRET, Settings, settings, validate_production_settings
from app.core.database import Base, get_db
from app.main import app, create_app
from app.models import Campus, Notification, Profile, RateLimitEntry, Report, RevokedSession, User, VerificationToken
from app.scripts.seed import DEMO_PASSWORD, seed_database
from app.security.passwords import hash_password
from app.services.email_outbox import EmailDeliveryError, SMTPEmailService
from app.services.retention import run_retention_cleanup


@pytest.fixture()
def isolated_client(tmp_path, monkeypatch):
    from app.services.email_outbox import email_service
    from app.services.media import media_service

    upload_tmp = tmp_path / "uploads"
    outbox_tmp = tmp_path / "outbox"
    upload_tmp.mkdir(parents=True, exist_ok=True)
    outbox_tmp.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(media_service, "upload_dir", upload_tmp)
    monkeypatch.setattr(email_service, "outbox_dir", outbox_tmp)

    engine = create_engine(
        f"sqlite:///{(tmp_path / 'phase3_test.db').as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _fk(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON;")
        cur.execute("PRAGMA busy_timeout=5000;")
        cur.close()

    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    seed_database(db)
    db.close()

    def override_get_db():
        s = TestingSessionLocal()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c, TestingSessionLocal
    app.dependency_overrides.clear()


def _valid_prod_settings(**overrides) -> Settings:
    base = dict(
        APP_ENV="production",
        DEBUG=False,
        SECRET_KEY="a" * 64,
        FRONTEND_URL="https://afterclass.example.edu.in",
        CORS_ORIGINS="https://afterclass.example.edu.in",
        TRUSTED_HOSTS="afterclass.example.edu.in,testserver",
        HTTPS_ONLY=True,
        EMAIL_PROVIDER="smtp",
        SMTP_HOST="smtp.example.org",
        SMTP_FROM="AfterClass <noreply@example.org>",
        WEB_CONCURRENCY=1,
    )
    base.update(overrides)
    return Settings(**base)


def test_production_settings_validation_rejects_unsafe_defaults():
    validate_production_settings(_valid_prod_settings())

    with pytest.raises(RuntimeError, match="DEBUG"):
        validate_production_settings(_valid_prod_settings(DEBUG=True))

    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        validate_production_settings(_valid_prod_settings(SECRET_KEY=DEV_DEFAULT_SECRET))
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        validate_production_settings(_valid_prod_settings(SECRET_KEY="REPLACE_WITH_AT_LEAST_64_HEX_CHARS_FROM_SECRETS_TOKEN_HEX_32"))

    with pytest.raises(RuntimeError, match="CORS_ORIGINS"):
        validate_production_settings(_valid_prod_settings(CORS_ORIGINS="*"))

    with pytest.raises(RuntimeError, match="TRUSTED_HOSTS"):
        validate_production_settings(_valid_prod_settings(TRUSTED_HOSTS="*"))

    with pytest.raises(RuntimeError, match="EMAIL_PROVIDER"):
        validate_production_settings(_valid_prod_settings(EMAIL_PROVIDER="outbox"))

    with pytest.raises(RuntimeError, match="WEB_CONCURRENCY"):
        validate_production_settings(_valid_prod_settings(WEB_CONCURRENCY=2))

    with pytest.raises(RuntimeError, match="BETA_INVITE_CODES"):
        validate_production_settings(_valid_prod_settings(BETA_INVITE_ONLY=True, BETA_INVITE_CODES=""))


def test_production_app_hides_docs_and_blocks_dev_endpoints(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "APP_ENV", "production")
    monkeypatch.setattr(settings, "DEBUG", False)
    monkeypatch.setattr(settings, "SECRET_KEY", "x" * 64)
    monkeypatch.setattr(settings, "TRUSTED_HOSTS", "testserver")
    monkeypatch.setattr(settings, "HTTPS_ONLY", False)
    monkeypatch.setattr(settings, "EMAIL_PROVIDER", "smtp")
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.example.org")
    monkeypatch.setattr(settings, "SMTP_FROM", "AfterClass <noreply@example.org>")
    monkeypatch.setattr(settings, "DATABASE_URL", f"sqlite:///{(tmp_path / 'prod_boot.db').as_posix()}")

    prod_app = create_app()
    assert prod_app.docs_url is None
    assert prod_app.redoc_url is None
    assert prod_app.openapi_url is None

    with TestClient(prod_app) as client:
        assert client.get("/docs").status_code == 404
        assert client.get("/openapi.json").status_code == 404
        assert client.get("/api/v1/auth/dev-outbox").status_code == 404
        assert client.post("/api/v1/auth/dev-demo/aarav.cse").status_code == 404
        health = client.get("/health")
        assert health.status_code == 200
        assert health.headers["x-content-type-options"] == "nosniff"
        assert health.headers["x-frame-options"] == "DENY"


def test_smtp_email_adapter_mocked_and_failure_handling(monkeypatch):
    sent_messages = []

    class FakeSMTP:
        def __init__(self, host, port, timeout=10):
            self.host = host
            self.port = port

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def starttls(self):
            pass

        def login(self, user, password):
            pass

        def send_message(self, msg):
            sent_messages.append(msg)

    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.example.org")
    monkeypatch.setattr(settings, "SMTP_FROM", "AfterClass <noreply@example.org>")
    monkeypatch.setattr(settings, "SMTP_USER", "user")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "secret")
    monkeypatch.setattr("smtplib.SMTP", FakeSMTP)

    svc = SMTPEmailService()
    res = svc.send_verification_email("student@srmist.edu.in", "123456", "https://example/verify", "SRM KTR")
    assert res["to"] == "student@srmist.edu.in"
    assert len(sent_messages) == 1
    assert "123456" in sent_messages[0].get_content()

    class FailingSMTP(FakeSMTP):
        def send_message(self, msg):
            raise OSError("connection refused")

    monkeypatch.setattr("smtplib.SMTP", FailingSMTP)
    with pytest.raises(EmailDeliveryError):
        svc.send_password_reset_email("student@srmist.edu.in", "654321")


def test_closed_beta_controls_and_maintenance_mode(isolated_client, monkeypatch):
    client, _ = isolated_client

    monkeypatch.setattr(settings, "BETA_INVITE_ONLY", True)
    monkeypatch.setattr(settings, "BETA_INVITE_CODES", "SRM-BETA-2026")
    payload = {
        "email": "beta.user1@srmist.edu.in",
        "password": "StrongPassword@2026",
        "display_name": "Beta Student",
        "handle": "beta.student1",
        "campus_slug": "srm-ktr",
        "birth_date": "2004-06-15",
        "age_confirmed_18_plus": True,
    }
    assert client.post("/api/v1/auth/register", json=payload).status_code == 403
    payload["invite_code"] = "SRM-BETA-2026"
    assert client.post("/api/v1/auth/register", json=payload).status_code == 201

    monkeypatch.setattr(settings, "BETA_INVITE_ONLY", False)
    monkeypatch.setattr(settings, "BETA_MAX_USERS", 1)
    payload2 = {**payload, "email": "beta.user2@srmist.edu.in", "handle": "beta.student2"}
    assert client.post("/api/v1/auth/register", json=payload2).status_code == 503

    monkeypatch.setattr(settings, "BETA_MAX_USERS", 0)
    monkeypatch.setattr(settings, "REGISTRATION_ENABLED", False)
    assert client.post("/api/v1/auth/register", json=payload2).status_code == 503

    monkeypatch.setattr(settings, "MAINTENANCE_MODE", True)
    assert client.get("/health").status_code == 200
    assert client.get("/api/v1/campuses").status_code == 503


def test_anti_enumeration_single_use_link_and_csrf_logout(isolated_client):
    client, _ = isolated_client

    # Unknown email on resend returns generic 200 (no enumeration)
    r1 = client.post("/api/v1/auth/resend", json={"email": "nobody@srmist.edu.in"})
    assert r1.status_code == 200

    # Unknown email on verify returns generic 400 (not 404)
    r2 = client.post("/api/v1/auth/verify", json={"email": "nobody@srmist.edu.in", "code": "000000"})
    assert r2.status_code == 400

    # Register and verify using single-use token from link
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "link.verify@srmist.edu.in",
            "password": "StrongPassword@2026",
            "display_name": "Link User",
            "handle": "link.user",
            "campus_slug": "srm-ktr",
            "birth_date": "2004-04-10",
            "age_confirmed_18_plus": True,
        },
    )
    assert reg.status_code == 201
    outbox = client.get("/api/v1/auth/dev-outbox", params={"email": "link.verify@srmist.edu.in"}).json()
    verify_url = outbox[0]["verify_url"]
    token = verify_url.split("token=")[-1]

    ok = client.post("/api/v1/auth/verify", json={"email": "link.verify@srmist.edu.in", "token": token})
    assert ok.status_code == 200

    # Reusing the same single-use token must fail
    reused = client.post("/api/v1/auth/verify", json={"email": "link.verify@srmist.edu.in", "token": token})
    assert reused.status_code == 400

    # CSRF check rejects cross-site logout
    csrf = client.post("/api/v1/auth/logout", headers={"Sec-Fetch-Site": "cross-site"})
    assert csrf.status_code == 403


def test_moderator_campus_isolation_and_expanded_report_categories(isolated_client):
    client, SessionLocal = isolated_client
    db = SessionLocal()
    try:
        other_campus = Campus(
            slug="vit-vlr",
            name="VIT Vellore",
            short_name="VIT",
            email_domain="vit.ac.in",
            city="Vellore",
            country="India",
            spots_json=["Main Building"],
            is_active=True,
        )
        db.add(other_campus)
        db.flush()
        other_admin = User(
            email="mod@vit.ac.in",
            password_hash=hash_password(DEMO_PASSWORD),
            campus_id=other_campus.id,
            is_verified=True,
            is_admin=True,
            birth_date=date(2002, 1, 1),
            age_verified_18_plus=True,
        )
        db.add(other_admin)
        db.flush()
        db.add(Profile(user_id=other_admin.id, handle="vit.mod", display_name="VIT Mod", onboarding_completed=True))
        db.commit()
    finally:
        db.close()

    # SRM student submits report with new category
    srm_login = client.post("/api/v1/auth/login", json={"email": "ananya.ece@demo.afterclass.example", "password": DEMO_PASSWORD}).json()
    srm_headers = {"Authorization": f"Bearer {srm_login['access_token']}"}
    target_id = client.get("/api/v1/discovery/feed", headers=srm_headers).json()[0]["user_id"]
    rep = client.post(
        "/api/v1/safety/report",
        headers=srm_headers,
        json={"reported_user_id": target_id, "category": "impersonation", "details": "Using someone else's name."},
    )
    assert rep.status_code == 201
    report_id = rep.json()["report_id"]

    # VIT moderator cannot list or resolve SRM report or suspend SRM student
    vit_login = client.post("/api/v1/auth/login", json={"email": "mod@vit.ac.in", "password": DEMO_PASSWORD}).json()
    vit_headers = {"Authorization": f"Bearer {vit_login['access_token']}"}
    assert client.get("/api/v1/admin/reports", headers=vit_headers).json() == []
    assert client.post(
        f"/api/v1/admin/reports/{report_id}/resolve",
        headers=vit_headers,
        json={"status": "dismissed", "suspend_user": False},
    ).status_code == 404
    assert client.post(f"/api/v1/admin/users/{target_id}/toggle-suspend", headers=vit_headers).status_code == 400


def test_retention_cleanup_purges_expired_records(isolated_client):
    _, SessionLocal = isolated_client
    db = SessionLocal()
    try:
        user = db.query(User).first()
        old = datetime.now(timezone.utc) - timedelta(days=120)
        db.add(VerificationToken(user_id=user.id, code="111111", token="expired-tok-1", expires_at=old))
        db.add(RevokedSession(token_hash="a" * 64, user_id=user.id, revoked_at=old))
        db.add(RateLimitEntry(key="old-key", window_start=old, count=1))
        db.add(Notification(user_id=user.id, type="system", title="Old", body="Old", is_read=True, created_at=old))
        db.commit()

        counts = run_retention_cleanup(db)
        assert counts["verification_tokens"] >= 1
        assert counts["revoked_sessions"] >= 1
        assert counts["rate_limit_entries"] >= 1
        assert counts["read_notifications"] >= 1
    finally:
        db.close()


def test_readiness_endpoint_returns_ok(isolated_client):
    client, _ = isolated_client
    res = client.get("/ready")
    assert res.status_code == 200
    assert res.json()["status"] == "ready"
