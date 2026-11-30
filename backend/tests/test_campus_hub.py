from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select

from app.api.v1 import campus_hub
from app.core.config import DEFAULT_STORAGE_DIR, settings
from app.core.database import engine
from app.models import Campus, Match, Profile, User
from app.models.campus_hub import CampusListing, CampusMessage, CampusRequest, EventInterest
from app.services.campus_hub import cleanup_campus_hub
from test_phase3_security import isolated_client
from test_rich_profiles import login

ROOT = "/api/v1/campus-hub"
COFFEE = {"activities": ["coffee"], "window": "now", "intention": "friendship"}
STUDY = {"topic": "dsa", "cadence": "recurring", "subjects": "Data structures", "goals": "Review trees together."}
DEMO_EVENT = "e8300000000000000000000000000001"


def user_id(client, headers):
    return client.get("/api/v1/profile/me", headers=headers).json()["user_id"]


def post_request(client, headers, peer, kind="availability", **extra):
    body = {"target_user_id": peer, "kind": kind, "intention": "friendship", **extra}
    if kind == "availability":
        body["activity"] = "coffee"
    return client.post(ROOT + "/requests", headers=headers, json=body)


def publish(client, headers, path="availability", body=COFFEE):
    response = client.put(ROOT + "/listings/" + path, headers=headers, json=body)
    assert response.is_success, response.text
    return response.json()


def test_availability_overlap_filters_pausing_and_expiration(isolated_client, monkeypatch):
    client, sessions = isolated_client
    ananya = login(client, "ananya.ece")
    rohan = login(client, "rohan.ai")
    target = user_id(client, rohan)
    clock = [datetime(2026, 12, 2, 6, tzinfo=timezone.utc)]
    monkeypatch.setattr(campus_hub, "now_utc", lambda: clock[0])
    publish(client, ananya)
    listing = publish(client, rohan, body={**COFFEE, "activities": ["coffee", "music"]})
    assert datetime.fromisoformat(listing["expires_at"]) - clock[0] == timedelta(hours=2)
    for content in ("My hostel room is next to the gate", "12.1234, 80.5678"):
        bad = client.put(ROOT + "/listings/availability", headers=rohan, json={**COFFEE, "description": content})
        assert bad.status_code == 422
    results = client.get(ROOT + "/browse/availability?activity=coffee&window=now&intention=friendship", headers=ananya)
    assert results.headers["cache-control"] == "private, no-store"
    card = next(row for row in results.json()["items"] if row["user_id"] == target)
    assert card["overlap"] and card["details"]["activities"] == ["coffee"] and "starts_at" not in card
    req = post_request(client, ananya, target)
    assert req.status_code == 201, req.text
    assert client.patch(ROOT + "/listings/availability?paused=true", headers=rohan).is_success
    assert client.patch(ROOT + "/listings/availability?paused=false", headers=rohan).is_success
    assert client.post(f"{ROOT}/requests/{req.json()['id']}/accept", headers=rohan).status_code == 409
    clock[0] += timedelta(hours=3)
    data = client.get(ROOT + "/browse/availability", headers=ananya).json()
    assert not any(row["user_id"] == target for row in data["items"])
    assert post_request(client, ananya, target).status_code == 404
    with sessions.begin() as db:
        assert cleanup_campus_hub(db, clock[0])["campus_listings"] >= 2


