import io
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from PIL import Image
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, get_db
from app.main import app
from app.scripts.seed import DEMO_PASSWORD, seed_database


@pytest.fixture()
def client(tmp_path, monkeypatch):
    from app.services.media import media_service
    from app.services.email_outbox import email_service
    upload_tmp = tmp_path / "uploads"
    outbox_tmp = tmp_path / "outbox"
    upload_tmp.mkdir(parents=True, exist_ok=True)
    outbox_tmp.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(media_service, "upload_dir", upload_tmp)
    monkeypatch.setattr(email_service, "outbox_dir", outbox_tmp)

    engine = create_engine(
        f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _fk(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON;")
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
        yield c
    app.dependency_overrides.clear()


def _login(client: TestClient, email: str, password: str = DEMO_PASSWORD) -> dict[str, str]:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_health_and_campuses(client: TestClient):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    c = client.get("/api/v1/campuses")
    assert c.status_code == 200
    slugs = [x["slug"] for x in c.json()]
    assert "srm-ktr" in slugs


def test_registration_18_plus_and_domain_and_outbox_verification(client: TestClient):
    # Underage rejected
    r_young = client.post(
        "/api/v1/auth/register",
        json={
            "email": "kid@srmist.edu.in",
            "password": "StrongPassword123",
            "display_name": "Too Young",
            "handle": "tooyoung",
            "campus_slug": "srm-ktr",
            "birth_date": "2012-01-01",
            "age_confirmed_18_plus": True,
        },
    )
    assert r_young.status_code == 400

    # Non-institutional email rejected
    r_gmail = client.post(
        "/api/v1/auth/register",
        json={
            "email": "non-campus@example.org",
            "password": "StrongPassword123",
            "display_name": "Gmail User",
            "handle": "gmailuser",
            "campus_slug": "srm-ktr",
            "birth_date": "2004-05-10",
            "age_confirmed_18_plus": True,
        },
    )
    assert r_gmail.status_code == 400

    # Valid SRM student registration
    r_ok = client.post(
        "/api/v1/auth/register",
        json={
            "email": "newstudent.ktr@srmist.edu.in",
            "password": "StrongPassword123",
            "display_name": "New Student",
            "handle": "newstudent.ktr",
            "campus_slug": "srm-ktr",
            "birth_date": "2005-03-15",
            "age_confirmed_18_plus": True,
        },
    )
    assert r_ok.status_code == 201, r_ok.text

    # Fetch code from local dev outbox
    outbox = client.get("/api/v1/auth/dev-outbox", params={"email": "newstudent.ktr@srmist.edu.in"})
    assert outbox.status_code == 200
    code = outbox.json()[0]["code"]

    verify = client.post(
        "/api/v1/auth/verify",
        json={"email": "newstudent.ktr@srmist.edu.in", "code": code},
    )
    assert verify.status_code == 200
    assert "access_token" in verify.json()


def test_discovery_incognito_and_mutual_match(client: TestClient):
    aarav_hdr = _login(client, "aarav.cse@demo.afterclass.example")
    ananya_hdr = _login(client, "ananya.ece@demo.afterclass.example")

    # Tara is incognito, but she liked Aarav -> she MUST be visible in likes-received
    likes = client.get("/api/v1/discovery/likes-received", headers=aarav_hdr)
    assert likes.status_code == 200
    liked_handles = [c["display_name"] for c in likes.json()]
    assert "Tara Krishnan" in liked_handles
    assert "Ananya Iyer" in liked_handles

    # Rohan has not liked Tara; Tara must NOT appear in Rohan's discovery feed (incognito privacy)
    rohan_hdr = _login(client, "rohan.ai@demo.afterclass.example")
    rohan_feed = client.get("/api/v1/discovery/feed", headers=rohan_hdr)
    assert rohan_feed.status_code == 200
    assert "Tara Krishnan" not in [c["display_name"] for c in rohan_feed.json()]

    ananya_prof = client.get("/api/v1/profile/me", headers=ananya_hdr).json()

    def like_ananya(_):
        return client.post("/api/v1/discovery/swipe", headers=aarav_hdr,
                           json={"target_user_id": ananya_prof["user_id"], "action": "like"})

    with ThreadPoolExecutor(max_workers=2) as pool:
        replies = list(pool.map(like_ananya, range(2)))
    assert all(reply.status_code == 200 for reply in replies)
    created = [reply.json() for reply in replies if reply.json()["new_match"]]
    assert len(created) == 1 and created[0]["matched"]
    matches = client.get("/api/v1/matches", headers=aarav_hdr).json()
    assert [row["id"] for row in matches if row["other_user"]["display_name"] == "Ananya Iyer"] == [created[0]["match_id"]]


def test_secret_crush_mutual_reveal(client: TestClient):
    aarav_hdr = _login(client, "aarav.cse@demo.afterclass.example")

    # Ananya already has a secret crush on aarav.cse in seed data
    res = client.post(
        "/api/v1/secret-crush",
        headers=aarav_hdr,
        json={"display_name": "Ananya Iyer"},
    )
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["is_revealed"] is True
    assert data["matched_user"]["display_name"] == "Ananya Iyer"


def test_photo_upload_and_delete(client: TestClient):
    aarav_hdr = _login(client, "aarav.cse@demo.afterclass.example")
    img = Image.new("RGB", (400, 500), (225, 29, 72))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    buf.seek(0)

    up = client.post(
        "/api/v1/profile/photos",
        headers=aarav_hdr,
        files={"file": ("avatar.jpg", buf, "image/jpeg")},
    )
    assert up.status_code == 200, up.text
    photos = up.json()["photos"]
    assert len(photos) >= 2
    uploaded_id = photos[-1]["id"]

    dl = client.delete(f"/api/v1/profile/photos/{uploaded_id}", headers=aarav_hdr)
    assert dl.status_code == 200


def test_activities_and_messaging_and_admin(client: TestClient):
    aarav_hdr = _login(client, "aarav.cse@demo.afterclass.example")
    ananya_hdr = _login(client, "ananya.ece@demo.afterclass.example")

    # Create hangout
    act = client.post(
        "/api/v1/activities",
        headers=aarav_hdr,
        json={
            "title": "Evening Walk at Estancia",
            "description": "Casual walk and chai after 5 PM.",
            "category": "coffee",
            "spot": "Estancia",
            "scheduled_for": (datetime.now(timezone.utc) + timedelta(hours=3)).isoformat(),
            "max_participants": 3,
        },
    )
    assert act.status_code == 201
    act_id = act.json()["id"]

    join = client.post(f"/api/v1/activities/{act_id}/join", headers=ananya_hdr, json={"note": "Joining!"})
    assert join.status_code == 200
    assert join.json()["is_joined"] is True

    # Messaging in existing match
    matches = client.get("/api/v1/matches", headers=aarav_hdr).json()
    assert len(matches) >= 1
    match_id = matches[0]["id"]
    sent = client.post(
        f"/api/v1/matches/{match_id}/messages",
        headers=aarav_hdr,
        json={"content": "See you at Java Green at 4:15!", "message_type": "text"},
    )
    assert sent.status_code == 201

    # Admin dashboard stats & report resolution
    stats = client.get("/api/v1/admin/stats", headers=aarav_hdr)
    assert stats.status_code == 200
    assert stats.json()["total_users"] >= 8

    reports = client.get("/api/v1/admin/reports", headers=aarav_hdr).json()
    assert len(reports) >= 1
    resolved = client.post(
        f"/api/v1/admin/reports/{reports[0]['id']}/resolve",
        headers=aarav_hdr,
        json={"status": "reviewed", "suspend_user": False, "admin_notes": "Checked and cleared."},
    )
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "reviewed"


def test_security_privacy_and_access_controls(client: TestClient, monkeypatch):
    aarav_hdr = _login(client, "aarav.cse@demo.afterclass.example")
    rohan_hdr = _login(client, "rohan.ai@demo.afterclass.example")
    kabir_hdr = _login(client, "kabir.biotech@demo.afterclass.example")

    # 1. One-sided Secret Crush remains private
    add_one_sided = client.post(
        "/api/v1/secret-crush",
        headers=rohan_hdr,
        json={"display_name": "Diya Menon"},
    )
    assert add_one_sided.status_code == 201
    assert add_one_sided.json()["is_revealed"] is False
    diya_hdr = _login(client, "diya.mba@demo.afterclass.example")
    assert client.get("/api/v1/secret-crush", headers=diya_hdr).json() == []

    # 2. Incognito profile cannot be accessed by ID without authorization
    tara = _login(client, "tara.design@demo.afterclass.example")
    tara_id = client.get("/api/v1/profile/me", headers=tara).json()["user_id"]
    incog_lookup = client.get(f"/api/v1/profile/card/{tara_id}", headers=rohan_hdr)
    assert incog_lookup.status_code == 404

    # 3. Unauthorized / non-participant user cannot read or send messages in another match
    aarav_matches = client.get("/api/v1/matches", headers=aarav_hdr).json()
    match_id = aarav_matches[0]["id"]
    assert client.get(f"/api/v1/matches/{match_id}/messages", headers=kabir_hdr).status_code == 404
    assert (
        client.post(
            f"/api/v1/matches/{match_id}/messages",
            headers=kabir_hdr,
            json={"content": "Unauthorized!", "message_type": "text"},
        ).status_code
        == 404
    )

    # 4. Blocked users cannot interact (swipe, profile lookup, or message)
    kabir_id = client.get("/api/v1/profile/me", headers=kabir_hdr).json()["user_id"]
    assert client.post(f"/api/v1/safety/block/{kabir_id}", headers=rohan_hdr).status_code == 201
    assert (
        client.post(
            "/api/v1/discovery/swipe",
            headers=kabir_hdr,
            json={"target_user_id": client.get("/api/v1/profile/me", headers=rohan_hdr).json()["user_id"], "action": "like"},
        ).status_code
        == 403
    )
    rohan_id = client.get("/api/v1/profile/me", headers=rohan_hdr).json()["user_id"]
    assert client.get(f"/api/v1/profile/card/{rohan_id}", headers=kabir_hdr).status_code == 404

    # 5. Dev-only outbox is disabled in production
    from app.core.config import settings
    monkeypatch.setattr(settings, "DEBUG", False)
    monkeypatch.setattr(settings, "APP_ENV", "production")
    assert client.get("/api/v1/auth/dev-outbox").status_code == 404


def test_password_reset_undo_weekly_pick_and_account_deletion(client: TestClient):
    aarav_hdr = _login(client, "aarav.cse@demo.afterclass.example")

    # Weekly pick
    wp = client.get("/api/v1/discovery/weekly-pick", headers=aarav_hdr)
    assert wp.status_code == 200
    assert wp.json() is not None

    # Pass then undo pass
    feed = client.get("/api/v1/discovery/feed", headers=aarav_hdr).json()
    first_id = feed[0]["user_id"]
    client.post("/api/v1/discovery/swipe", headers=aarav_hdr, json={"target_user_id": first_id, "action": "pass"})
    undone = client.post("/api/v1/discovery/undo", headers=aarav_hdr)
    assert undone.status_code == 200
    assert undone.json()["user_id"] == first_id

    # Password reset flow via outbox
    fp = client.post("/api/v1/auth/forgot-password", json={"email": "rohan.ai@demo.afterclass.example"})
    assert fp.status_code == 200
    outbox = client.get("/api/v1/auth/dev-outbox", params={"email": "rohan.ai@demo.afterclass.example"}).json()
    reset_code = outbox[0]["code"]
    rp = client.post(
        "/api/v1/auth/reset-password",
        json={"email": "rohan.ai@demo.afterclass.example", "code": reset_code, "new_password": "NewPassword@2026"},
    )
    assert rp.status_code == 200
    _login(client, "rohan.ai@demo.afterclass.example", "NewPassword@2026")

    # Account deletion
    rohan_hdr = _login(client, "rohan.ai@demo.afterclass.example", "NewPassword@2026")
    del_res = client.delete("/api/v1/profile/me", headers=rohan_hdr)
    assert del_res.status_code == 204
    assert client.post("/api/v1/auth/login", json={"email": "rohan.ai@demo.afterclass.example", "password": "NewPassword@2026"}).status_code == 401


def test_verification_and_recovery_have_independent_lifecycles(client: TestClient):
    auth = "/api/v1/auth"
    email = "release.lifecycle@srmist.edu.in"
    original = "FictionalPassphrase@2026"
    changed = "FictionalNewPassphrase@2026"
    registration = client.post(f"{auth}/register", json={
        "email": email, "password": original, "display_name": "Release Student", "handle": "release.lifecycle",
        "campus_slug": "srm-ktr", "birth_date": "2002-05-10", "age_confirmed_18_plus": True,
    })
    assert registration.status_code == 201
    verification = client.get(f"{auth}/dev-outbox", params={"email": email}).json()[0]
    assert client.post(f"{auth}/forgot-password", json={"email": email}).status_code == 200
    messages = client.get(f"{auth}/dev-outbox", params={"email": email}).json()
    recovery = next(message for message in messages if "reset_url" in message)
    verification_token = verification["verify_url"].split("token=", 1)[1]
    recovery_token = recovery["reset_url"].split("token=", 1)[1]
    assert verification_token.startswith("verify.") and recovery_token.startswith("reset.")

    verify = {"email": email, "code": verification["code"]}
    assert client.post(f"{auth}/verify", json=verify).status_code == 200
    assert client.post(f"{auth}/verify", json=verify).status_code == 400
    reset = {"email": email, "token": recovery_token, "new_password": changed}
    assert client.post(f"{auth}/reset-password", json=reset).status_code == 200
    assert client.post(f"{auth}/reset-password", json=reset).status_code == 400
    _login(client, email, changed)


def test_recovery_response_stays_uniform_during_provider_failure(client: TestClient, monkeypatch):
    from app.services.email_outbox import EmailDeliveryError, email_service

    def fail_delivery(*args, **kwargs):
        raise EmailDeliveryError("Fixture delivery failure")

    monkeypatch.setattr(email_service, "send_password_reset_email", fail_delivery)
    url = "/api/v1/auth/forgot-password"
    known = client.post(url, json={"email": "aarav.cse@demo.afterclass.example"})
    absent = client.post(url, json={"email": "missing.person@demo.afterclass.example"})
    assert known.status_code == absent.status_code == 200
    assert known.json() == absent.json()


def test_phase2_blind_match_privacy_logout_and_verification(client: TestClient):
    aarav_hdr = _login(client, "aarav.cse@demo.afterclass.example")
    diya_hdr = _login(client, "diya.mba@demo.afterclass.example")

    # 1. Blind Match: join & verify identity is hidden until mutual reveal
    for student in (aarav_hdr, diya_hdr):
        assert client.put("/api/v1/blind-match/preference", headers=student, json={"enabled": True}).is_success
    assert client.post("/api/v1/blind-match/join", headers=aarav_hdr).json() == {"status": "waiting"}
    bm = client.post("/api/v1/blind-match/join", headers=diya_hdr)
    assert bm.status_code == 201, bm.text
    bm_data = bm.json()
    assert bm_data["status"] == "active"
    assert bm_data["revealed_user"] is None
    assert "/uploads/" not in bm.text
    assert bm_data["my_alias"] != bm_data["other_alias"]
    sess_id = bm_data["id"]

    msg = client.post(
        f"/api/v1/blind-match/{sess_id}/messages",
        headers=diya_hdr,
        json={"content": "Guess my favorite spot on campus!"},
    )
    assert msg.status_code == 201

    # 2. Daily question & date ideas
    dq = client.get("/api/v1/discovery/daily-question", headers=aarav_hdr)
    assert dq.status_code == 200
    ans = client.post(
        "/api/v1/discovery/daily-question",
        headers=aarav_hdr,
        json={"answer": "Filter coffee at Java Green after 4 PM."},
    )
    assert ans.status_code == 200
    assert len(client.get("/api/v1/discovery/date-ideas", headers=aarav_hdr).json()) >= 3

    # 3. Data export & Pause discovery privacy
    exp = client.get("/api/v1/profile/export", headers=aarav_hdr)
    assert exp.status_code == 200
    assert exp.json()["profile"]["display_name"] == "Aarav Sharma" and "handle" not in exp.json()["profile"]

    client.put("/api/v1/profile/me", headers=aarav_hdr, json={"is_paused": True})
    assert client.get("/api/v1/discovery/feed", headers=aarav_hdr).json() == []
    client.put("/api/v1/profile/me", headers=aarav_hdr, json={"is_paused": False})

    # 4. Photo verification submission & admin review
    img = Image.new("RGB", (300, 300), (244, 91, 135))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    buf.seek(0)
    pv = client.post(
        "/api/v1/profile/photo-verification",
        headers=_login(client, "rohan.ai@demo.afterclass.example"),
        files={"file": ("pose.jpg", buf, "image/jpeg")},
    )
    assert pv.status_code == 201
    req_id = pv.json()["id"]
    rev = client.post(
        f"/api/v1/admin/verifications/{req_id}/review",
        headers=aarav_hdr,
        json={"decision": "approved", "notes": "Pose verified"},
    )
    assert rev.status_code == 200
    assert len(client.get("/api/v1/admin/audit-logs", headers=aarav_hdr).json()) >= 1

    # 5. Session revocation on logout
    assert client.post("/api/v1/auth/logout", headers=diya_hdr).status_code == 200
    assert client.get("/api/v1/profile/me", headers=diya_hdr).status_code == 401



def test_landing_demo_sign_in_is_development_only(client: TestClient, monkeypatch):
    from app.core.config import settings
    from app.models import User

    monkeypatch.setattr(settings, "APP_ENV", "development")
    demo = client.post("/api/v1/auth/dev-demo/aarav.cse")
    assert demo.status_code == 200
    assert demo.json()["access_token"]
    assert client.post("/api/v1/auth/dev-demo/non-demo-handle").status_code == 404

    monkeypatch.setattr(settings, "APP_ENV", "production")
    assert client.post("/api/v1/auth/dev-demo/aarav.cse").status_code == 404
    assert client.get("/api/v1/auth/dev-outbox").status_code == 404
    assert client.post("/api/v1/auth/login", json={
        "email": "aarav.cse@demo.afterclass.example",
        "password": DEMO_PASSWORD,
    }).status_code == 401

    legacy = "aarav.cse@srmist.edu.in"
    sessions = app.dependency_overrides[get_db]()
    try:
        db = next(sessions)
        db.query(User).filter_by(email="aarav.cse@demo.afterclass.example").one().email = legacy
        db.commit()
    finally:
        sessions.close()
    assert client.post("/api/v1/auth/login", json={"email": legacy, "password": DEMO_PASSWORD}).status_code == 401
    monkeypatch.setattr(settings, "APP_ENV", "development")
    assert client.post("/api/v1/auth/dev-demo/aarav.cse").status_code == 200



def test_onboarding_progress_session_and_discovery_gate(client: TestClient):
    email = "onboarding.test@srmist.edu.in"
    register = client.post("/api/v1/auth/register", json={
        "email": email,
        "password": "SampleOnly2026",
        "display_name": "Draft Student",
        "handle": "onboarding.test",
        "campus_slug": "srm-ktr",
        "birth_date": "2004-05-01",
        "age_confirmed_18_plus": True,
        "department": "Design",
    })
    assert register.status_code == 201
    code = client.get("/api/v1/auth/dev-outbox", params={"email": email}).json()[0]["code"]
    verified = client.post("/api/v1/auth/verify", json={"email": email, "code": code})
    assert verified.status_code == 200
    token = verified.json()["access_token"]
    assert "HttpOnly" in verified.headers["set-cookie"]
    assert "SameSite=strict" in verified.headers["set-cookie"]
    from app.security.jwt import decode_token
    restored_session = client.get("/api/v1/auth/session").json()
    assert restored_session["access_token"] and restored_session["refresh_token"]
    assert decode_token(restored_session["access_token"])["sid"] == decode_token(token)["sid"]
    assert client.get("/api/v1/profile/me", headers={
        "Authorization": f"Bearer {restored_session['access_token']}"}).status_code == 200
    assert client.get("/api/v1/profile/me").status_code == 401
    headers = {"Authorization": f"Bearer {token}"}

    def save(step, **fields):
        return client.put("/api/v1/profile/onboarding", headers=headers, json={"step": step, **fields})

    profile = client.get("/api/v1/profile/onboarding", headers=headers)
    assert profile.headers["Cache-Control"] == "no-store"
    assert profile.json()["birth_date"] == "2004-05-01"
    user_id = profile.json()["user_id"]
    assert profile.json()["step"] == 1
    assert save(7).status_code == 409
    assert save(1).status_code == 400
    assert client.put("/api/v1/profile/me", headers=headers, json={"onboarding_completed": True}).status_code == 400
    assert client.get("/api/v1/discovery/feed", headers=headers).json() == []

    other = _login(client, "ananya.ece@demo.afterclass.example")
    assert client.get(f"/api/v1/profile/card/{user_id}", headers=other).status_code == 404
    assert client.post("/api/v1/discovery/swipe", headers=other, json={
        "target_user_id": user_id, "action": "like",
    }).status_code == 404
    assert user_id not in {card["user_id"] for card in client.get("/api/v1/discovery/feed?limit=50", headers=other).json()}

    assert save(1, adult_acknowledged=True).json()["step"] == 2
    assert save(2, display_name=" ", department="Design").status_code == 422
    assert save(2, display_name="  ", department="Design").status_code == 400
    assert save(2, display_name="Ready Student").json()["step"] == 3
    assert save(3, min_age=25, max_age=22).status_code == 400
    assert save(3, min_age=21, max_age=24, advance=False).json()["step"] == 3
    progress = client.get("/api/v1/profile/onboarding", headers=headers).json()
    assert (progress["min_age"], progress["max_age"]) == (21, 24)
    assert save(3).json()["step"] == 4
    assert client.put("/api/v1/profile/photos/order", headers=headers, json={"photo_ids": ["not-owned"]}).status_code == 409
    assert save(4).json()["step"] == 5
    assert save(5, bio="", prompts=[], interests=[]).json()["step"] == 6
    assert save(6, show_department=False, hide_graduation_year=True).json()["step"] == 7
    assert save(7).json()["onboarding_completed"] is True

    own_cards = client.get("/api/v1/discovery/feed", headers=headers).json()
    assert own_cards and all(21 <= card["age"] <= 24 for card in own_cards)
    candidates = client.get("/api/v1/discovery/feed?limit=50", headers=other).json()
    discovered = next(card for card in candidates if card["user_id"] == user_id)
    assert discovered["display_name"] == "Ready Student"
    assert discovered["department"] is None and discovered["graduation_year"] is None
    assert "birth_date" not in discovered

    fresh = _login(client, email, "SampleOnly2026")
    refreshed = client.get("/api/v1/auth/session").json()
    assert decode_token(refreshed["access_token"])["sid"] == decode_token(fresh["Authorization"].split(" ")[1])["sid"]
    assert client.post("/api/v1/auth/logout").status_code == 200
    assert client.get("/api/v1/auth/session").json()["access_token"] is None
    assert client.get("/api/v1/profile/me", headers=fresh).status_code == 401



def test_demo_seed_portraits_diversity_and_discovery_filters(client: TestClient):
    import hashlib
    from pathlib import Path
    from app.matching.engine import compute_compatibility
    from app.models import Profile
    from app.services.media import media_service

    session = app.dependency_overrides[get_db]()
    db = next(session)
    try:
        profiles = db.query(Profile).all()
        assert len(profiles) == 34
        assert len({profile.handle for profile in profiles}) == 34
        assert len({profile.department for profile in profiles}) >= 8
        assert len({profile.graduation_year for profile in profiles}) >= 4
        assert len({interest for profile in profiles for interest in profile.interests_json}) >= 30
        assert {profile.intent for profile in profiles} == {"dating", "friends", "activity_partner", "open_to_anything"}
        axes = ("social_energy", "spontaneity", "night_owl", "deep_talk", "adventure")
        assert all(len({profile.personality_json[axis] for profile in profiles}) >= 3 for axis in axes)
        hashes = set()
        for profile in profiles:
            assert profile.user.campus.slug == "srm-ktr"
            assert profile.user.is_verified and profile.user.age_verified_18_plus
            assert profile.onboarding_completed
            assert len(profile.photos_json) == 1
            photo = profile.photos_json[0]
            assert photo["id"].startswith("demo_")
            path = media_service.upload_dir / Path(photo["url"]).name
            assert photo["thumb_url"] == photo["url"]
            with Image.open(path) as image:
                assert image.format == "PNG" and image.width >= 300 and image.height >= 300
                image.verify()
            hashes.add(hashlib.sha256(path.read_bytes()).digest())
        assert len(hashes) == len(profiles)
        viewer = next(profile for profile in profiles if profile.handle == "rohan.ai")
        scores = [compute_compatibility(viewer, profile) for profile in profiles if profile is not viewer]
        assert len({score for score, _ in scores}) >= 12
        assert all(0 <= score <= 99 and reasons for score, reasons in scores)
        assert scores == [compute_compatibility(viewer, profile) for profile in profiles if profile is not viewer]
        excluded = profiles[-3:]
        excluded[0].onboarding_completed = False
        excluded[1].is_paused = True
        excluded[2].is_incognito = True
        excluded_handles = {profile.display_name for profile in excluded} | {"Tara Krishnan"}
        blocked = next(profile for profile in profiles if profile.handle == "meera.arch")
        blocked_id, blocked_handle = blocked.user_id, blocked.display_name
        db.commit()
    finally:
        session.close()

    headers = _login(client, "rohan.ai@demo.afterclass.example")
    assert client.post(f"/api/v1/safety/block/{blocked_id}", headers=headers).status_code == 201
    feed = client.get("/api/v1/discovery/feed", headers=headers, params={"limit": 50}).json()
    assert feed and not ({card["display_name"] for card in feed} & (excluded_handles | {blocked_handle}))
    lookup = "/api/v1/profile/card"
    hidden = client.get(f"{lookup}/{blocked_id}", headers=headers)
    absent = client.get(f"{lookup}/99999999", headers=headers)
    assert hidden.status_code == absent.status_code == 404 and hidden.json() == absent.json()
    for mode in ("friends", "activity_partner"):
        cards = client.get("/api/v1/discovery/feed", headers=headers, params={"intent": mode, "limit": 50}).json()
        assert cards and all(card["intent"] in {mode, "open_to_anything"} for card in cards)
    narrow = client.get("/api/v1/discovery/feed", headers=headers, params={"min_age": 21, "max_age": 23}).json()
    assert narrow and all(21 <= card["age"] <= 23 for card in narrow)


def test_secret_crush_private_slot_validation_and_ownership(client: TestClient):
    endpoint = "/api/v1/secret-crush"
    assert client.get(endpoint).status_code == 401
    assert client.post(endpoint, json={"display_name": "Ananya Iyer"}).status_code == 401
    assert client.delete(f"{endpoint}/1").status_code == 401

    aarav = _login(client, "aarav.cse@demo.afterclass.example")
    rohan = _login(client, "rohan.ai@demo.afterclass.example")
    assert client.get(f"{endpoint}/suggestions", headers=aarav).status_code == 404
    assert client.post(endpoint, headers=aarav, json={"display_name": " Aarav Sharma "}).status_code == 400

    def add(handle):
        return client.post(endpoint, headers=aarav, json={"display_name": handle})

    known = add(" Meera Nair ")
    unknown = add("fictional.unknown")
    for response in (known, unknown):
        assert response.status_code == 201
        assert response.headers["Cache-Control"] == "no-store"
        data = response.json()
        assert data == {
            "id": data["id"], "display_name": data["display_name"], "created_at": data["created_at"],
            "is_revealed": False, "revealed_at": None, "matched_user": None, "match_id": None, "new_reveal": False,
        }
    assert known.json()["display_name"] == "Meera Nair"
    assert add("MEERA NAIR").status_code == 409
    assert client.get(endpoint, headers=rohan).json() == []
    assert client.delete(f'{endpoint}/{known.json()["id"]}', headers=rohan).status_code == 404
    for handle in ("private.3", "private.4", "private.5"):
        assert add(handle).status_code == 201
    assert add("private.6").status_code == 400
    assert client.delete(f'{endpoint}/{known.json()["id"]}', headers=aarav).status_code == 204
    assert add("private.6").status_code == 201
    for _ in range(24):
        response = add("private.6")
        if response.status_code == 429:
            break
    assert response.status_code == 429


def test_secret_crush_eligibility_and_notification_deduplication(client: TestClient):
    from app.models import Campus, Profile, User

    endpoint = "/api/v1/secret-crush"
    aarav = _login(client, "aarav.cse@demo.afterclass.example")
    ananya = _login(client, "ananya.ece@demo.afterclass.example")
    assert client.get(endpoint, headers=aarav).json() == []
    owned = client.get(endpoint, headers=ananya).json()[0]
    assert owned["display_name"] == "Private entry" and owned["match_id"] is None
    actor = client.get("/api/v1/profile/me", headers=aarav).json()
    target = client.get("/api/v1/profile/me", headers=ananya).json()
    assert client.post(f'/api/v1/safety/block/{target["user_id"]}', headers=aarav).status_code == 201

    def add():
        result = client.post(endpoint, headers=aarav, json={"display_name": "Ananya Iyer"})
        assert result.status_code == 201, result.text
        return result.json()

    def delete(entry):
        assert client.delete(f'{endpoint}/{entry["id"]}', headers=aarav).status_code == 204

    blocked = add()
    assert not blocked["is_revealed"] and blocked["matched_user"] is None
    delete(blocked)
    assert client.delete(f'/api/v1/safety/block/{target["user_id"]}', headers=aarav).status_code == 204

    session = app.dependency_overrides[get_db]()
    db = next(session)
    try:
        other = db.get(User, target["user_id"])
        original_campus = other.campus_id
        other.campus_id = db.query(Campus).filter_by(slug="iitm").one().id
        db.commit()
        cross_campus = add()
        assert not cross_campus["is_revealed"]
        delete(cross_campus)
        other.campus_id = original_campus
        db.commit()
        profile = db.query(Profile).filter_by(user_id=other.id).one()
        for field, value in (
            ("secret_crush_opt_in", False), ("is_paused", True), ("is_incognito", True),
            ("onboarding_completed", False),
        ):
            previous = getattr(profile, field)
            setattr(profile, field, value)
            db.commit()
            entry = add()
            assert not entry["is_revealed"] and entry["match_id"] is None
            delete(entry)
            setattr(profile, field, previous)
            db.commit()
    finally:
        session.close()

    assert client.put("/api/v1/profile/me", headers=aarav, json={"secret_crush_opt_in": False}).status_code == 200
    assert client.post(endpoint, headers=aarav, json={"display_name": "Ananya Iyer"}).status_code == 403
    assert client.put("/api/v1/profile/me", headers=aarav, json={"secret_crush_opt_in": True}).status_code == 200
    entry = add()
    assert entry["new_reveal"] and entry["is_revealed"]
    assert set(entry["matched_user"]) == {"display_name", "photo_url"}
    for headers in (aarav, ananya):
        saved = client.get(endpoint, headers=headers).json()[0]
        assert saved["match_id"] == entry["match_id"] and not saved["new_reveal"]
    delete(entry)
    repeated = add()
    assert repeated["is_revealed"] and not repeated["new_reveal"]
    assert repeated["match_id"] == entry["match_id"]
    notifications = client.get("/api/v1/notifications", headers=ananya).json()
    assert sum(item["type"] == "secret_crush" and item["link"] == f'/chat/{entry["match_id"]}' for item in notifications) == 1
    assert client.post(f'/api/v1/safety/block/{actor["user_id"]}', headers=ananya).status_code == 201
    assert not client.get("/api/v1/notifications/indicators", headers=ananya).json()["secret-crush"]
    assert not any(row["type"] == "secret_crush" for row in client.get("/api/v1/notifications", headers=ananya).json())
    assert client.get(endpoint, headers=aarav).json()[0]["matched_user"] is None
    assert client.delete("/api/v1/profile/me", headers=ananya).status_code == 204
    orphan = client.get(endpoint, headers=aarav).json()[0]
    assert not orphan["is_revealed"] and orphan["matched_user"] is None and orphan["match_id"] is None


def test_likes_read_accept_pass_and_notifications(client: TestClient):
    aarav = _login(client, "aarav.cse@demo.afterclass.example")
    ananya = _login(client, "ananya.ece@demo.afterclass.example")
    tara = _login(client, "tara.design@demo.afterclass.example")
    rohan = _login(client, "rohan.ai@demo.afterclass.example")
    endpoint = "/api/v1/discovery"

    def cards(category, headers):
        response = client.get(f"{endpoint}/likes-{category}", headers=headers)
        assert response.status_code == 200
        return {card["display_name"]: card for card in response.json()}

    def respond(card, action):
        return client.post(f"{endpoint}/swipe", headers=aarav, json={
            "target_user_id": card["user_id"], "action": action, "require_incoming": True,
        })

    assert client.get(f"{endpoint}/likes-received").status_code == 401
    received = cards("received", aarav)
    note, photo = received["Ananya Iyer"], received["Tara Krishnan"]
    assert note["unread"] and note["interaction_kind"] == "super_note" and note["liked_you_note"]
    assert note["liked_item_type"] == "prompt"
    assert photo["unread"] and photo["liked_item_type"] == "photo"
    assert cards("received", rohan) == {}
    assert "Aarav Sharma" in cards("sent", tara)

    seen = f"{endpoint}/likes-received/{note['user_id']}/seen"
    assert client.post(seen, headers=rohan).status_code == 204
    assert cards("received", aarav)["Ananya Iyer"]["unread"]
    assert client.post(seen, headers=aarav).status_code == 204
    assert not cards("received", aarav)["Ananya Iyer"]["unread"]

    assert respond(photo, "pass").json()["matched"] is False
    assert "Tara Krishnan" not in cards("received", aarav)
    assert "Aarav Sharma" in cards("sent", tara)

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: respond(note, "like"), range(2)))
    assert all(response.is_success for response in responses)
    results = [response.json() for response in responses]
    assert sum(entry["new_match"] for entry in results) == 1
    assert all(entry["matched"] for entry in results)
    result = next(entry for entry in results if entry["new_match"])
    assert len({entry["match_id"] for entry in results}) == 1
    match_id = result["match_id"]
    retry = respond(note, "like").json()
    assert retry["matched"] and not retry["new_match"] and retry["match_id"] == match_id
    assert "Ananya Iyer" not in cards("received", aarav)
    assert "Aarav Sharma" not in cards("sent", ananya)
    match_card = cards("matched", aarav)["Ananya Iyer"]
    assert match_card["match_id"] == match_id and match_card["liked_you_note"] == note["liked_you_note"]
    chat = f"/api/v1/matches/{match_id}/messages"
    initial = client.get(chat, headers=aarav).json()
    assert len(initial) == 1
    assert initial[0]["content"] == note["liked_you_note"]
    assert initial[0]["sender_id"] == client.get("/api/v1/profile/me", headers=ananya).json()["user_id"]
    assert initial[0]["profile_context"] == {
        "kind": "prompt", "label": "My ideal AfterClass evening on campus", "image_url": None, "unavailable": False,
    }
    assert client.get(chat, headers=rohan).status_code == 404
    assert client.delete(f"{endpoint}/likes-sent/{note['user_id']}", headers=aarav).status_code == 409
    notifications = client.get("/api/v1/notifications", headers=ananya).json()
    new_match = [row for row in notifications if row["link"] == f"/chat/{match_id}"]
    assert len(new_match) == 1 and "Aarav" not in new_match[0]["body"]

    assert client.post(f"/api/v1/safety/block/{note['user_id']}", headers=aarav).status_code == 201
    assert "ananya.ece" not in cards("matched", aarav)
    assert client.get(chat, headers=aarav).status_code == 404


