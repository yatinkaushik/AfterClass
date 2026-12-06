import io
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core.config import DEFAULT_STORAGE_DIR, settings
from app.main import app
from app.models import BlindMatchSession, Campus, Match, Swipe, User
from app.models.campus_hub import CampusRequest
from app.models.moments import Moment, MomentMedia, MomentReport, MomentVote
from app.services.chat import utcnow
from app.services.media import MAX_UPLOAD_BYTES, media_service
from app.services.retention import run_retention_cleanup
from test_api import _login, client
from test_double_dates import get_id, ok, socket_headers
from test_enhanced_chat import change_db

BASE = "/api/v1/moments"
SWIPE = "/api/v1/discovery/swipe"


@pytest.fixture
def students(client):
    actors = [_login(client, handle + "@demo.afterclass.example") for handle in
              ("meera.arch", "aarav.cse", "ananya.ece", "rohan.ai", "kabir.biotech")]
    ids = [get_id(client, actor) for actor in actors]

    def eligible(db):
        for uid in ids:
            profile = db.get(User, uid).profile
            profile.is_paused = profile.is_incognito = False
            profile.exclude_same_year = profile.exclude_same_department = False
            profile.interested_in_json = ["all"]
            profile.discovery_json = {}
            profile.intent = "open_to_anything"

    change_db(eligible)
    return actors, ids


def draft(**fields):
    return {"client_id": str(uuid4()), "kind": "text", "category": "Campus life",
            "text": "What campus tradition would you start?", **fields}


def publish(client, actor, **fields):
    return ok(client.post(BASE, headers=actor, json=draft(**fields)))["id"]


def campus():
    return {"audience": "campus", "confirm_broader": True}


def detail(client, actor, mid):
    return client.get(f"{BASE}/{mid}", headers=actor)


def moments(client, actor, tab="recent"):
    return ok(client.get(BASE, headers=actor, params={"view": tab}))["items"]


def notices(client, actor):
    return [row for row in ok(client.get("/api/v1/notifications", headers=actor)) if row["type"] == "moment"]


def make_image():
    with io.BytesIO() as data:
        image = Image.new("RGB", (24, 18), "#F45B87")
        exif = image.getexif()
        exif[270] = "Fictional image test description"
        image.save(data, "PNG", exif=exif)
        return data.getvalue()


def stage(client, actor):
    return ok(client.post(BASE + "/photo", headers={**actor, "Content-Type": "image/png"}, content=make_image()))["id"]


def expire(mid):
    change_db(lambda db: setattr(db.get(Moment, mid), "expires_at", utcnow() - timedelta(seconds=1)))


def matches_id(client, actor, other_id):
    return next(row["id"] for row in ok(client.get("/api/v1/matches", headers=actor)) if row["other_user"]["user_id"] == other_id)


def test_moment_publication_validates_every_type_and_is_transactionally_idempotent(client, students):
    (author, matched, stranger, _, _), _ = students
    payload = draft()
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(client.post, BASE, headers=author, json=payload) for _ in range(2)]
        first, second = [ok(future.result())["id"] for future in futures]
    assert first == second
    assert client.post(BASE, headers=author, json={**payload, "text": "Different question"}).status_code == 409
    assert ok(detail(client, matched, first))["audience"] == "matches"
    assert detail(client, stranger, first).status_code == 404
    for props in (
        {"kind": "video"}, {"text": "   "}, {"text": "x" * (settings.MOMENT_TEXT_LIMIT + 1)},
        {"text": "Let's meet in my hostel room."}, {"text": "Write to fictional.student@example.org"},
        {"kind": "poll", "options": ["Tea", " tea "]}, {"kind": "poll", "options": ["Tea"]},
        {"kind": "poll", "options": ["Tea", "Coffee", "Water", "Juice", "Soda"]},
        {"kind": "activity", "activity": "Private venue"}, {"kind": "photo"}, {"options": ["Not a poll"]},
    ):
        assert client.post(BASE, headers=author, json=draft(**props)).status_code == 422
    assert client.post(BASE, headers=author, json=draft(audience="campus")).status_code == 409
    music = publish(client, author, kind="music", category="Music", music={
        "track": "After the Rain", "artist": "Paper Monsoon", "album": "Fictional demo",
        "link": "https://music.youtube.com/watch?v=example0001&si=removed",
    })
    assert ok(detail(client, matched, music))["content"]["link"] == "https://music.youtube.com/watch?v=example0001"
    activity = publish(client, author, kind="activity", activity="Badminton", category="Sports")
    assert ok(detail(client, matched, activity))["content"] == {"activity": "Badminton"}
    assert len(ok(client.get(BASE + "/mine", headers=author))["active"]) == 3
    assert not notices(client, matched)