def test_concurrent_consent_and_scoped_academic_messages(isolated_client):
    client, sessions = isolated_client
    rohan = login(client, "rohan.ai")
    kabir = login(client, "kabir.biotech")
    third = login(client, "meera.arch")
    recipient = user_id(client, kabir)
    with sessions.begin() as db:
        row = db.get(CampusListing, (user_id(client, rohan), "study"))
        if row:
            db.delete(row)
        before = db.query(Match).count()
    publish(client, kabir, "study", STUDY)
    assert client.get(ROOT + "/browse/study", headers=rohan).json()["items"] == []
    assert post_request(client, rohan, recipient, "study").status_code == 404
    publish(client, rohan, "study", STUDY)
    assert post_request(client, rohan, recipient, "study", intention="dating").status_code == 404

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = list(pool.map(lambda _: post_request(client, rohan, recipient, "study"), range(2)))
    assert sorted(response.status_code for response in (first, second)) == [201, 409]
    req = next(response.json() for response in (first, second) if response.status_code == 201)
    request_id = req["id"]
    accept = f"{ROOT}/requests/{request_id}/accept"
    messages = f"{ROOT}/conversations/{request_id}/messages"
    assert client.get(messages, headers=rohan).status_code == 404
    assert client.post(accept, headers=third).status_code == 404
    assert client.post(accept, headers=rohan).status_code == 409
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: client.post(accept, headers=kabir), range(2)))
    assert all(response.json()["status"] == "accepted" for response in responses)
    alerts = client.get("/api/v1/notifications", headers=rohan).json()
    assert sum(row["title"] == "Campus invitation accepted" for row in alerts) == 1
    body = {"content": "Let's review binary trees.", "client_id": "study-message-001"}
    a = client.post(messages, headers=rohan, json=body)
    b = client.post(messages, headers=rohan, json=body)
    assert a.status_code == b.status_code == 201 and a.json()["id"] == b.json()["id"]
    assert client.get(messages, headers=third).status_code == 404
    assert client.get(messages, headers=kabir).json()["items"][0]["content"] == body["content"]
    with sessions() as db:
        assert db.query(Match).count() == before
    assert client.post(f"{ROOT}/requests/{request_id}/end", headers=kabir).is_success
    assert client.get(messages, headers=rohan).status_code == 404
    assert client.post(messages, headers=kabir, json=body).status_code == 404


def test_withdraw_and_rate_limits(isolated_client):
    client, sessions = isolated_client
    actor = login(client, "ananya.ece")
    recipient = login(client, "rohan.ai")
    uid = user_id(client, recipient)
    publish(client, actor)
    publish(client, recipient)
    first = post_request(client, actor, uid)
    assert first.status_code == 201
    request_id = first.json()["id"]
    assert client.post(f"{ROOT}/requests/{request_id}/withdraw", headers=recipient).status_code == 409
    assert client.post(f"{ROOT}/requests/{request_id}/withdraw", headers=actor).json()["status"] == "withdrawn"
    assert client.post(f"{ROOT}/requests/{request_id}/accept", headers=recipient).status_code == 409
    assert post_request(client, actor, uid).status_code == 409

    targets = []
    with sessions.begin() as db:
        campus = db.get(User, uid).campus_id
        now = datetime.now(timezone.utc)
        for index in range(5):
            peer = User(email=f"campus-rate-{index}@srmist.edu.in", password_hash="fixture", campus_id=campus,
                        birth_date=date(2002, 1, 1), is_verified=True, age_verified_18_plus=True, is_active=True)
            peer.profile = Profile(handle=f"campus-rate-{index}", display_name=f"Rate fixture {index}")
            db.add(peer)
            db.flush()
            targets.append(peer.id)
            db.add(CampusListing(user_id=peer.id, kind="availability", starts_at=now, expires_at=now + timedelta(hours=2),
                                 details=COFFEE, paused=False))
    assert [post_request(client, actor, target).status_code for target in targets] == [201, 201, 201, 201, 429]