def test_like_item_validation_compliments_withdraw_and_deleted_accounts(client: TestClient):
    rohan = _login(client, "rohan.ai@demo.afterclass.example")
    kabir = _login(client, "kabir.biotech@demo.afterclass.example")
    tara = _login(client, "tara.design@demo.afterclass.example")
    endpoint = "/api/v1/discovery"
    recipient = client.get("/api/v1/profile/me", headers=kabir).json()
    rohan_id = client.get("/api/v1/profile/me", headers=rohan).json()["user_id"]
    tara_id = client.get("/api/v1/profile/me", headers=tara).json()["user_id"]

    def send(target, headers=rohan, **fields):
        return client.post(f"{endpoint}/swipe", headers=headers, json={
            "target_user_id": target, "action": "like", **fields,
        })

    for kind in ("photo", "prompt"):
        assert send(recipient["user_id"], liked_item_type=kind, liked_item_ref="unrelated").status_code == 422
        assert send(recipient["user_id"], liked_item_type=kind).status_code == 422
    assert send(tara_id).status_code == 404
    public_profile = client.get(f"/api/v1/profile/card/{recipient['user_id']}", headers=rohan).json()
    assert "interested_in" not in public_profile and "secret_crush_opt_in" not in public_profile
    assert client.get(f"/api/v1/profile/card/{tara_id}", headers=rohan).status_code == 404

    photo = recipient["photos"][0]["id"]
    assert send(recipient["user_id"], liked_item_type="photo", liked_item_ref=photo, note="Great photo!").is_success
    incoming = client.get(f"{endpoint}/likes-received", headers=kabir).json()
    assert incoming[0]["liked_item_ref"] == photo and incoming[0]["liked_you_note"] == "Great photo!"
    assert incoming[0]["interaction_kind"] == "like"
    assert client.delete(f"{endpoint}/likes-sent/{recipient['user_id']}", headers=tara).status_code == 204
    assert client.get(f"{endpoint}/likes-received", headers=kabir).json() == incoming
    assert client.delete(f"{endpoint}/likes-sent/{recipient['user_id']}", headers=rohan).status_code == 204
    assert client.get(f"{endpoint}/likes-received", headers=kabir).json() == []
    assert send(rohan_id, headers=kabir, require_incoming=True).status_code == 409

    prompt = recipient["prompts"][0]["question"]
    for _ in range(2):
        assert send(recipient["user_id"], action="super_note", note="Great answer!",
                    liked_item_type="prompt", liked_item_ref=prompt).is_success
    assert client.get(f"{endpoint}/likes-sent", headers=rohan).json()[0]["liked_item_ref"] == prompt
    notifications = client.get("/api/v1/notifications", headers=kabir).json()
    notes = [row for row in notifications if row["title"] == "New campus note"]
    assert len(notes) == 1 and "Great answer" not in notes[0]["body"]
    assert client.delete("/api/v1/profile/me", headers=kabir).status_code == 204
    assert client.get(f"{endpoint}/likes-sent", headers=rohan).json() == []
    assert send(recipient["user_id"]).status_code == 404


