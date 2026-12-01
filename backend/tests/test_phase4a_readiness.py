from concurrent.futures import ThreadPoolExecutor
from datetime import date
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.core.database import Base, get_db
from app.main import app, create_app
from app.models import User
from app.scripts.init_prod import initialize_production
from app.scripts.seed import DEMO_PASSWORD, seed_database


@pytest.fixture()
def isolated_env(tmp_path, monkeypatch):
    from app.services.email_outbox import email_service
    from app.services.media import media_service

    upload_tmp = tmp_path / "uploads"
    outbox_tmp = tmp_path / "outbox"
    upload_tmp.mkdir(parents=True, exist_ok=True)
    outbox_tmp.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(media_service, "upload_dir", upload_tmp)
    monkeypatch.setattr(email_service, "outbox_dir", outbox_tmp)

    engine = create_engine(
        f"sqlite:///{(tmp_path / 'phase4a.db').as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _fk(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL;")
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
    with TestClient(app) as client:
        yield client, TestingSessionLocal, engine
    app.dependency_overrides.clear()
    engine.dispose()


def test_csrf_and_proxy_header_spoofing_protection(tmp_path, monkeypatch, isolated_env):
    client, _, _ = isolated_env
    login = client.post("/api/v1/auth/login", json={"email": "aarav.cse@demo.afterclass.example", "password": DEMO_PASSWORD})
    assert login.status_code == 200

    # Cookie-only cross-origin state-changing requests without Bearer token must fail
    for method, path in [
        ("POST", "/api/v1/discovery/swipe"),
        ("PUT", "/api/v1/profile/me"),
        ("PATCH", "/api/v1/admin/campuses/1/toggle"),
        ("DELETE", "/api/v1/profile/me"),
    ]:
        res = client.request(method, path, headers={"Origin": "https://evil.example"})
        assert res.status_code in (401, 403), f"{method} {path} unexpectedly returned {res.status_code}"

    # Cross-origin cookie logout must be rejected
    assert client.post("/api/v1/auth/logout", headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.post("/api/v1/auth/logout", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403

    # Untrusted X-Forwarded-Proto cannot bypass HTTPS_ONLY when ALLOW_PROXY_HEADERS=False
    monkeypatch.setattr(settings, "HTTPS_ONLY", True)
    monkeypatch.setattr(settings, "ALLOW_PROXY_HEADERS", False)
    spoofed = client.get("/api/v1/campuses", headers={"X-Forwarded-Proto": "https"}, follow_redirects=False)
    assert spoofed.status_code == 307
    assert client.get("/health", follow_redirects=False).status_code == 200
    assert client.get("/ready", follow_redirects=False).status_code == 200


def test_atomic_invite_redemption_and_concurrent_beta_cap(isolated_env, monkeypatch):
    client, _, _ = isolated_env
    monkeypatch.setattr(settings, "BETA_INVITE_ONLY", True)
    monkeypatch.setattr(settings, "BETA_INVITE_CODES", "ONCE-CODE,TWICE-CODE:2")

    def register_one(idx: int, code: str) -> int:
        res = client.post(
            "/api/v1/auth/register",
            json={
                "email": f"concurrent{idx}@srmist.edu.in",
                "password": "StrongPassword@2026",
                "display_name": f"Student {idx}",
                "handle": f"concurrent.{idx}",
                "campus_slug": "srm-ktr",
                "birth_date": "2004-05-10",
                "age_confirmed_18_plus": True,
                "invite_code": code,
            },
        )
        return res.status_code

    with ThreadPoolExecutor(max_workers=4) as ex:
        statuses = list(ex.map(lambda i: register_one(i, "ONCE-CODE"), range(4)))
    assert statuses.count(201) == 1
    assert statuses.count(403) == 3

    # Multi-use code allows exactly 2 uses, rejects 3rd
    assert register_one(10, "TWICE-CODE") == 201
    assert register_one(11, "TWICE-CODE") == 201
    assert register_one(12, "TWICE-CODE") == 403

    # Admin can generate and list beta invites
    admin_tok = client.post("/api/v1/auth/login", json={"email": "aarav.cse@demo.afterclass.example", "password": DEMO_PASSWORD}).json()["access_token"]
    created = client.post("/api/v1/admin/beta-invites", headers={"Authorization": f"Bearer {admin_tok}"}, json={"max_uses": 3})
    assert created.status_code == 201
    assert created.json()["code"].startswith("AC-")


def test_clean_prod_init_and_production_staging_flow(tmp_path, monkeypatch):
    from app.services.email_outbox import email_service
    from app.services.media import media_service

    db_path = (tmp_path / "staging.db").as_posix()
    upload_tmp = tmp_path / "staging_uploads"
    upload_tmp.mkdir()
    monkeypatch.setattr(media_service, "upload_dir", upload_tmp)
    monkeypatch.setattr(email_service, "outbox_dir", tmp_path / "staging_outbox")

    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False}, future=True)

    @event.listens_for(engine, "connect")
    def _fk(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL;")
        cur.execute("PRAGMA foreign_keys=ON;")
        cur.execute("PRAGMA busy_timeout=5000;")
        cur.close()

    StagingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    db = StagingSession()
    try:
        init_res = initialize_production(
            db,
            campus_slug="srm-ktr",
            campus_name="SRM KTR",
            campus_short="SRM KTR",
            email_domain="srmist.edu.in",
            city="Kattankulathur",
            admin_email="beta.admin@srmist.edu.in",
            admin_password="StagingAdminPassword@2026",
            admin_birth_date=date(1999, 1, 1),
        )
        assert init_res["created_campus"] is True
        assert init_res["created_admin"] is True
        assert db.query(User).count() == 1  # No fictional demo users
    finally:
        db.close()

    sent_emails = []

    class FakeSMTP:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def starttls(self):
            pass

        def login(self, *args):
            pass

        def send_message(self, msg):
            sent_emails.append(msg.get_content())

    monkeypatch.setattr("smtplib.SMTP", FakeSMTP)
    monkeypatch.setattr(settings, "APP_ENV", "production")
    monkeypatch.setattr(settings, "DEBUG", False)
    monkeypatch.setattr(settings, "SECRET_KEY", "z" * 64)
    monkeypatch.setattr(settings, "TRUSTED_HOSTS", "testserver")
    monkeypatch.setattr(settings, "HTTPS_ONLY", False)
    monkeypatch.setattr(settings, "EMAIL_PROVIDER", "smtp")
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.example.org")
    monkeypatch.setattr(settings, "SMTP_FROM", "AfterClass <noreply@example.org>")
    monkeypatch.setattr(settings, "BETA_INVITE_ONLY", True)
    monkeypatch.setattr(settings, "BETA_INVITE_CODES", "STAGING-INVITE-1")
    monkeypatch.setattr(settings, "DATABASE_URL", f"sqlite:///{db_path}")

    prod_app = create_app()

    def override_get_db():
        s = StagingSession()
        try:
            yield s
        finally:
            s.close()

    prod_app.dependency_overrides[get_db] = override_get_db
    with TestClient(prod_app) as client:
        # Dev endpoints disabled
        assert client.get("/api/v1/auth/dev-outbox").status_code == 404
        assert client.post("/api/v1/auth/dev-demo/aarav.cse").status_code == 404

        # Register via invite code -> mocked SMTP receives verification link
        reg = client.post(
            "/api/v1/auth/register",
            json={
                "email": "real.beta@srmist.edu.in",
                "password": "StudentPassword@2026",
                "display_name": "Real Beta",
                "handle": "real.beta",
                "campus_slug": "srm-ktr",
                "birth_date": "2004-03-15",
                "age_confirmed_18_plus": True,
                "invite_code": "STAGING-INVITE-1",
            },
        )
        assert reg.status_code == 201
        assert len(sent_emails) == 1
        token = sent_emails[0].split("token=")[1].split()[0]

        ver = client.post("/api/v1/auth/verify", json={"email": "real.beta@srmist.edu.in", "token": token})
        assert ver.status_code == 200
        tok = ver.json()["access_token"]
        headers = {"Authorization": f"Bearer {tok}"}

        # Export & delete account work cleanly
        assert client.get("/api/v1/profile/export", headers=headers).status_code == 200
        assert client.delete("/api/v1/profile/me", headers=headers).status_code == 204
        assert client.get("/api/v1/profile/me", headers=headers).status_code == 401
    prod_app.dependency_overrides.clear()
    engine.dispose()
