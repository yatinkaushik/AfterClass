import struct

from sqlalchemy import select

from app.models import Campus, Profile, User
from app.models.models import ProfileVoice
from app.scripts.seed import DEMO_PASSWORD
from app.core.config import settings
from test_phase3_security import isolated_client


def login(client, handle):
    response = client.post("/api/v1/auth/login", json={
        "email": f"{handle}@demo.afterclass.example", "password": DEMO_PASSWORD,
    })
    assert response.status_code == 200
    client.cookies.clear()
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def wav(samples=1600):
    size = samples * 2
    return struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", size + 36, b"WAVE", b"fmt ",
                       16, 1, 1, 16000, 32000, 2, 16, b"data", size) + bytes(size)


def upload(client, auth, content):
    return client.put("/api/v1/profile/voice", headers={**auth, "Content-Type": "audio/wav"}, content=content)


def test_voice_validation_limits_and_malformed_metadata(isolated_client, monkeypatch):
    client, _ = isolated_client
    owner = login(client, "rohan.ai")
    assert client.put("/api/v1/profile/voice", headers=owner, content=wav()).status_code == 415
    assert upload(client, owner, b"\x1aE\xdf\xa3" + b"x" * 100).status_code == 422
    assert upload(client, owner, wav() + b"JUNK").status_code == 422
    assert upload(client, owner, wav()[:40] + struct.pack("<I", 2**31) + wav()[44:]).status_code == 422
    assert upload(client, owner, wav(480_001)).status_code == 413
    monkeypatch.setattr(settings, "PROFILE_VOICE_MAX_BYTES", 400)
    assert upload(client, owner, wav()).status_code == 413
    assert upload(client, owner, wav(120)).status_code == 200
    assert upload(client, owner, wav(120)).status_code == 200
    assert upload(client, owner, wav(120)).status_code == 429


def test_voice_access_rechecks_visibility_and_invalidates_old_urls(isolated_client):
    client, sessions = isolated_client
    owner = login(client, "rohan.ai")
    viewer = login(client, "ananya.ece")
    admin = login(client, "aarav.cse")
    result = upload(client, owner, wav(480_000))
    assert result.status_code == 200
    voice = result.json()["voice"]
    assert voice["duration_ms"] == 30000
    url = voice["url"]
    user_id = result.json()["user_id"]
    assert client.get(url).status_code == 401
    assert client.get(url, headers={**viewer, "Sec-Fetch-Site": "cross-site"}).status_code == 404
    assert client.get(f"/uploads/voice/{'a' * 32}", headers=viewer).status_code == 404
    assert client.head(url, headers=viewer).headers["content-length"] == str(len(wav(480_000)))
    partial = client.get(url, headers={**viewer, "Range": "bytes=0-43"})
    assert partial.status_code == 206
    assert partial.content == wav(480_000)[:44]
    assert partial.headers["cache-control"] == "private, no-store"
    assert partial.headers["content-type"] == "audio/wav"
    assert client.get(url, headers={**viewer, "Range": "bytes=7-3"}).status_code == 416

    with sessions.begin() as db:
        student = db.scalar(select(User).where(User.email == "ananya.ece@demo.afterclass.example"))
        campus = student.campus_id
        student.campus_id = db.scalar(select(Campus.id).where(Campus.slug == "iitm"))
    assert client.get(url, headers=viewer).status_code == 404
    with sessions.begin() as db:
        student = db.scalar(select(User).where(User.email == "ananya.ece@demo.afterclass.example"))
        student.campus_id = campus

    assert client.put("/api/v1/profile/me", headers=owner, json={"is_incognito": True}).is_success
    assert client.get(url, headers=viewer).status_code == 404
    viewer_id = client.get("/api/v1/profile/me", headers=viewer).json()["user_id"]
    assert client.post("/api/v1/discovery/swipe", headers=owner,
                       json={"target_user_id": viewer_id, "action": "like"}).is_success
    assert client.get(url, headers=viewer).status_code == 200
    assert client.get(url, headers=admin).status_code == 404
    assert client.put("/api/v1/profile/me", headers=owner, json={"is_paused": True}).is_success
    assert client.get(url, headers=viewer).status_code == 404
    assert client.get(url, headers=owner).status_code == 200
    assert client.put("/api/v1/profile/me", headers=owner, json={"is_paused": False}).is_success
    assert client.post(f"/api/v1/safety/block/{user_id}", headers=viewer).is_success
    assert client.get(url, headers=viewer).status_code == 404
    assert client.delete(f"/api/v1/safety/block/{user_id}", headers=viewer).is_success

    replacement_url = upload(client, owner, wav()).json()["voice"]["url"]
    assert replacement_url != url
    assert client.get(url, headers=owner).status_code == 404
    assert client.delete("/api/v1/profile/voice", headers=owner).json()["voice"] is None
    assert client.get(replacement_url, headers=viewer).status_code == 404

    final_url = upload(client, owner, wav()).json()["voice"]["url"]
    with sessions.begin() as db:
        db.get(User, user_id).is_suspended = True
    assert client.get(final_url, headers=owner).status_code == 403
    assert client.get(final_url, headers=viewer).status_code == 404
    with sessions.begin() as db:
        db.get(User, user_id).is_suspended = False
    assert client.delete("/api/v1/profile/me", headers=owner).status_code == 204
    assert client.get(final_url, headers=viewer).status_code == 404
    with sessions() as db:
        assert db.get(ProfileVoice, user_id) is None