def test_photo_compliment_moves_into_chat_and_context_revokes_when_photo_is_removed(client: TestClient):
    nonce = uuid4().hex[:10]

    def fresh_student(role: str, gender: str, interested_in: str) -> dict[str, str]:
        handle = f"mobile.{role}.{nonce}"
        email = f"{handle}@srmist.edu.in"
        response = client.post("/api/v1/auth/register", json={
            "email": email, "password": "Synthetic-test-password-2026", "display_name": f"Mobile {role.title()}",
            "campus_slug": "srm-ktr", "birth_date": "2002-04-12",
            "age_confirmed_18_plus": True, "gender": gender,
        })
        assert response.status_code == 201
        code = client.get("/api/v1/auth/dev-outbox", params={"email": email}).json()[0]["code"]
        verified = client.post("/api/v1/auth/verify", json={"email": email, "code": code})
        assert verified.status_code == 200
        headers = {"Authorization": f"Bearer {verified.json()['access_token']}"}
        for step, fields in (
            (1, {"adult_acknowledged": True}),
            (2, {"display_name": f"Mobile {role.title()}", "department": f"Synthetic {role.title()}",
                 "graduation_year": 2027, "gender": gender}),
            (3, {"interested_in": [interested_in], "intent": "dating"}),
            (4, {}), (5, {"bio": "A fictional account used only by an isolated automated test."}),
            (6, {}), (7, {}),
        ):
            saved = client.put("/api/v1/profile/onboarding", headers=headers,
                               json={"step": step, "advance": True, **fields})
            assert saved.status_code == 200, saved.text
        return headers

    sender = fresh_student("sender", "woman", "man")
    owner = fresh_student("owner", "man", "woman")
    sender_id = client.get("/api/v1/profile/me", headers=sender).json()["user_id"]
    image = io.BytesIO()
    Image.new("RGB", (640, 800), color=(170, 120, 130)).save(image, format="PNG")
    uploaded = client.post("/api/v1/profile/photos", headers=owner,
                           files={"file": ("fictional-test.png", image.getvalue(), "image/png")})
    assert uploaded.status_code == 200
    owned = uploaded.json()
    photo = owned["photos"][0]
    first = client.post("/api/v1/discovery/swipe", headers=sender, json={
        "target_user_id": owned["user_id"], "action": "like", "note": "That campus photo made me smile.",
        "liked_item_type": "photo", "liked_item_ref": photo["id"],
    })
    assert first.status_code == 200
    assert client.get("/api/v1/matches").status_code == 401
    reciprocal = client.post("/api/v1/discovery/swipe", headers=owner, json={
        "target_user_id": sender_id, "action": "like",
    })
    assert reciprocal.status_code == 200 and reciprocal.json()["new_match"]
    match_id = reciprocal.json()["match_id"]
    chat_path = f"/api/v1/matches/{match_id}/messages"
    sent = client.get(chat_path, headers=sender).json()
    assert len(sent) == 1 and sent[0]["content"] == "That campus photo made me smile."
    assert sent[0]["profile_context"] == {
        "kind": "photo", "label": "Photo they liked", "image_url": photo["thumb_url"], "unavailable": False,
    }
    received = client.get(chat_path, headers=owner).json()
    assert received[0]["sender_id"] == sender_id
    assert received[0]["content"] == sent[0]["content"]
    removed = client.delete(f"/api/v1/profile/photos/{photo['id']}", headers=owner)
    assert removed.status_code == 200
    after_removal = client.get(chat_path, headers=sender).json()[0]
    assert after_removal["content"] == sent[0]["content"]
    assert after_removal["profile_context"] == {
        "kind": "photo", "label": "Profile content unavailable", "image_url": None, "unavailable": True,
    }