@pytest.mark.parametrize("link", [
    "javascript:alert(1)", "http://music.youtube.com/watch?v=example0001",
    "https://open.spotify.com.example.org/track/abcdefghijklmnopqrstuv",
    "https://open.spotify.com@example.org/track/abcdefghijklmnopqrstuv",
    "https://music.youtube.com/redirect?v=example0001", "https://music.youtube.com:444/watch?v=example0001",
])
def test_music_links_are_direct_https_platform_paths(client, link):
    author = _login(client, "meera.arch@demo.afterclass.example")
    payload = draft(kind="music", music={"track": "Fictional tune", "artist": "Paper Monsoon", "link": link})
    assert client.post(BASE, headers=author, json=payload).status_code == 422


def test_publish_active_limit_creation_rate_and_selected_validation(client, students, monkeypatch):
    (author, matched, stranger, _, _), (_, matched_id, stranger_id, _, _) = students
    assert client.post(BASE, headers=author, json=draft(audience="selected", recipient_ids=[stranger_id])).status_code == 422
    assert client.post(BASE, headers=author, json=draft(audience="selected", recipient_ids=[matched_id, matched_id])).status_code == 422
    monkeypatch.setattr(settings, "MOMENT_ACTIVE_LIMIT", 1)
    monkeypatch.setattr(settings, "MOMENT_PUBLISH_PER_HOUR", 2)
    first = publish(client, author)
    assert client.post(BASE, headers=author, json=draft()).status_code == 409
    expire(first)
    chosen = publish(client, author, audience="selected", recipient_ids=[matched_id])
    assert ok(detail(client, author, chosen))["recipient_ids"] == [matched_id]
    assert "recipient_ids" not in ok(detail(client, matched, chosen))
    assert detail(client, stranger, chosen).status_code == 404
    assert client.delete(f"{BASE}/{chosen}", headers=author).status_code == 204
    assert client.post(BASE, headers=author, json=draft()).status_code == 429


def test_photo_authorization_metadata_quota_and_storage_isolation(client, students, tmp_path, monkeypatch):
    (author, matched, stranger, _, _), _ = students
    assert media_service.upload_dir == tmp_path / "uploads"
    assert not media_service.upload_dir.is_relative_to(DEFAULT_STORAGE_DIR)
    before = {path.name for path in media_service.upload_dir.rglob("*") if path.is_file()}
    binary = {**author, "Content-Type": "image/png"}
    assert client.post(BASE + "/photo", headers=binary, content=b"a fictional invalid image").status_code == 400
    assert client.post(BASE + "/photo", headers={**author, "Content-Type": "video/mp4"}, content=b"video").status_code == 415
    assert client.post(BASE + "/photo", headers=binary, content=b"x" * (MAX_UPLOAD_BYTES + 1)).status_code == 413
    photo = stage(client, author)
    assert client.post(BASE, headers=stranger, json=draft(kind="photo", photo_id=photo)).status_code == 422
    mid = publish(client, author, kind="photo", photo_id=photo, text="Fictional postcard after lectures.")
    url = ok(detail(client, matched, mid))["photo"]
    assert client.get(url, headers=stranger).status_code == 404
    guest = TestClient(app)
    assert guest.get(url).status_code == 401 and guest.head(url).status_code == 401
    assert client.get(url, headers={**matched, "Sec-Fetch-Site": "cross-site"}).status_code == 404
    response = client.get(url, headers=matched)
    assert response.status_code == 200 and response.headers["Cache-Control"] == "private, no-store"
    with Image.open(io.BytesIO(response.content)) as image:
        assert image.format == "WEBP" and not image.getexif()
    head = client.head(url, headers=matched)
    assert head.status_code == 200 and not head.content and int(head.headers["Content-Length"]) == len(response.content)
    monkeypatch.setattr(settings, "MOMENT_PHOTO_QUOTA_BYTES", len(response.content))
    assert client.post(BASE + "/photo", headers=binary, content=make_image()).status_code == 413
    assert client.post(BASE + "/photo", headers=binary, content=make_image()).status_code == 429
    expire(mid)
    assert client.get(url, headers=matched).status_code == 404
    assert not moments(client, matched)
    assert {path.name for path in media_service.upload_dir.rglob("*") if path.is_file()} == before