def test_report_review_and_removal_target_recording_version(isolated_client):
    client, _ = isolated_client
    owner = login(client, "rohan.ai")
    viewer = login(client, "ananya.ece")
    admin = login(client, "aarav.cse")

    def report(record):
        return client.post("/api/v1/safety/report", headers=viewer, json={
            "reported_user_id": record["user_id"], "voice_id": record["voice"]["id"],
            "category": "inappropriate_content", "details": "Please review this recording.",
        })

    old = upload(client, owner, wav()).json()
    first_report = report(old)
    assert first_report.status_code == 201
    review_id = first_report.json()["report_id"]
    review = f"/uploads/voice-review/{review_id}"
    assert client.get(review, headers=viewer).status_code == 404
    assert client.get(review, headers=admin).content == wav()
    current = upload(client, owner, wav(2300)).json()
    assert report(old).status_code == 404
    assert client.get(review, headers=admin).status_code == 404
    action = {"status": "action_taken", "admin_notes": "Removed reported audio.", "remove_voice": True}
    assert client.post(f"/api/v1/admin/reports/{review_id}/resolve", headers=admin, json=action).status_code == 409
    report_id = report(current).json()["report_id"]
    assert client.post(f"/api/v1/admin/reports/{report_id}/resolve", headers=admin, json=action).is_success
    assert client.get(current["voice"]["url"], headers=owner).status_code == 404


def test_photo_stories_reorder_and_poll_context_survives_edits(isolated_client):
    client, sessions = isolated_client
    owner = login(client, "rohan.ai")
    viewer = login(client, "ananya.ece")
    profile = client.get("/api/v1/profile/me", headers=owner).json()
    photo = profile["photos"][0]
    extra = {**photo, "id": "reorder-test-photo", "caption": "", "prompt": None}
    with sessions.begin() as db:
        row = db.scalar(select(Profile).where(Profile.user_id == profile["user_id"]))
        row.photos_json = [photo, extra]
    story = {"caption": "A quiet afternoon on campus", "prompt": "My happy place"}
    assert client.put(f"/api/v1/profile/photos/{photo['id']}/story", headers=owner, json=story).is_success
    reordered = client.put("/api/v1/profile/photos/order", headers=owner, json={"photo_ids": [extra["id"], photo["id"]]}).json()
    assert [p["caption"] for p in reordered["photos"]] == ["", story["caption"]]

    url = "/api/v1/profile/poll"
    draft = {"question": "Where should we meet?", "answers": ["The lawn", "The library", "The café"]}
    assert client.put(url, headers=owner, json={**draft, "answers": ["A", "a", "B"]}).status_code == 422
    poll = client.put(url, headers=owner, json=draft).json()["poll"]
    assert client.put(url, headers=owner, json=draft).json()["poll"] == poll
    interaction = {"action": "super_note", "note": "I'll bring a book.", "target_user_id": profile["user_id"],
                   "liked_item_type": "poll", "liked_item_ref": f"{poll['id']}:1"}
    assert client.post("/api/v1/discovery/swipe", headers=viewer, json=interaction).is_success
    assert client.put(url, headers=owner, json={**draft, "answers": draft["answers"][::-1]}).json()["poll"]["id"] != poll["id"]
    assert client.post("/api/v1/discovery/swipe", headers=viewer, json=interaction).status_code == 422
    assert client.delete(url, headers=owner).json()["poll"] is None
    context = {"question": draft["question"], "answer": "The library"}
    outgoing = client.get("/api/v1/discovery/likes-sent", headers=viewer).json()
    assert next(card for card in outgoing if card["user_id"] == profile["user_id"])["poll_context"] == context
    export = client.get("/api/v1/profile/export", headers=viewer).json()
    assert export["sent_poll_interactions"][0]["response"] == context