def test_browser_refresh_cookie_recovers_access_and_logout_revokes_session(client: TestClient):
    login = client.post("/api/v1/auth/login", json={
        "email": "rohan.ai@demo.afterclass.example", "password": DEMO_PASSWORD,
    })
    assert login.status_code == 200
    access = login.json()["access_token"]
    assert "afterclass_session" in client.cookies and "afterclass_refresh" in client.cookies
    client.cookies.set("afterclass_session", "expired-access-token", path="/api/v1/auth")
    restored = client.get("/api/v1/auth/session")
    assert restored.status_code == 200 and restored.json()["access_token"]
    recovered_access = restored.json()["access_token"]
    assert client.get("/api/v1/profile/me", headers={"Authorization": f"Bearer {recovered_access}"}).status_code == 200
    assert client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {recovered_access}"}).status_code == 200
    assert client.get("/api/v1/auth/session").json()["access_token"] is None
    assert client.get("/api/v1/profile/me", headers={"Authorization": f"Bearer {recovered_access}"}).status_code == 401


def test_likes_exclude_ineligible_campus_and_profiles(client: TestClient):
    from app.models import Campus, Profile
    aarav = _login(client, "aarav.cse@demo.afterclass.example")
    ananya = _login(client, "ananya.ece@demo.afterclass.example")
    endpoint = "/api/v1/discovery"
    dependency = app.dependency_overrides[get_db]()
    db = next(dependency)
    profile = db.query(Profile).filter_by(handle="ananya.ece").one()
    campus = db.query(Campus).filter(Campus.id != profile.user.campus_id).first()
    assert campus is not None
    original_campus = profile.user.campus_id

    def assert_hidden():
        assert all(card["display_name"] != "Ananya Iyer" for card in
                   client.get(f"{endpoint}/likes-received", headers=aarav).json())
        assert client.get(f"/api/v1/profile/card/{profile.user_id}", headers=aarav).status_code == 404
        assert client.post(f"{endpoint}/swipe", headers=aarav, json={
            "target_user_id": profile.user_id, "action": "like", "require_incoming": True,
        }).status_code == 404

    try:
        profile.user.campus_id = campus.id
        db.commit()
        assert_hidden()
        assert client.get(f"{endpoint}/likes-sent", headers=ananya).json() == []
        profile.user.campus_id = original_campus
        profile.is_paused = True
        db.commit()
        assert_hidden()
        profile.is_paused = False
        profile.onboarding_completed = False
        db.commit()
        assert_hidden()
    finally:
        dependency.close()