def test_audience_changes_and_eligibility_revoke_existing_media_urls(client, students):
    (author, matched, stranger, other, _), (author_id, matched_id, stranger_id, other_id, _) = students
    mid = publish(client, author, kind="photo", photo_id=stage(client, author), **campus())
    url = ok(detail(client, stranger, mid))["photo"]
    assert client.patch(f"{BASE}/{mid}/state", headers=stranger, json={"saved": True}).status_code == 204
    assert client.put(f"{BASE}/{mid}/audience", headers=matched, json={"audience": "matches"}).status_code == 404
    assert client.put(f"{BASE}/{mid}/audience", headers=author, json={"audience": "matches"}).status_code == 204
    assert client.head(url, headers=stranger).status_code == 404
    assert not moments(client, stranger, "saved")
    assert client.put(f"{BASE}/{mid}/audience", headers=author, json={"audience": "campus"}).status_code == 409
    assert client.put(f"{BASE}/{mid}/audience", headers=author, json=campus()).status_code == 204
    assert client.get(url, headers=stranger).status_code == 200
    change_db(lambda db: setattr(db.get(User, stranger_id), "campus_id",
                                 db.query(Campus.id).filter(Campus.id != db.get(User, author_id).campus_id).first()[0]))
    assert client.get(url, headers=stranger).status_code == 404
    assert not moments(client, stranger)
    assert client.post(f"/api/v1/admin/users/{author_id}/toggle-suspend", headers=matched).status_code == 200
    assert client.get(url, headers=matched).status_code == 404
    assert client.post(f"/api/v1/admin/users/{author_id}/toggle-suspend", headers=matched).status_code == 200
    author = _login(client, "meera.arch@demo.afterclass.example")
    ok(client.put("/api/v1/profile/me", headers=author, json={"is_incognito": True}))
    assert client.get(url, headers=matched).status_code == 404
    ok(client.put("/api/v1/profile/me", headers=author, json={"is_incognito": False}))
    assert client.get(url, headers=matched).status_code == 200
    assert client.post(f"/api/v1/safety/block/{author_id}", headers=matched).status_code == 201
    assert client.get(url, headers=matched).status_code == 404
    ok(client.patch(BASE + "/settings", headers=author, json={"enabled": False}))
    assert detail(client, other, mid).status_code == 404
    assert not moments(client, other)
    assert "photo" not in ok(client.get(BASE + "/mine", headers=author))["active"][0]
    assert client.delete(f"{BASE}/{mid}", headers=author).status_code == 204
    assert client.get(url, headers=other).status_code == 404


def test_anonymous_blind_match_never_acts_as_a_moment_connection(client, students):
    (author, matched, stranger, other, _), (author_id, _, stranger_id, _, _) = students
    first = publish(client, author, **campus())
    second = publish(client, other, **campus())
    assert ok(detail(client, stranger, first))["text"]
    change_db(lambda db: db.add(BlindMatchSession(user1_id=author_id, user2_id=stranger_id,
                                                 alias1="Fictional notebook", alias2="Fictional comet", status="active")))
    assert not moments(client, stranger)
    assert detail(client, stranger, first).status_code == detail(client, stranger, second).status_code == 404
    assert not ok(client.get(BASE + "/settings", headers=stranger))["available"]
    assert ok(detail(client, matched, first))["text"]
    assert client.post(BASE, headers=stranger, json=draft()).status_code == 403


def test_campus_feed_reuses_discovery_rules_and_only_shared_disclosed_interests(client, students):
    (author, _, peer, _, _), (author_id, _, peer_id, _, _) = students

    def interests(db):
        db.get(User, peer_id).profile.interests_json = ["Sketching", "Notebook collecting"]
        profile = db.get(User, author_id).profile
        profile.interests_json = ["Sketching", "Notebook collecting"]
        profile.discovery_json = {"attributes": {"hobbies": {"visible": False}}}

    change_db(interests)
    mid = publish(client, author, **campus())
    item = next(row for row in moments(client, peer) if row["id"] == mid)
    assert item["shared"] == [] and "Notebook collecting" not in str(item)
    settings_body = {"attributes": {"hobbies": {"visible": True}}}
    ok(client.put("/api/v1/profile/discovery-preferences", headers=author, json=settings_body))
    item = next(row for row in moments(client, peer) if row["id"] == mid)
    assert item["shared"] == ["Sketching", "Notebook collecting"]
    settings_body["matching"] = {"food": {"mode": "dealbreaker", "values": ["Vegetarian"]}}
    ok(client.put("/api/v1/profile/discovery-preferences", headers=author, json=settings_body))
    assert not moments(client, peer)
    unavailable = detail(client, peer, mid)
    assert unavailable.status_code == 404 and unavailable.json() == detail(client, peer, uuid4().hex).json()