def test_event_interest_visibility_suggestion_cancellation_and_preferences(isolated_client):
    client, sessions = isolated_client
    admin = login(client, "aarav.cse")
    viewer = login(client, "ananya.ece")
    peer = login(client, "rohan.ai")
    peer_id = user_id(client, peer)
    planned = datetime.now(timezone.utc) + timedelta(days=2)
    draft = {"title": "Fictional dance club rehearsal", "description": "An open fictional campus club session.",
             "category": "club", "venue": "Java Green", "starts_at": planned.isoformat(),
             "ends_at": (planned + timedelta(hours=1)).isoformat()}
    suggestion = client.post(ROOT + "/events", headers=viewer, json=draft)
    assert suggestion.status_code == 201, suggestion.text
    event_id = suggestion.json()["id"]
    base = f"{ROOT}/events/{event_id}"
    assert suggestion.json()["status"] == "draft"
    assert event_id not in {row["id"] for row in client.get(ROOT + "/events", headers=peer).json()["items"]}
    assert client.post(base + "/publish", headers=viewer).status_code == 403
    assert client.put(base, headers=admin, json={**draft, "description": "Public description updated by the campus moderator."}).is_success
    assert client.post(base + "/publish", headers=admin).is_success

    yes = {"discoverable": True, "intention": "friendship"}
    assert client.put(base + "/interest", headers=viewer, json=yes).is_success
    assert client.put(base + "/interest", headers=peer, json={**yes, "discoverable": False}).is_success
    assert client.get(base + "/partners", headers=viewer).json()["items"] == []
    assert post_request(client, viewer, peer_id, "event", event_id=event_id).status_code == 404
    assert client.put(base + "/interest", headers=peer, json=yes).is_success
    people = client.get(base + "/partners", headers=viewer).json()["items"]
    assert [person["user_id"] for person in people] == [peer_id] and "discoverable" not in people[0]
    assert client.put("/api/v1/notifications/preferences", headers=peer, json={"activity": False}).is_success
    invite = post_request(client, viewer, peer_id, "event", event_id=event_id).json()
    assert client.post(f"{ROOT}/requests/{invite['id']}/accept", headers=peer).is_success
    with sessions.begin() as db:
        foreign = db.get(User, peer_id)
        original = foreign.campus_id
        foreign.campus_id = db.scalar(select(Campus.id).where(Campus.slug == "iitm"))
    assert client.get(base + "/partners", headers=peer).status_code == 404
    assert client.get(base + "/partners", headers=viewer).json()["items"] == []
    with sessions.begin() as db:
        db.get(User, peer_id).campus_id = original
    assert client.post(base + "/cancel", headers=admin).json()["status"] == "cancelled"
    assert client.post(base + "/cancel", headers=admin).is_success
    assert client.get(base + "/partners", headers=viewer).json()["items"] == []
    assert client.get(f"{ROOT}/conversations/{invite['id']}/messages", headers=viewer).status_code == 404
    notices = client.get("/api/v1/notifications", headers=viewer).json()
    assert sum(row["title"] == "Campus event cancelled" for row in notices) == 1
    assert not {"Campus event cancelled", "New campus invitation"} & {
        row["title"] for row in client.get("/api/v1/notifications", headers=peer).json()
    }
    assert client.delete(base + "/interest", headers=viewer).status_code == 204


def test_block_suspension_and_deletion_revoke_campus_consent(isolated_client):
    client, sessions = isolated_client
    sender = login(client, "rohan.ai")
    peer = login(client, "kabir.biotech")
    other = login(client, "ananya.ece")
    admin = login(client, "aarav.cse")
    target = user_id(client, peer)
    outsider = user_id(client, other)
    for headers in (sender, peer, other):
        publish(client, headers, "study", STUDY)
    assert client.put("/api/v1/profile/me", headers=peer, json={"is_incognito": True}).is_success
    assert post_request(client, sender, target, "study").status_code == 404
    assert client.put("/api/v1/profile/me", headers=peer, json={"is_incognito": False}).is_success
    first = post_request(client, sender, target, "study").json()["id"]
    assert client.post(f"{ROOT}/requests/{first}/accept", headers=peer).is_success
    assert client.post(f"/api/v1/safety/block/{target}", headers=sender).is_success
    assert client.delete(f"/api/v1/safety/block/{target}", headers=sender).is_success
    assert client.get(f"{ROOT}/conversations/{first}/messages", headers=peer).status_code == 404

    second = post_request(client, sender, outsider, "study").json()["id"]
    assert client.post(f"{ROOT}/requests/{second}/accept", headers=other).is_success
    assert client.post(f"/api/v1/admin/users/{outsider}/toggle-suspend", headers=admin).is_success
    assert client.get(f"{ROOT}/conversations/{second}/messages", headers=sender).status_code == 404
    assert client.delete("/api/v1/profile/me", headers=sender).status_code == 204
    with sessions() as db:
        assert db.get(CampusRequest, first) is None and db.get(CampusRequest, second) is None
        assert db.query(CampusMessage).filter_by(request_id=first).count() == 0
        assert db.query(EventInterest).filter_by(event_id=DEMO_EVENT, user_id=4).count() == 0


def test_startup_media_is_isolated(isolated_client):
    from app.services.media import media_service
    live = DEFAULT_STORAGE_DIR.resolve()
    assert not Path(engine.url.database).resolve().is_relative_to(live)
    assert not settings.upload_path.resolve().is_relative_to(live)
    assert not media_service.upload_dir.resolve().is_relative_to(live)