def test_chat_idempotent_sends_pagination_receipts_and_blocking(client: TestClient):
    from uuid import uuid4

    aarav = _login(client, "aarav.cse@demo.afterclass.example")
    meera = _login(client, "meera.arch@demo.afterclass.example")
    outsider = _login(client, "rohan.ai@demo.afterclass.example")
    matches = "/api/v1/matches"
    match = next(row for row in client.get(matches, headers=aarav).json()
                 if row["other_user"]["display_name"] == "Meera Nair")
    thread = f"{matches}/{match['id']}"
    messages = f"{thread}/messages"
    body = {"content": "One message, even after a network retry.", "client_id": str(uuid4())}
    with ThreadPoolExecutor(max_workers=2) as pool:
        replies = list(pool.map(lambda _: client.post(messages, headers=aarav, json=body), range(2)))
    assert all(response.status_code == 201 for response in replies)
    first, second = [response.json() for response in replies]
    assert first["id"] == second["id"]
    assert client.post(messages, headers=aarav, json={**body, "content": "Different"}).status_code == 409
    assert client.post(messages, headers=aarav, json={"content": " "}).status_code == 400
    assert client.post(messages, headers=aarav, json={"content": "A" * 2001}).status_code == 422
    assert client.get(messages, headers=outsider).status_code == 404
    assert client.post(f"{thread}/read/{first['id']}", headers=outsider).status_code == 404
    assert client.post(f"{thread}/read/{first['id'] + 1000}", headers=meera).status_code == 404

    page = client.get(messages, headers=meera, params={"limit": 1}).json()
    assert len(page) == 1 and page[0]["id"] == first["id"] and page[0]["client_id"] is None
    prior = client.get(messages, headers=meera, params={"limit": 2, "before_id": first["id"]}).json()
    assert len(prior) == 2 and prior[0]["id"] < prior[1]["id"] < first["id"]
    row = next(row for row in client.get(matches, headers=meera).json() if row["id"] == match["id"])
    assert row["unread_count"] == 1
    assert client.put("/api/v1/profile/me", headers=meera, json={"show_read_receipts": False}).is_success
    assert client.post(f"{thread}/read/{first['id']}", headers=meera).status_code == 204
    row = next(row for row in client.get(matches, headers=meera).json() if row["id"] == match["id"])
    assert row["unread_count"] == 0
    assert client.get(messages, headers=aarav, params={"limit": 1}).json()[0]["is_read"] is False
    assert client.put("/api/v1/profile/me", headers=meera, json={"show_read_receipts": True}).is_success
    assert client.get(messages, headers=aarav, params={"limit": 1}).json()[0]["is_read"] is False
    visible = client.post(messages, headers=aarav, json={"content": "Share this receipt"}).json()
    assert client.post(f"{thread}/read/{visible['id']}", headers=meera).status_code == 204
    assert client.get(messages, headers=aarav, params={"limit": 1}).json()[0]["is_read"] is True
    notices = [notice for notice in client.get("/api/v1/notifications", headers=meera).json()
               if notice["title"] == "New AfterClass message" and notice["link"] == f"/chat/{match['id']}"]
    assert len(notices) == 2 and all(notice["body"] == "Open Chats to read it." for notice in notices)

    for i in range(28):
        assert client.post(messages, headers=aarav, json={"content": f"Message {i}"}).status_code == 201
    assert client.post(messages, headers=aarav, json={"content": "Over the limit"}).status_code == 429
    assert client.post(messages, headers=aarav, json=body).status_code == 201
    assert client.post(f"/api/v1/safety/block/{match['other_user']['user_id']}", headers=aarav).status_code == 201
    assert client.get(messages, headers=meera).status_code == 404
    assert client.post(messages, headers=meera, json={"content": "Blocked"}).status_code == 404


def test_websocket_cookie_origin_logout_and_authorized_typing(client: TestClient):
    from fastapi import WebSocketDisconnect
    from app.security.jwt import create_access_token

    endpoint = "/api/v1/auth/ws"
    origin = "http://localhost:5173"
    aarav = _login(client, "aarav.cse@demo.afterclass.example")
    meera = _login(client, "meera.arch@demo.afterclass.example")
    rohan = _login(client, "rohan.ai@demo.afterclass.example")
    match = next(row for row in client.get("/api/v1/matches", headers=aarav).json()
                 if row["other_user"]["display_name"] == "Meera Nair")

    def headers(auth, request_origin=origin):
        return {"origin": request_origin, "cookie": f"afterclass_session={auth['Authorization'].split()[1]}"}

    assert "HttpOnly" in client.post("/api/v1/auth/login", json={
        "email": "aarav.cse@demo.afterclass.example", "password": DEMO_PASSWORD,
    }).headers["set-cookie"]
    for path, request_headers in [
        (endpoint, headers(aarav, "https://untrusted.example")),
        (endpoint, {"cookie": headers(aarav)["cookie"]}),
        (f"{endpoint}?obsolete=1", headers(aarav)),
        (endpoint, {"origin": origin, "cookie": "afterclass_session=invalid"}),
        (endpoint, headers({"Authorization": f"Bearer {create_access_token(match['other_user']['user_id'], {'exp': 1})}"})),
    ]:
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect(path, headers=request_headers):
                pytest.fail("Invalid WebSocket handshake accepted")

    with client.websocket_connect(endpoint, headers=headers(meera)) as recipient:
        with client.websocket_connect(endpoint, headers=headers(rohan)) as unauthorized:
            unauthorized.send_json({"type": "typing", "match_id": match["id"], "to_user_id": match["other_user"]["user_id"]})
            unauthorized.send_json({"type": "ping"})
            assert unauthorized.receive_json() == {"type": "pong"}
        with client.websocket_connect(endpoint, headers=headers(aarav)) as sender:
            sender.send_json({"type": "typing", "match_id": match["id"]})
            assert recipient.receive_json() == {"type": "typing", "payload": {"match_id": match["id"]}}
            client.cookies.clear()
            assert client.post("/api/v1/auth/logout", headers=aarav).is_success
            with pytest.raises(WebSocketDisconnect) as closed:
                sender.receive_json()
            assert closed.value.code == 4401
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect(endpoint, headers=headers(aarav)):
                pytest.fail("Revoked WebSocket handshake accepted")


def test_password_reset_invalidates_browser_socket_and_refresh(client: TestClient):
    email = "rohan.ai@demo.afterclass.example"
    login = client.post("/api/v1/auth/login", json={"email": email, "password": DEMO_PASSWORD})
    credentials = login.json()
    assert client.post("/api/v1/auth/forgot-password", json={"email": email}).is_success
    code = client.get("/api/v1/auth/dev-outbox", params={"email": email}).json()[0]["code"]
    with client.websocket_connect("/api/v1/auth/ws", headers={"origin": "http://localhost:5173"}) as socket:
        assert client.post("/api/v1/auth/reset-password", json={
            "email": email, "code": code, "new_password": "A-new-passphrase-2026",
        }).is_success
        from fastapi import WebSocketDisconnect
        with pytest.raises(WebSocketDisconnect) as closed:
            socket.receive_json()
        assert closed.value.code == 4401
    assert client.get("/api/v1/auth/session").json()["access_token"] is None
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": credentials["refresh_token"]}).status_code == 401