def test_poll_concurrent_votes_threshold_and_export_privacy(client, students):
    (author, a, b, c, observer), _ = students
    ok(client.patch(BASE + "/settings", headers=author, json={"poll_updates": True}))
    mid = publish(client, author, kind="poll", category="Food", text="Next snack run?", options=["Dosa", "Samosa", "Tea"], **campus())
    path = f"{BASE}/{mid}/vote"
    assert "results" not in ok(detail(client, observer, mid))
    assert client.put(path, headers=author, json={"position": 0}).status_code == 422
    assert client.put(path, headers=a, json={"position": True}).status_code == 422
    assert ok(client.put(path, headers=a, json={"position": 0}))["results"] is None
    assert ok(detail(client, author, mid))["results"] is None
    with ThreadPoolExecutor(max_workers=3) as pool:
        writes = [pool.submit(client.put, path, headers=actor, json={"position": pos})
                  for actor, pos in ((b, 1), (c, 1), (b, 1))]
        assert all(r.result().status_code == 200 for r in writes)
    mine = ok(detail(client, author, mid))
    assert mine["results"] == {"total": 3, "counts": {"0": 1, "1": 2}}
    assert mine["my_vote"] is None and "voters" not in mine
    assert "results" not in ok(detail(client, observer, mid))
    assert all("results" not in item for item in moments(client, a))
    assert ok(client.put(path, headers=b, json={"position": 2}))["results"]["counts"] == {"0": 1, "1": 1, "2": 1}
    assert change_db(lambda db: db.query(MomentVote).filter_by(moment_id=mid).count()) == 3
    assert len(notices(client, author)) == 1 and not notices(client, observer)
    assert not ok(client.get("/api/v1/profile/export", headers=author))["moments"]["votes"]
    assert ok(client.get("/api/v1/profile/export", headers=b))["moments"]["votes"] == [{"moment_id": mid, "position": 2}]
    expire(mid)
    assert client.put(path, headers=a, json={"position": 2}).status_code == 404
    assert not notices(client, author)


def test_private_state_reactions_and_author_muting(client, students):
    (author, mate, stranger, _, _), (author_id, _, _, _, _) = students
    mid = publish(client, author)
    react = f"{BASE}/{mid}/reaction"
    assert client.put(react, headers=stranger, json={"value": "heart"}).status_code == 404
    assert client.put(react, headers=author, json={"value": "heart"}).status_code == 404
    ok(client.put(react, headers=mate, json={"value": "heart"}))
    ok(client.put(react, headers=mate, json={"value": "heart"}))
    ok(client.put(react, headers=mate, json={"value": "laugh"}))
    assert len(notices(client, author)) == 1
    assert ok(detail(client, author, mid))["private_reactions"][0]["value"] == "laugh"
    assert "private_reactions" not in ok(detail(client, mate, mid))
    assert client.patch(f"{BASE}/{mid}/state", headers=mate, json={"saved": True, "seen": True}).status_code == 204
    assert moments(client, mate, "saved")[0]["id"] == mid
    assert not moments(client, mate, "unseen")
    owner_export = ok(client.get("/api/v1/profile/export", headers=author))["moments"]
    assert owner_export["view_state"] == owner_export["reactions"] == []
    ok(client.put(react, headers=mate, json={"value": None}))
    assert not notices(client, author)
    ok(client.put(react, headers=mate, json={"value": "heart"}))
    ok(client.put("/api/v1/notifications/preferences", headers=author, json={"moment": False}))
    assert not notices(client, author)
    assert client.post(f"{BASE}/{mid}/mute", headers=mate).status_code == 204
    assert not moments(client, mate, "saved") and detail(client, mate, mid).status_code == 404
    assert ok(client.get(BASE + "/mutes", headers=mate))[0]["id"] == author_id
    assert client.delete(f"{BASE}/mutes/{author_id}", headers=mate).status_code == 204
    assert ok(detail(client, mate, mid))["saved"]
    assert client.patch(f"{BASE}/{mid}/state", headers=mate, json={"hidden": True}).status_code == 204
    assert detail(client, mate, mid).status_code == 404 and not moments(client, mate, "saved")


