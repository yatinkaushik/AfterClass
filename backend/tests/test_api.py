import io
from datetime import datetime, timedelta, timezone
from PIL import Image
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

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
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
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
    aarav_hdr = _login(client, "aarav.cse@srmist.edu.in")
    ananya_hdr = _login(client, "ananya.ece@srmist.edu.in")

    # Tara is incognito, but she liked Aarav -> she MUST be visible in likes-received
    likes = client.get("/api/v1/discovery/likes-received", headers=aarav_hdr)
    assert likes.status_code == 200
    liked_handles = [c["handle"] for c in likes.json()]
    assert "tara.design" in liked_handles
    assert "ananya.ece" in liked_handles

    # Rohan has not liked Tara; Tara must NOT appear in Rohan's discovery feed (incognito privacy)
    rohan_hdr = _login(client, "rohan.ai@srmist.edu.in")
    rohan_feed = client.get("/api/v1/discovery/feed", headers=rohan_hdr)
    assert rohan_feed.status_code == 200
    assert "tara.design" not in [c["handle"] for c in rohan_feed.json()]

    # Aarav likes Ananya -> instant match because Ananya liked Aarav!
    ananya_prof = client.get("/api/v1/profile/me", headers=ananya_hdr).json()
    swipe = client.post(
        "/api/v1/discovery/swipe",
        headers=aarav_hdr,
        json={"target_user_id": ananya_prof["user_id"], "action": "like"},
    )
    assert swipe.status_code == 200
    assert swipe.json()["matched"] is True
    assert swipe.json()["match_id"] is not None


def test_secret_crush_mutual_reveal(client: TestClient):
    aarav_hdr = _login(client, "aarav.cse@srmist.edu.in")

    # Ananya already has a secret crush on aarav.cse in seed data
    res = client.post(
        "/api/v1/secret-crush",
        headers=aarav_hdr,
        json={"target_handle": "@ananya.ece"},
    )
    assert res.status_code == 201, res.text
    data = res.json()
    assert data["is_revealed"] is True
    assert data["matched_user"]["handle"] == "ananya.ece"


def test_photo_upload_and_delete(client: TestClient):
    aarav_hdr = _login(client, "aarav.cse@srmist.edu.in")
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
    aarav_hdr = _login(client, "aarav.cse@srmist.edu.in")
    ananya_hdr = _login(client, "ananya.ece@srmist.edu.in")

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
    aarav_hdr = _login(client, "aarav.cse@srmist.edu.in")
    rohan_hdr = _login(client, "rohan.ai@srmist.edu.in")
    kabir_hdr = _login(client, "kabir.biotech@srmist.edu.in")

    # 1. One-sided Secret Crush remains private
    add_one_sided = client.post(
        "/api/v1/secret-crush",
        headers=rohan_hdr,
        json={"target_handle": "diya.mba"},
    )
    assert add_one_sided.status_code == 201
    assert add_one_sided.json()["is_revealed"] is False
    diya_hdr = _login(client, "diya.mba@srmist.edu.in")
    assert client.get("/api/v1/secret-crush", headers=diya_hdr).json() == []

    # 2. Incognito profile cannot be accessed by handle without authorization
    incog_lookup = client.get("/api/v1/profile/by-handle/tara.design", headers=rohan_hdr)
    assert incog_lookup.status_code == 403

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
    assert client.get("/api/v1/profile/by-handle/rohan.ai", headers=kabir_hdr).status_code == 404

    # 5. Dev-only outbox is disabled in production
    from app.core.config import settings
    monkeypatch.setattr(settings, "DEBUG", False)
    monkeypatch.setattr(settings, "APP_ENV", "production")
    assert client.get("/api/v1/auth/dev-outbox").status_code == 404


def test_password_reset_undo_weekly_pick_and_account_deletion(client: TestClient):
    aarav_hdr = _login(client, "aarav.cse@srmist.edu.in")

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
    fp = client.post("/api/v1/auth/forgot-password", json={"email": "rohan.ai@srmist.edu.in"})
    assert fp.status_code == 200
    outbox = client.get("/api/v1/auth/dev-outbox", params={"email": "rohan.ai@srmist.edu.in"}).json()
    reset_code = outbox[0]["code"]
    rp = client.post(
        "/api/v1/auth/reset-password",
        json={"email": "rohan.ai@srmist.edu.in", "code": reset_code, "new_password": "NewPassword@2026"},
    )
    assert rp.status_code == 200
    _login(client, "rohan.ai@srmist.edu.in", "NewPassword@2026")

    # Account deletion
    rohan_hdr = _login(client, "rohan.ai@srmist.edu.in", "NewPassword@2026")
    del_res = client.delete("/api/v1/profile/me", headers=rohan_hdr)
    assert del_res.status_code == 204
    assert client.post("/api/v1/auth/login", json={"email": "rohan.ai@srmist.edu.in", "password": "NewPassword@2026"}).status_code == 401


def test_phase2_blind_match_privacy_logout_and_verification(client: TestClient):
    aarav_hdr = _login(client, "aarav.cse@srmist.edu.in")
    diya_hdr = _login(client, "diya.mba@srmist.edu.in")

    # 1. Blind Match: join & verify identity is hidden until mutual reveal
    bm = client.post("/api/v1/blind-match/join", headers=diya_hdr)
    assert bm.status_code == 201, bm.text
    bm_data = bm.json()
    assert bm_data["status"] == "active"
    assert bm_data["revealed_user"] is None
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
    assert exp.json()["profile"]["handle"] == "aarav.cse"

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
        headers=diya_hdr,
        data={"pose_prompt": "Two fingers near chin"},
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

    monkeypatch.setattr(settings, "APP_ENV", "development")
    demo = client.post("/api/v1/auth/dev-demo/aarav.cse")
    assert demo.status_code == 200
    assert demo.json()["access_token"]
    assert client.post("/api/v1/auth/dev-demo/non-demo-handle").status_code == 404

    monkeypatch.setattr(settings, "APP_ENV", "production")
    assert client.post("/api/v1/auth/dev-demo/aarav.cse").status_code == 404
    assert client.get("/api/v1/auth/dev-outbox").status_code == 404
    assert client.post("/api/v1/auth/login", json={
        "email": "aarav.cse@srmist.edu.in",
        "password": DEMO_PASSWORD,
    }).status_code == 401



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
    assert client.get("/api/v1/auth/session").json()["access_token"] == token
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

    other = _login(client, "ananya.ece@srmist.edu.in")
    assert client.get("/api/v1/profile/by-handle/onboarding.test", headers=other).status_code == 404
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
    assert client.get("/api/v1/auth/session").json()["access_token"] == fresh["Authorization"].split(" ")[1]
    assert client.post("/api/v1/auth/logout").status_code == 200
    assert client.get("/api/v1/auth/session").json()["access_token"] is None
    assert client.get("/api/v1/profile/me", headers=fresh).status_code == 401