def test_blind_match_anonymity_withdraw_mutual_reveal_and_retry(client: TestClient):
    from uuid import uuid4

    a = _login(client, "aarav.cse@demo.afterclass.example")
    b = _login(client, "diya.mba@demo.afterclass.example")
    outsider = _login(client, "rohan.ai@demo.afterclass.example")
    path = "/api/v1/blind-match"

    def status(headers):
        return client.get(f"{path}/status", headers=headers).json()

    assert client.post(f"{path}/join", headers=a).status_code == 403
    for student in (a, b):
        assert client.put(f"{path}/preference", headers=student, json={"enabled": True}).is_success
    assert client.post(f"{path}/join", headers=a).json() == {"status": "waiting"}
    assert status(a)["session"] is None and status(a)["waiting"]
    assert status(b)["session"] is None and not status(b)["waiting"]
    assert client.delete(f"{path}/queue", headers=a).status_code == 204
    assert not status(a)["waiting"]
    assert client.post(f"{path}/join", headers=a).status_code == 201
    session = client.post(f"{path}/join", headers=b).json()
    assert session["status"] == "active"
    assert session["other_alias"] == status(a)["session"]["my_alias"]
    assert session["match_id"] is None and session["revealed_user"] is None
    assert not ({"user_id", "handle", "photos", "email", "score"} & set(session))
    assert client.post(f"{path}/join", headers=b).json()["id"] == session["id"]
    url = f"{path}/{session['id']}"
    assert client.get(f"{url}/messages", headers=outsider).status_code == 404
    assert client.post(f"{url}/reveal", headers=outsider).status_code == 404
    assert client.post(f"{url}/block", headers=outsider).status_code == 404

    message = {"content": "Coffee after class?", "client_id": str(uuid4())}
    with ThreadPoolExecutor(max_workers=2) as pool:
        replies = list(pool.map(lambda _: client.post(f"{url}/messages", headers=a, json=message), range(2)))
    assert all(reply.status_code == 201 for reply in replies)
    assert replies[0].json()["id"] == replies[1].json()["id"]
    items = client.get(f"{url}/messages", headers=b).json()
    assert len(items) == 1 and items[0]["content"] == message["content"]
    assert items[0]["client_id"] is None and "sender_id" not in items[0]
    assert all("Diya Menon" != m["other_user"]["display_name"]
               for m in client.get("/api/v1/matches", headers=a).json())
    assert not any("Blind Match" in row["title"] for row in client.get("/api/v1/notifications", headers=b).json())

    first = client.post(f"{url}/reveal", headers=a).json()
    assert first["my_reveal_consent"] and first["revealed_user"] is None
    withdrawal = client.delete(f"{url}/reveal", headers=a).json()
    assert not withdrawal["my_reveal_consent"]
    assert client.post(f"{url}/reveal", headers=b).json()["revealed_user"] is None
    result = client.post(f"{url}/reveal", headers=a).json()
    assert result["revealed_user"]["display_name"] == "Diya Menon"
    match_id = result["match_id"]
    assert status(b)["session"]["match_id"] == match_id
    assert client.post(f"{url}/reveal", headers=a).json()["match_id"] == match_id
    assert client.delete(f"{url}/reveal", headers=b).status_code == 409
    chat = client.get(f"/api/v1/matches/{match_id}/messages", headers=b).json()
    assert [row["content"] for row in chat] == [message["content"]]
    notices = client.get("/api/v1/notifications", headers=b).json()
    assert len([row for row in notices if row["title"] == "Blind Match revealed"]) == 1


def test_blind_match_campus_report_block_and_opt_out(client: TestClient):
    from app.models import Campus, Profile, Report
    a = _login(client, "aarav.cse@demo.afterclass.example")
    b = _login(client, "diya.mba@demo.afterclass.example")
    path = "/api/v1/blind-match"
    for student in (a, b):
        assert client.put(f"{path}/preference", headers=student, json={"enabled": True}).is_success
    dependency = app.dependency_overrides[get_db]()
    db = next(dependency)
    try:
        user = db.query(Profile).filter_by(handle="diya.mba").one().user
        original = user.campus_id
        user.campus_id = db.query(Campus).filter(Campus.id != original).first().id
        db.commit()
        for student in (a, b):
            assert client.post(f"{path}/join", headers=student).json() == {"status": "waiting"}
        user.campus_id = original
        db.commit()
        assert client.put(f"{path}/preference", headers=b, json={"enabled": False}).is_success
        assert not client.get(f"{path}/status", headers=b).json()["waiting"]
        assert client.post(f"{path}/join", headers=b).status_code == 403
        assert client.put(f"{path}/preference", headers=b, json={"enabled": True}).is_success
        session = client.post(f"{path}/join", headers=b).json()
        url = f"{path}/{session['id']}"
        assert client.post(f"{url}/report", headers=a, json={"category": "other", "details": "Test report"}).status_code == 204
        assert db.query(Report).filter_by(reported_user_id=user.id).count() == 1
        assert client.post(f"{url}/block", headers=a).status_code == 204
        assert client.get("/api/v1/safety/blocks", headers=a).json() == []
        assert client.get(f"{url}/messages", headers=b).status_code == 404
        assert client.post(f"{url}/reveal", headers=b).status_code == 404
        for student in (a, b):
            assert client.post(f"{path}/join", headers=student).json() == {"status": "waiting"}
    finally:
        dependency.close()


def test_blind_match_respects_profile_privacy_changes(client: TestClient):
    a = _login(client, "aarav.cse@demo.afterclass.example")
    b = _login(client, "diya.mba@demo.afterclass.example")
    path = "/api/v1/blind-match"
    for student in (a, b):
        assert client.put(f"{path}/preference", headers=student, json={"enabled": True}).is_success
    assert client.put("/api/v1/profile/me", headers=b, json={"is_incognito": True}).is_success
    assert client.post(f"{path}/join", headers=b).status_code == 403
    assert client.put("/api/v1/profile/me", headers=b, json={"is_incognito": False}).is_success
    assert client.post(f"{path}/join", headers=a).json() == {"status": "waiting"}
    session = client.post(f"{path}/join", headers=b).json()
    address = f"{path}/{session['id']}/messages"
    assert client.put("/api/v1/profile/me", headers=b, json={"is_paused": True}).is_success
    assert client.get(address, headers=a).status_code == 404
    assert client.put("/api/v1/profile/me", headers=b, json={"is_paused": False}).is_success
    assert client.get(address, headers=b).status_code == 404
    assert client.delete("/api/v1/profile/me", headers=b).status_code == 204
    assert client.get(address, headers=a).status_code == 404


def test_hangout_lifecycle_capacity_privacy_and_host_controls(client: TestClient):
    from app.models import Activity, Campus, Profile
    host = _login(client, "aarav.cse@demo.afterclass.example")
    first = _login(client, "ananya.ece@demo.afterclass.example")
    second = _login(client, "diya.mba@demo.afterclass.example")
    path = "/api/v1/activities"
    plan = {"title": "Weekend sketch club", "description": "Bring a notebook for a sketching session.",
            "category": "creative", "spot": "Java Green", "max_participants": 2,
            "scheduled_for": (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()}
    for invalid in ({"spot": "Private Flat 302"}, {"description": "My email is student@example.com"},
                    {"max_participants": 21}, {"scheduled_for": "2005-01-01T00:00:00+05:30"},
                    {"scheduled_for": "2098-01-01T00:00:00"}):
        assert client.post(path, headers=host, json={**plan, **invalid}).status_code == 422
    added = client.post(path, headers=host, json=plan)
    assert added.status_code == 201, added.text
    event = f"{path}/{added.json()['id']}"
    assert client.put(event, headers=first, json=plan).status_code == 403
    assert client.delete(event, headers=first).status_code == 403
    assert client.post(f"{event}/leave", headers=first).status_code == 404
    public = client.get(path, headers=first, params={"category": "creative"}).json()[0]
    assert public["participants"] == [] and public["participant_count"] == 1
    assert "handle" not in public["creator"]

    def join(headers):
        return client.post(f"{event}/join", headers=headers, json={})

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(join, [first, second]))
    assert sorted(response.status_code for response in results) == [200, 409]
    winner, other = (first, second) if results[0].status_code == 200 else (second, first)
    assert join(winner).json()["participant_count"] == 2
    assert not client.get(path, headers=other, params={"category": "creative"}).json()[0]["participants"]
    winner_id = client.get("/api/v1/profile/me", headers=winner).json()["user_id"]
    assert client.post(f"/api/v1/safety/block/{winner_id}", headers=host).status_code == 201
    hidden_group = client.get(path, headers=host, params={"category": "creative"}).json()[0]
    assert hidden_group["participant_count"] == 2 and len(hidden_group["participants"]) == 1
    assert join(other).status_code == 409
    assert client.delete(f"/api/v1/safety/block/{winner_id}", headers=host).status_code == 204
    edited = client.put(event, headers=host, json={**plan, "title": "Weekend sketch circle", "max_participants": 3})
    assert edited.json()["status"] == "open" and edited.json()["title"] == "Weekend sketch circle"
    assert client.post(f"{event}/leave", headers=winner).json()["participant_count"] == 1
    assert join(other).status_code == 200
    assert client.post(f"{event}/report", headers=other, json={"category": "other", "details": "Test report"}).status_code == 204
    assert client.delete(event, headers=host).status_code == 204
    assert join(winner).status_code == 409
    assert client.put(event, headers=host, json=plan).status_code == 409
    assert client.get(path, headers=other, params={"view": "joined"}).json()[0]["status"] == "cancelled"

    expired = client.post(path, headers=host, json=plan).json()
    second_event = f"{path}/{expired['id']}"
    session = app.dependency_overrides[get_db]()
    db = next(session)
    try:
        db.get(Activity, expired["id"]).scheduled_for = datetime.now(timezone.utc) - timedelta(days=1)
        db.commit()
        assert client.post(f"{second_event}/join", headers=first, json={}).status_code == 409
        assert any(item["status"] == "completed" for item in client.get(path, headers=host, params={"view": "hosted"}).json())
        assert not client.get(path, headers=first, params={"category": "creative"}).json()
        member = db.query(Profile).filter_by(handle="diya.mba").one().user
        host_user = db.query(Profile).filter_by(handle="aarav.cse").one().user
        next_event = client.post(path, headers=host, json=plan).json()["id"]
        assert client.post(f"/api/v1/safety/block/{host_user.id}", headers=first).status_code == 201
        assert client.post(f"{path}/{next_event}/join", headers=first, json={}).status_code == 404
        member.campus_id = db.query(Campus).filter(Campus.id != member.campus_id).first().id
        db.commit()
        assert client.post(f"{path}/{next_event}/join", headers=second, json={}).status_code == 404
    finally:
        session.close()