def test_contextual_like_needs_explicit_consent_and_a_normal_like_back(client, students):
    (author, _, stranger, _, _), (author_id, _, stranger_id, _, _) = students
    change_db(lambda db: db.query(Swipe).filter(
        Swipe.from_user_id.in_((author_id, stranger_id)), Swipe.to_user_id.in_((author_id, stranger_id)),
    ).delete())
    mid = publish(client, author, **campus())
    payload = {"target_user_id": author_id, "action": "like", "liked_item_type": "moment",
               "liked_item_ref": mid, "note": "I would start a stationery swap."}
    assert client.post(SWIPE, headers=stranger, json=payload).status_code == 422
    assert not ok(client.post(SWIPE, headers=stranger, json={**payload, "confirm_moment_interest": True}))["matched"]
    assert not ok(client.post(SWIPE, headers=stranger, json={**payload, "confirm_moment_interest": True}))["matched"]
    assert len(notices(client, author)) == 1
    received = next(row for row in ok(client.get("/api/v1/discovery/likes-received", headers=author)) if row["user_id"] == stranger_id)
    assert received["liked_item_type"] == "moment" and received["liked_item_ref"] is None
    assert received["liked_you_note"] == payload["note"]
    reverse = publish(client, stranger, **campus())
    response = client.post(SWIPE, headers=author, json={**payload, "target_user_id": stranger_id,
                           "liked_item_ref": reverse, "confirm_moment_interest": True})
    assert response.status_code == 409
    assert change_db(lambda db: db.query(Match).filter(
        Match.user1_id.in_((author_id, stranger_id)), Match.user2_id.in_((author_id, stranger_id))).count()) == 0
    expire(mid)
    assert not notices(client, author)
    assert ok(client.post(SWIPE, headers=author, json={"target_user_id": stranger_id,
                                                       "action": "like", "require_incoming": True}))["matched"]


def test_romantic_reply_never_snapshots_moment_and_revokes_its_chat_context(client, students):
    (author, mate, stranger, _, _), (author_id, mate_id, _, _, _) = students
    mid = publish(client, author, text="Fictional private question about sketchbooks.")
    match = matches_id(client, author, mate_id)
    path = f"/api/v1/matches/{match}/messages"
    payload = {"content": "I could bring a sketchbook.", "client_id": str(uuid4()), "moment_id": mid}
    assert client.post(path, headers=stranger, json=payload).status_code == 404
    assert client.post(path, headers=author, json=payload).status_code == 404
    result = ok(client.post(path, headers=mate, json=payload))
    assert result["moment_context"]["id"] == mid and "private question" not in str(result)
    assert ok(client.post(path, headers=mate, json=payload))["id"] == result["id"]
    assert ok(client.get(path, headers=author))[-1]["moment_context"]["id"] == mid
    assert "sketchbook" not in str(notices(client, author))
    expire(mid)
    for participant in (mate, author):
        history = ok(client.get(path, headers=participant))[-1]
        assert history["moment_context"] == {"id": None, "expires_at": None}
        assert history["content"] == payload["content"] and mid not in str(history)
    assert not notices(client, author)
    assert client.post(path, headers=mate, json={**payload, "client_id": str(uuid4())}).status_code == 404


def test_selected_campus_reply_is_pinned_to_an_accepted_connection(client, students):
    (author, _, peer, outsider, _), (author_id, _, peer_id, _, _) = students
    connection_id = uuid4().hex
    change_db(lambda db: db.add(CampusRequest(id=connection_id, sender_id=peer_id, recipient_id=author_id,
        pair_key=f"{min(peer_id, author_id)}:{max(peer_id, author_id)}", kind="study", topic="general", intention="friendship",
        intro="", status="accepted", expires_at=utcnow() + timedelta(hours=1))))
    mid = publish(client, author, **campus())
    assert detail(client, peer, mid).status_code == 404
    assert client.put(f"{BASE}/{mid}/audience", headers=author, json={"audience": "selected", "recipient_ids": [peer_id]}).status_code == 409
    assert client.put(f"{BASE}/{mid}/audience", headers=author, json={"audience": "selected", "recipient_ids": [peer_id],
                                                                    "confirm_broader": True}).status_code == 204
    assert ok(detail(client, peer, mid))["reply"] == {"kind": "campus", "id": connection_id}
    path = f"/api/v1/campus-hub/conversations/{connection_id}/messages"
    payload = {"content": "Would you like to compare notes?", "client_id": str(uuid4()), "moment_id": mid}
    assert client.post(path, headers=outsider, json=payload).status_code == 404
    response = ok(client.post(path, headers=peer, json=payload))
    assert response["moment_context"]["id"] == mid
    assert ok(client.post(path, headers=peer, json=payload))["id"] == response["id"]
    ok(client.post(f"/api/v1/campus-hub/requests/{connection_id}/end", headers=peer))
    assert detail(client, peer, mid).status_code == 404
    assert client.get(path, headers=author).status_code == 404
    assert not notices(client, author)


def test_websocket_invalidation_is_scoped_and_content_free(client, students):
    (author, selected, outsider, _, _), (_, selected_id, _, _, _) = students
    with client.websocket_connect("/api/v1/auth/ws", headers=socket_headers(selected)) as recipient:
        with client.websocket_connect("/api/v1/auth/ws", headers=socket_headers(outsider)) as stranger:
            mid = publish(client, author, kind="poll", options=["Private answer", "Another answer"],
                          audience="selected", recipient_ids=[selected_id], text="Isolated poll question")
            assert recipient.receive_json() == {"type": "moment_changed", "payload": {}}
            ok(client.put(f"{BASE}/{mid}/vote", headers=selected, json={"position": 0}))
            assert recipient.receive_json() == {"type": "moment_changed", "payload": {}}
            assert client.delete(f"{BASE}/{mid}", headers=author).status_code == 204
            assert recipient.receive_json() == {"type": "moment_access_changed", "payload": {}}
            assert recipient.receive_json() == {"type": "notification", "payload": {}}
            stranger.send_json({"type": "ping"})
            assert stranger.receive_json() == {"type": "pong"}


def test_moment_report_scoped_evidence_archive_cleanup_and_account_deletion(client, students):
    (author, moderator, reporter, outsider, _), (author_id, _, _, outsider_id, _) = students
    ok(client.patch(BASE + "/settings", headers=author, json={"archive": True}))
    mid = publish(client, author, kind="photo", photo_id=stage(client, author), text="Fictional reportable caption", **campus())
    url = ok(detail(client, reporter, mid))["photo"]
    report = ok(client.post(f"{BASE}/{mid}/report", headers=reporter, json={
        "category": "private_information", "details": "Fictional moderation test only."}))["report_id"]
    evidence = f"/uploads/moments/reports/{report}/photo"
    assert client.get(evidence, headers=reporter).status_code == 404
    assert client.get(url, headers=reporter).status_code == 404
    assert client.get(evidence, headers=moderator).status_code == 200
    queue = ok(client.get("/api/v1/admin/reports", headers=moderator))
    item = next(row for row in queue if row["id"] == report)
    assert item["moment_evidence"]["text"] == "Fictional reportable caption" and item["can_remove_moment"]
    assert "votes" not in item["moment_evidence"] and "recipient_ids" not in item["moment_evidence"]
    def other_campus_admin(db):
        user = db.get(User, outsider_id)
        user.is_admin = True
        user.campus_id = db.query(Campus.id).filter(Campus.id != db.get(User, author_id).campus_id).first()[0]
    change_db(other_campus_admin)
    assert client.head(evidence, headers=outsider).status_code == 404
    ok(client.post(f"/api/v1/admin/reports/{report}/resolve", headers=moderator, json={
        "status": "action_taken", "moment_action": "restrict"}))
    assert client.get(url, headers=moderator).status_code == 404
    assert client.get(evidence, headers=moderator).status_code == 404
    assert len(notices(client, author)) == 1
    archived = publish(client, author, kind="photo", photo_id=stage(client, author), text="Fictional archive keeps the caption.")
    expire(archived)
    counts = change_db(lambda db: run_retention_cleanup(db, now=utcnow()))
    assert counts["moments_expired"] == 1
    private = ok(client.get(BASE + "/mine", headers=author))["archive"][0]
    assert private["text"] == "Fictional archive keeps the caption." and "photo" not in private
    assert not change_db(lambda db: db.query(MomentMedia).filter_by(moment_id=archived).count())
    ok(client.patch(BASE + "/settings", headers=author, json={"archive": False}))
    assert not ok(client.get(BASE + "/mine", headers=author))["archive"]
    next_id = publish(client, author)
    assert client.delete("/api/v1/profile/me", headers=author).status_code == 204
    assert detail(client, moderator, next_id).status_code == 404
    assert not change_db(lambda db: db.query(Moment).filter_by(author_id=author_id).count())
    assert not change_db(lambda db: db.get(MomentReport, report))