def test_weekly_pick_stability_eligibility_and_refresh(client: TestClient, monkeypatch):
    from app.api.v1 import discovery
    from app.models import Profile

    headers = _login(client, "aarav.cse@demo.afterclass.example")
    endpoint = "/api/v1/discovery/weekly-pick"
    swipe = "/api/v1/discovery/swipe"
    window = discovery._week_window
    sunday = datetime(2026, 11, 29, 18, 29, 59, tzinfo=timezone.utc)
    clock = [sunday]
    monkeypatch.setattr(discovery, "_week_window", lambda: window(clock[0]))
    start, refresh = window(sunday)
    assert str(start) == "2026-11-23" and refresh.isoformat() == "2026-11-30T00:00:00+05:30"

    def get_pick():
        response = client.get(endpoint, headers=headers)
        assert response.status_code == 200
        return response.json()

    picked = get_pick()
    assert picked["card"] and picked["next_refresh_at"] == refresh.isoformat()
    assert get_pick()["card"]["user_id"] == picked["card"]["user_id"]
    dependency = app.dependency_overrides[get_db]()
    db = next(dependency)
    try:
        old_id = picked["card"]["user_id"]
        profile = db.query(Profile).filter_by(user_id=old_id).one()
        profile.is_paused = True
        db.commit()
        other = get_pick()
        assert other["card"] and other["card"]["user_id"] != old_id
        profile.is_paused = False
        db.commit()
        assert get_pick()["card"]["user_id"] == other["card"]["user_id"]
        choice = {"target_user_id": other["card"]["user_id"], "weekly_period": other["week_start"], "action": "pass"}
        assert client.post(swipe, headers=headers, json=choice).status_code == 200
        assert get_pick()["decision"] == "pass" and get_pick()["card"] is None
        assert client.post("/api/v1/discovery/undo", headers=headers).status_code == 200
        clock[0] += timedelta(seconds=1)
        new = get_pick()
        assert new["week_start"] == "2026-11-30"
        assert new["card"] and new["card"]["user_id"] != choice["target_user_id"]
        assert client.post(swipe, headers=headers, json=choice).status_code == 409
        blocked_id = new["card"]["user_id"]
        assert client.post(f"/api/v1/safety/block/{blocked_id}", headers=headers).status_code == 201
        replacement = get_pick()["card"]
        assert not replacement or replacement["user_id"] != blocked_id
        assert client.put("/api/v1/profile/me", headers=headers, json={"is_paused": True}).is_success
        assert get_pick()["card"] is None
    finally:
        dependency.close()


def test_weekly_pick_uses_existing_mutual_match_path(client: TestClient):
    viewer = _login(client, "aarav.cse@demo.afterclass.example")
    pick = client.get("/api/v1/discovery/weekly-pick", headers=viewer).json()
    assert pick["card"]["display_name"] in ("Ananya Iyer", "Tara Krishnan")
    partner = _login(client, ("ananya.ece" if pick["card"]["display_name"] == "Ananya Iyer" else "tara.design") + "@demo.afterclass.example")
    body = {"target_user_id": pick["card"]["user_id"], "action": "like", "weekly_period": pick["week_start"]}
    swipe = "/api/v1/discovery/swipe"
    first = client.post(swipe, headers=viewer, json=body).json()
    retry = client.post(swipe, headers=viewer, json=body).json()
    assert first["new_match"] and not retry["new_match"] and first["match_id"] == retry["match_id"]
    matches = client.get("/api/v1/matches", headers=viewer).json()
    assert [row["origin"] for row in matches if row["id"] == first["match_id"]] == ["weekly_pick"]
    link = f"/chat/{first['match_id']}"
    assert len([n for n in client.get("/api/v1/notifications", headers=partner).json() if n["link"] == link]) == 1


def _private_image() -> bytes:
    image = Image.new("RGB", (48, 48), "pink")
    metadata = Image.Exif()
    metadata[0x010F] = "private camera"
    metadata[0x8825] = {1: "N", 2: (12.0, 30.0, 0.0)}
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", exif=metadata)
    return buffer.getvalue()


def test_protected_media_rechecks_session_and_visibility(client: TestClient):
    from app.models import Campus, Profile, User

    viewer = _login(client, "ananya.ece@demo.afterclass.example")
    owner = _login(client, "aarav.cse@demo.afterclass.example")
    protected = "/api/v1/profile"
    files = {"file": ("photo.jpg", _private_image(), "image/jpeg")}
    response = client.post(protected + "/photos", headers=owner, files=files)
    assert response.status_code == 200, response.text
    profile = response.json()
    old_photo, new_photo = profile["photos"][0], profile["photos"][-1]
    url = new_photo["url"]
    assert client.get(url).status_code == 200  # Browser cookie, with no bearer header.
    with TestClient(app) as anonymous:
        assert anonymous.get(url).status_code == 401
        assert anonymous.get(old_photo["url"]).status_code == 401
        assert anonymous.get("/uploads/..%2Fafterclass.db").status_code == 404
    assert client.get(url, headers={**viewer, "sec-fetch-site": "cross-site"}).status_code == 404
    for variant in (url, new_photo["thumb_url"], old_photo["url"]):
        image = client.get(variant, headers=viewer)
        assert image.status_code == 200, image.text[:100] if image.status_code != 200 else ""
        assert image.headers["cache-control"] == "private, no-store"
        assert image.headers["cross-origin-resource-policy"] == "same-origin"
    assert not Image.open(io.BytesIO(client.get(url, headers=viewer).content)).getexif()
    assert client.head(url, headers=viewer).status_code == 200
    assert client.get("/uploads/unknown.webp", headers=viewer).status_code == 404

    owner_id = profile["user_id"]
    viewer_id = client.get(protected + "/me", headers=viewer).json()["user_id"]
    for blocker, target_id in ((owner, viewer_id), (viewer, owner_id)):
        block = f"/api/v1/safety/block/{target_id}"
        assert client.post(block, headers=blocker).status_code == 201
        assert client.get(url, headers=viewer).status_code == 404
        assert client.delete(block, headers=blocker).status_code == 204
    for setting in ("is_paused", "is_incognito"):
        assert client.put(protected + "/me", headers=owner, json={setting: True}).is_success
        assert client.get(url, headers=viewer).status_code == 404
        assert client.get(url, headers=owner).status_code == 200
        assert client.put(protected + "/me", headers=owner, json={setting: False}).is_success
    dependency = app.dependency_overrides[get_db]()
    db = next(dependency)
    try:
        user = db.query(Profile).filter_by(handle="ananya.ece").one().user
        home = user.campus_id
        user.campus_id = db.query(Campus.id).filter(Campus.id != home).first()[0]
        db.commit()
        assert client.get(url, headers=viewer).status_code == 404
        user.campus_id = home
        db.commit()
    finally:
        dependency.close()
    assert client.put(protected + "/photos/" + new_photo["id"], headers=viewer, files=files).status_code == 404
    first = client.put(protected + "/photos/order", headers=owner, json={"photo_ids": [new_photo["id"], old_photo["id"]]})
    assert first.status_code == 200 and first.json()["photos"][0] == new_photo
    replacement = client.put(protected + "/photos/" + new_photo["id"], headers=owner, files=files)
    assert replacement.status_code == 200 and replacement.json()["photos"][0]["id"] != new_photo["id"]
    assert client.get(url, headers=owner).status_code == 404
    current_url = replacement.json()["photos"][0]["url"]
    stale_cookie = client.cookies.get("afterclass_media")
    assert client.post("/api/v1/auth/logout", headers=owner).is_success
    assert client.get(current_url).status_code == 401
    assert client.get(current_url, headers={"Cookie": f"afterclass_media={stale_cookie}"}).status_code == 401
    assert client.get(current_url, headers=owner).status_code == 401
    owner = _login(client, "aarav.cse@demo.afterclass.example")
    assert client.get(current_url, headers=viewer).status_code == 200
    assert client.delete(protected + "/me", headers=owner).status_code == 204
    assert client.get(current_url, headers=viewer).status_code == 404
    assert client.get(old_photo["url"], headers=viewer).status_code == 404
    assert client.get(current_url, headers=owner).status_code == 401
    dependency = app.dependency_overrides[get_db]()
    db = next(dependency)
    try:
        viewer_user = db.get(User, viewer_id)
        db.add(User(id=owner_id, email="replacement@srmist.edu.in", password_hash=viewer_user.password_hash,
                    campus_id=viewer_user.campus_id, birth_date=viewer_user.birth_date, age_verified_18_plus=True,
                    is_verified=True))
        db.commit()
        assert client.get(protected + "/me", headers=owner).status_code == 401
    finally:
        dependency.close()


def test_image_validation_and_manual_verification(client: TestClient):
    admin = _login(client, "aarav.cse@demo.afterclass.example")
    owner = _login(client, "rohan.ai@demo.afterclass.example")
    peer = _login(client, "diya.mba@demo.afterclass.example")
    profile_api = "/api/v1/profile"
    verify = profile_api + "/photo-verification"
    admin_api = "/api/v1/admin/verifications"
    oversized = io.BytesIO()
    Image.new("RGB", (6001, 4)).save(oversized, "PNG")
    animated = io.BytesIO()
    Image.new("RGB", (12, 12), "red").save(animated, "WEBP", save_all=True,
                                                        append_images=[Image.new("RGB", (12, 12), "pink")])
    for raw in (b"<!doctype html><script>alert(1)</script>", _private_image()[:20], oversized.getvalue(),
                animated.getvalue(), b"x" * (8 * 1024 * 1024 + 1)):
        assert client.post(profile_api + "/photos", headers=owner, files={"file": ("bad.jpg", raw, "image/jpeg")}).status_code == 400
    invalid_file = {"file": ("bad.jpg", b"invalid", "image/jpeg")}
    for _ in range(15):
        assert client.post(profile_api + "/photos", headers=owner, files=invalid_file).status_code == 400
    assert client.post(profile_api + "/photos", headers=owner, files=invalid_file).status_code == 429
    files = {"file": ("pose.jpg", _private_image(), "image/jpeg")}
    sent = client.post(verify, headers=owner, files=files)
    assert sent.status_code == 201, sent.text
    assert client.post(verify, headers=owner, files=files).status_code == 409
    status = client.get(verify, headers=owner).json()
    assert status["status"] == "pending"
    url = status["image_url"]
    assert client.get(url, headers=owner).status_code == 200
    assert client.get(url, headers=admin).status_code == 200
    assert client.get(url, headers=peer).status_code == 404
    assert client.get(url.replace(".webp", "_thumb.webp"), headers=admin).status_code == 404
    assert url not in client.get(profile_api + "/me", headers=owner).text
    assert url not in client.get("/api/v1/discovery/feed", headers=peer).text
    listing = client.get(admin_api, headers=admin).json()
    reference = listing[0]["reference_url"]
    assert client.get(reference, headers=admin).status_code == 200
    assert client.get(reference, headers=peer).status_code == 404
    path = f"{admin_api}/{sent.json()['id']}/review"
    assert client.get(admin_api, headers=peer).status_code == 403
    assert client.post(path, headers=owner, json={"decision": "approved"}).status_code == 403
    assert client.post(path, headers=admin, json={"decision": "rejected"}).status_code == 422
    assert client.post(path, headers=admin, json={"decision": "rejected", "notes": "Use better lighting."}).status_code == 200
    assert client.get(url, headers=admin).status_code == 404
    assert client.get(reference, headers=admin).status_code == 404
    assert client.get(verify, headers=owner).json()["reviewer_notes"] == "Use better lighting."
    assert client.post(path, headers=admin, json={"decision": "approved"}).status_code == 409
    renewed = client.post(verify, headers=owner, files=files)
    assert renewed.status_code == 201
    approval = f"{admin_api}/{renewed.json()['id']}/review"
    assert client.post(approval, headers=admin, json={"decision": "approved"}).status_code == 200
    assert client.get(verify, headers=owner).json()["status"] == "approved"
    assert client.get(profile_api + "/me", headers=owner).json()["photo_verified"]
    assert any(item["action"] == "photo_verification_approved" for item in client.get("/api/v1/admin/audit-logs", headers=admin).json())


def test_profile_preferences_and_export_stay_private(client: TestClient):
    owner = _login(client, "ananya.ece@demo.afterclass.example")
    peer = _login(client, "diya.mba@demo.afterclass.example")
    endpoint = "/api/v1/profile"
    updated = client.put(endpoint + "/me", headers=owner, json={
        "bio": "I make playlists for the campus shuttle.", "show_department": False, "hide_graduation_year": True,
        "min_age": 19, "max_age": 24, "blind_match_opt_in": True, "secret_crush_opt_in": False,
    })
    assert updated.is_success, updated.text
    saved = client.get(endpoint + "/me", headers=owner).json()
    assert saved["bio"] == "I make playlists for the campus shuttle."
    assert (saved["min_age"], saved["max_age"]) == (19, 24)
    assert saved["blind_match_opt_in"] and not saved["secret_crush_opt_in"]
    public = client.get(endpoint + f"/card/{saved['user_id']}", headers=peer).json()
    assert public["department"] is None and public["graduation_year"] is None
    assert {"email", "birth_date", "min_age", "is_incognito"}.isdisjoint(public)
    export = client.get(endpoint + "/export", headers=owner)
    assert export.headers["cache-control"] == "no-store"
    assert export.json()["profile"]["min_age"] == 19
    assert export.json()["email"] == "ananya.ece@demo.afterclass.example"



def test_daily_question_ist_visibility_edits_and_likes(client: TestClient, monkeypatch):
    from app.api.v1 import discovery
    from app.models import Campus, Profile
    from app.services.campus_engagement import daily_window

    owner = _login(client, "rohan.ai@demo.afterclass.example")
    peer = _login(client, "vikram.mech@demo.afterclass.example")
    now = [datetime(2026, 11, 29, 18, 29, 59, tzinfo=timezone.utc)]
    monkeypatch.setattr(discovery, "daily_window", lambda: daily_window(now[0]))
    path = "/api/v1/discovery/daily-question"
    before = client.get(path, headers=owner).json()
    day = before["date"]
    assert day == "2026-11-29" and before["next_refresh_at"] == "2026-11-30T00:00:00+05:30"
    assert client.get(path, headers={}).status_code == 401
    fields = {"answer": "Long walks after class.", "question_date": day, "shared": False}
    assert client.post(path, headers=owner, json={**fields, "answer": "send nudes"}).status_code == 400
    assert client.post(path, headers=owner, json=fields).is_success
    assert client.get(path, headers=peer).json()["answers"] == []
    assert client.get(path, headers=owner).json()["my_answer"]["answer"] == fields["answer"]
    assert client.post(path, headers=owner, json={**fields, "shared": True}).is_success
    edited = {**fields, "answer": "Short walks and filter coffee.", "shared": True}
    assert client.post(path, headers=owner, json=edited).is_success
    rows = client.get(path, headers=peer).json()["answers"]
    assert len(rows) == 1 and rows[0]["answer"] == edited["answer"]
    owner_id = rows[0]["user_id"]
    like = {"target_user_id": owner_id, "action": "like", "liked_item_type": "daily_answer", "liked_item_ref": day}
    endpoint = "/api/v1/discovery/swipe"
    for key in ("is_incognito", "is_paused"):
        assert client.put("/api/v1/profile/me", headers=owner, json={key: True}).is_success
        assert client.get(path, headers=peer).json()["answers"] == []
        assert client.post(endpoint, headers=peer, json=like).status_code == 404
        assert client.put("/api/v1/profile/me", headers=owner, json={key: False}).is_success

    def peer_answers():
        return client.get(path, headers=peer).json()["answers"]

    assert client.post(f"/api/v1/safety/block/{owner_id}", headers=peer).is_success
    assert peer_answers() == []
    assert client.delete(f"/api/v1/safety/block/{owner_id}", headers=peer).is_success
    dependency = app.dependency_overrides[get_db]()
    db = next(dependency)
    try:
        account = db.query(Profile).filter_by(handle="vikram.mech").one().user
        campus = account.campus_id
        account.campus_id = db.query(Campus.id).filter(Campus.id != campus).first()[0]
        db.commit()
        assert peer_answers() == []
        assert client.get("/api/v1/discovery/date-ideas", headers=peer).json() == []
        assert client.put("/api/v1/discovery/date-ideas/filter-coffee/bookmark", headers=peer, json={"saved": True}).status_code == 404
        account.campus_id = campus
        db.commit()
    finally:
        dependency.close()
    assert client.post(endpoint, headers=peer, json=like).is_success
    assert client.post(endpoint, headers=peer, json=like).is_success
    assert peer_answers()[0]["liked"]
    outgoing = client.get("/api/v1/discovery/likes-sent", headers=peer).json()
    assert sum(row["user_id"] == owner_id for row in outgoing) == 1
    now[0] += timedelta(seconds=1)
    after = client.get(path, headers=owner).json()
    assert after["date"] == "2026-11-30" and after["question"] != before["question"] and after["my_answer"] is None
    assert client.post(path, headers=owner, json=edited).status_code == 409
    assert client.post(endpoint, headers=peer, json=like).status_code == 422


def test_music_insights_and_private_date_idea_bookmarks(client: TestClient):
    one = _login(client, "aarav.cse@demo.afterclass.example")
    two = _login(client, "meera.arch@demo.afterclass.example")
    for headers, artist, genre, track in ((one, "Public Radio", "Dream Pop", "A Quiet Night"),
                                          (two, "public radio ", "dream pop", "a quiet night")):
        response = client.put("/api/v1/profile/me", headers=headers, json={
            "music_taste": {"artists": [artist], "genres": [genre], "anthem": track},
        })
        assert response.is_success
    peer_id = client.get("/api/v1/profile/me", headers=two).json()["user_id"]
    card = client.get(f"/api/v1/profile/card/{peer_id}", headers=one).json()
    assert set(item.casefold() for item in card["shared_music"]) == {"public radio", "dream pop", "a quiet night"}
    assert any("Shared favourite genre" in reason for reason in card["compatibility_reasons"])
    chats = client.get("/api/v1/matches", headers=one).json()
    assert any(row["shared_music"] for row in chats)
    assert client.get("/api/v1/discovery/feed", headers=one, params={"music": "missing fixture name"}).json() == []
    path = "/api/v1/discovery/date-ideas"
    rows = client.get(path, headers=one).json()
    assert len(rows) >= 7 and not any(row["saved"] for row in rows)
    bookmark = path + "/" + rows[0]["id"] + "/bookmark"
    for _ in range(2):
        assert client.put(bookmark, headers=one, json={"saved": True}).is_success
    assert client.get(path, headers=one).json()[0]["saved"]
    assert not client.get(path, headers=two).json()[0]["saved"]
    assert client.put(bookmark, headers=one, json={"saved": False}).is_success
    assert not client.get(path, headers=one).json()[0]["saved"]


def test_notification_preferences_and_private_deduplicated_notices(client: TestClient):
    from uuid import uuid4

    sender = _login(client, "aarav.cse@demo.afterclass.example")
    receiver = _login(client, "meera.arch@demo.afterclass.example")
    match = client.get("/api/v1/matches", headers=sender).json()[0]["id"]
    endpoint = f"/api/v1/matches/{match}/messages"
    inbox = "/api/v1/notifications"
    prefs = inbox + "/preferences"
    assert client.put(prefs, headers=receiver, json={"push": False}).status_code == 422
    assert client.put(prefs, headers=receiver, json={"message": False}).is_success
    assert not client.get(prefs, headers=receiver).json()["message"]
    assert client.get(prefs, headers=sender).json()["message"]
    count = len(client.get(inbox, headers=receiver).json())
    data = {"content": "A private draft made it into chat.", "client_id": str(uuid4())}
    assert client.post(endpoint, headers=sender, json=data).is_success
    assert len(client.get(inbox, headers=receiver).json()) == count
    assert client.put(prefs, headers=receiver, json={"message": True}).is_success
    data["client_id"] = str(uuid4())
    first = client.post(endpoint, headers=sender, json=data)
    retry = client.post(endpoint, headers=sender, json=data)
    assert first.json()["id"] == retry.json()["id"]
    rows = client.get(inbox, headers=receiver).json()
    assert len(rows) == count + 1 and data["content"] not in str(rows)
    target = f'{inbox}/{rows[0]["id"]}/read'
    assert client.post(target, headers=sender).status_code == 404
    assert client.post(target, headers=receiver).is_success
    assert client.get(inbox, headers=receiver).json()[0]["is_read"]


def test_match_list_batches_message_summaries(client: TestClient):
    from app.models import Match, Message, Profile

    headers = _login(client, "aarav.cse@demo.afterclass.example")
    dependency = app.dependency_overrides[get_db]()
    db = next(dependency)
    queries = []

    def observe(_connection, _cursor, statement, _parameters, _context, _executemany):
        if statement.lstrip().upper().startswith("SELECT") and "FROM messages" in statement:
            queries.append(statement)

    bind = db.get_bind()
    try:
        viewer = db.query(Profile).filter_by(handle="aarav.cse").one().user_id
        for handle in ("vikram.mech", "kabir.biotech"):
            student = db.query(Profile).filter_by(handle=handle).one().user_id
            first, second = sorted((viewer, student))
            match = Match(user1_id=first, user2_id=second, is_active=True)
            db.add(match)
            db.flush()
            db.add_all([
                Message(match_id=match.id, sender_id=student, content="Older unread message.", is_read=False),
                Message(match_id=match.id, sender_id=viewer, content="Latest message.", is_read=False),
            ])
        db.commit()
        event.listen(bind, "before_cursor_execute", observe)
        response = client.get("/api/v1/matches", headers=headers)
    finally:
        if event.contains(bind, "before_cursor_execute", observe):
            event.remove(bind, "before_cursor_execute", observe)
        dependency.close()
    assert response.status_code == 200
    assert len(queries) == 1
    fresh = [row for row in response.json() if row["last_message"] == "Latest message."]
    assert len(fresh) == 2 and all(row["unread_count"] == 1 for row in fresh)
