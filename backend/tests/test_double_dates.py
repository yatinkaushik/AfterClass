from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest
from PIL import Image

from app.api.v1 import double_dates as dd
from app.core.config import DEFAULT_STORAGE_DIR, settings
from app.core.database import engine
from app.models import Campus, Match, Notification, User
from app.models.double_dates import DoubleDateNotice, Group, GroupMember, GroupMessage, GroupVoice, PairSeat, VibeAnswer
from app.services.chat import utcnow
from app.services.double_date_content import PLAN_MENUS, STARTERS
from app.services.retention import run_retention_cleanup
from test_api import _login, client
from test_enhanced_chat import change_db, wav

BASE = "/api/v1/double-dates"
INBOX = "/api/v1/notifications"
HANDLES = ("aarav.cse", "rohan.ai", "meera.arch", "ananya.ece", "kabir.biotech")


def ask(client, method, endpoint, actor, data=None):
    return client.request(method, BASE + endpoint, headers=actor, json=data)


def ok(response):
    assert response.is_success, response.text
    return response.json() if response.content else None


def get_id(client, actor):
    return ok(client.get("/api/v1/profile/me", headers=actor))["user_id"]


@pytest.fixture
def people(client):
    actors = [_login(client, handle + "@demo.afterclass.example") for handle in HANDLES]
    ids = [get_id(client, actor) for actor in actors]

    def compatible(db):
        for uid in ids:
            profile = db.get(User, uid).profile
            profile.is_incognito = False
            profile.exclude_same_year = False
            profile.exclude_same_department = False
            profile.interested_in_json = ["all"]
            profile.discovery_json = {}
    change_db(compatible)
    return actors


def pair(client, a, b):
    invite = ok(ask(client, "POST", "/invitations", a))
    pending = ok(ask(client, "POST", "/invitations/claim", b, {"code": invite["code"]}))
    assert pending["incoming"] and code_is_private(pending)
    accepted = ok(ask(client, "POST", "/invitations/" + pending["id"] + "/accept", b))
    return accepted["pair_id"]


def code_is_private(data):
    return set(data) <= {"id", "incoming", "claimed", "expires_at"}


def profile(client, a, b, name, *, base=None, photo=None):
    draft = ok(ask(client, "PUT", "/pair/profile", a, {
        "name": name, "intro": "We like quick board games and a long coffee break.", "interests": ["Board games", "Coffee"],
        "activities": ["Coffee", "Trivia night"], "availability": ["Weekends"], "prompts": {"talk": "Good cafés and short books"},
        "photo_id": photo, "base_version": base,
    }))
    v = draft["version"]
    assert not ok(ask(client, "POST", "/pair/profile/approve", b, {"version": v}))["published"]
    assert ok(ask(client, "POST", "/pair/profile/approve", a, {"version": v}))["published"]
    return v


@pytest.fixture
def pairs(client, people):
    a, b, c, d, _ = people
    one = pair(client, a, b)
    two = pair(client, c, d)
    left = profile(client, a, b, "Weekend Bookmarks")
    right = profile(client, c, d, "Coffee Club")
    return one, two, left, right


def interest(client, actor, target, left, right, action):
    return ask(client, "POST", f"/pairs/{target}/interest", actor, {
        "own_version": left, "target_version": right, "action": action,
    })


def propose_group(client, people, pairs):
    a, b, c, d, _ = people
    one, two, left, right = pairs
    assert ok(interest(client, a, two, left, right, "propose"))["status"] == "proposed"
    assert ok(interest(client, b, two, left, right, "approve"))["status"] == "complete"
    assert ok(interest(client, c, one, right, left, "propose"))["status"] == "proposed"
    result = ok(interest(client, d, one, right, left, "approve"))
    assert result["status"] == "group"
    gid = "/groups/" + result["group_id"]
    revision = ok(ask(client, "GET", gid, a))["revision"]
    return gid, revision


def consent(client, actor, gid, revision, action="confirm"):
    return ask(client, "POST", gid + "/consent", actor, {"action": action, "revision": revision})


@pytest.fixture
def room(client, people, pairs):
    gid, rev = propose_group(client, people, pairs)
    for actor in people[:4]:
        result = ok(consent(client, actor, gid, rev))
    assert result["status"] == "active"
    return gid


def socket_headers(auth):
    return {"origin": "http://localhost:5173", "cookie": f"afterclass_session={auth['Authorization'].split()[1]}"}


def notices(client, actor):
    return [row for row in ok(client.get(INBOX, headers=actor)) if row["type"] == "double_date"]


def test_invitation_claim_revocation_expiry_escape_and_duplicate_membership(client, people, monkeypatch):
    a, b, c, d, outsider = people
    now = utcnow()
    monkeypatch.setattr(dd, "utcnow", lambda: now)
    row = ok(ask(client, "POST", "/invitations", a))
    assert len(row["code"]) == 43
    assert ask(client, "POST", "/invitations/claim", a, {"code": row["code"]}).status_code == 404
    foreign = get_id(client, outsider)
    previous = change_db(lambda db: db.get(User, foreign).campus_id)
    change_db(lambda db: setattr(db.get(User, foreign), "campus_id", db.query(Campus.id).filter(Campus.id != previous).first()[0]))
    assert ask(client, "POST", "/invitations/claim", outsider, {"code": row["code"]}).status_code == 404
    got = ok(ask(client, "POST", "/invitations/claim", b, {"code": row["code"]}))
    assert code_is_private(got)
    assert ask(client, "POST", "/invitations/claim", c, {"code": row["code"]}).status_code == 404
    assert ask(client, "POST", "/invitations/" + row["id"] + "/accept", c).status_code == 404
    assert notices(client, b)[0]["title"] == "Double Date pair invitation"
    ok(ask(client, "POST", "/invitations/" + row["id"] + "/withdraw", a))
    assert not notices(client, b)
    assert ask(client, "POST", "/invitations/claim", b, {"code": row["code"]}).status_code == 404

    expired = ok(ask(client, "POST", "/invitations", a))
    now += timedelta(hours=settings.DOUBLE_DATE_INVITE_HOURS + 1)
    assert ask(client, "POST", "/invitations/claim", b, {"code": expired["code"]}).status_code == 404
    row = ok(ask(client, "POST", "/invitations", a))
    ok(ask(client, "POST", "/invitations/claim", b, {"code": row["code"]}))
    other = ok(ask(client, "POST", "/invitations", c))
    ok(ask(client, "POST", "/invitations/claim", b, {"code": other["code"]}))
    with ThreadPoolExecutor(max_workers=2) as pool:
        codes = list(pool.map(lambda invite: ask(client, "POST", "/invitations/" + invite["id"] + "/accept", b).status_code,
                              (row, other)))
    assert sorted(codes) == [200, 404]
    assert change_db(lambda db: db.query(PairSeat).count()) == 2
    assert ask(client, "POST", "/invitations", b).status_code == 409
    saved = row if codes[0] == 200 else other
    assert ask(client, "POST", "/invitations/claim", d, {"code": saved["code"]}).status_code == 404
    assert ask(client, "POST", "/invitations/" + saved["id"] + "/accept", b).status_code == 404
    client.cookies.clear()
    assert ask(client, "POST", "/invitations/claim", {}, {"code": saved["code"]}).status_code == 401


def test_profile_exact_approval_and_photo_access(client, people):
    a, b, c, d, outsider = people
    left = pair(client, a, b)
    right = pair(client, c, d)
    profile(client, a, b, "Campus Café")
    buffer = BytesIO()
    Image.new("RGB", (320, 180), (20, 60, 128)).save(buffer, "PNG")
    photo_endpoint = BASE + "/pair/photos"
    bad = client.post(photo_endpoint, headers={**c, "Content-Type": "image/png"}, content=b"not-an-image")
    assert bad.status_code == 400
    image = ok(client.post(photo_endpoint, headers={**c, "Content-Type": "image/png"}, content=buffer.getvalue()))
    url = f"/uploads/double-dates/pairs/{right}/photo/{image['id']}"
    draft = ok(ask(client, "PUT", "/pair/profile", d, {
        "name": "Library Team", "intro": "We bring snacks to the campus quiz every weekend.",
        "photo_id": image["id"],
    }))
    assert client.get(url, headers=d).is_success
    assert client.get(url, headers=a).status_code == 404
    assert client.get(url, headers=outsider).status_code == 404
    assert not ok(ask(client, "POST", "/pair/profile/approve", c, {"version": draft["version"]}))["published"]
    changed = ok(ask(client, "PUT", "/pair/profile", c, {
        "name": "Quiet Library Team", "intro": "We have a different introduction to review.", "base_version": draft["version"],
        "photo_id": image["id"],
    }))
    assert ask(client, "POST", "/pair/profile/approve", d, {"version": draft["version"]}).status_code == 409
    assert ask(client, "POST", "/pair/profile/approve", outsider, {"version": changed["version"]}).status_code == 404
    assert ask(client, "GET", "/pairs/" + right, a).status_code == 404
    assert not ok(ask(client, "POST", "/pair/profile/approve", d, {"version": changed["version"]}))["published"]
    assert ok(ask(client, "POST", "/pair/profile/approve", c, {"version": changed["version"]}))["published"]
    item = ok(ask(client, "GET", "/pairs/" + right, b))
    assert item["photo_id"] == image["id"] and item["name"] == "Quiet Library Team"
    assert set(item["members"][0]) == {"id", "name", "interests", "avatar"}
    media = client.get(url, headers=a)
    assert media.is_success and media.headers["content-type"] == "image/webp"
    assert media.headers["cache-control"] == "private, no-store"
    assert client.head(url, headers=b).headers["content-length"] == str(len(media.content))
    assert client.get(url, headers={**a, "Sec-Fetch-Site": "cross-site"}).status_code == 404
    client.cookies.clear()
    assert client.get(url).status_code == 401
    assert ask(client, "DELETE", "/pair/photos/" + image["id"], d).status_code == 204
    assert client.get(url, headers=a).status_code == 404
    assert ask(client, "GET", "/pairs/" + right, a).status_code == 404
    own = ok(ask(client, "GET", "", c))["pair"]
    assert own["draft"]["photo_id"] is None and own["published"] is None


def test_discovery_checks_all_four_and_preserves_private_bookmarks(client, people, pairs):
    a, b, c, d, outsider = people
    left, right, _, _ = pairs
    assert ask(client, "GET", "/pairs/" + right, outsider).status_code == 404
    ready = ok(ask(client, "GET", "/discover", a))["items"]
    assert [card["id"] for card in ready] == [right] and ready[0]["shared"] == ["Board games", "Coffee"]
    assert "score" not in ready[0]
    assert ask(client, "PUT", "/pairs/" + right + "/bookmark", a, {"action": "save"}).status_code == 204
    assert len(ok(ask(client, "GET", "/discover?saved=true", a))["items"]) == 1
    assert ok(ask(client, "GET", "/discover?saved=true", b))["items"] == []
    assert ask(client, "PUT", "/pairs/" + right + "/bookmark", a, {"action": "pass"}).status_code == 204
    assert ok(ask(client, "GET", "/discover", a))["items"] == []
    assert len(ok(ask(client, "GET", "/discover", b))["items"]) == 1
    uid = get_id(client, d)
    change_db(lambda db: setattr(db.get(User, uid).profile, "discovery_json", {
        "matching": {"food": {"mode": "dealbreaker", "values": ["Vegetarian"]}},
    }))
    assert ok(ask(client, "GET", "/discover", b))["items"] == []
    assert ask(client, "GET", "/pairs/" + right, b).status_code == 404
    change_db(lambda db: setattr(db.get(User, uid).profile, "discovery_json", {}))
    assert ask(client, "PATCH", "/pair/visibility", d, {"paused": True}).is_success
    assert ask(client, "GET", "/pairs/" + right, b).status_code == 404
    assert ask(client, "PATCH", "/pair/visibility", c, {"paused": False}).is_success
    old = change_db(lambda db: db.get(User, uid).campus_id)
    change_db(lambda db: setattr(db.get(User, uid), "campus_id", db.query(Campus.id).filter(Campus.id != old).first()[0]))
    assert ask(client, "GET", "/pairs/" + right, b).status_code == 404


def test_incomplete_interest_and_private_votes_never_reach_other_pair(client, people, pairs):
    a, b, c, d, outsider = people
    _, two, left, right = pairs
    with client.websocket_connect("/api/v1/auth/ws", headers=socket_headers(c)) as socket:
        ok(interest(client, a, two, left, right, "propose"))
        socket.send_json({"type": "ping"})
        assert socket.receive_json() == {"type": "pong"}
        assert ok(ask(client, "GET", "", c))["interests"] == []
        assert not any("expressed interest" in row["title"] for row in notices(client, c))
        ok(interest(client, b, two, left, right, "decline"))
        socket.send_json({"type": "ping"})
        assert socket.receive_json() == {"type": "pong"}
    assert ask(client, "POST", f"/pairs/{two}/interest", a, {
        "action": "approve", "own_version": left, "target_version": right, "user_id": get_id(client, b),
    }).status_code == 422
    assert ask(client, "GET", "/discover", outsider).status_code == 404


def test_four_independent_confirmations_atomic_and_no_individual_match(client, people, pairs):
    a, b, c, d, outsider = people
    old = change_db(lambda db: db.query(Match).count())
    gid, version = propose_group(client, people, pairs)
    assert ask(client, "GET", gid, outsider).status_code == 404
    assert ask(client, "GET", gid + "/messages", a).status_code == 404
    assert ask(client, "POST", gid + "/messages", a, {"content": "Before consent", "client_id": str(uuid4())}).status_code == 404
    assert consent(client, a, gid, "999:999").status_code == 409
    assert ok(consent(client, a, gid, version))["status"] == "pending"
    assert not ok(ask(client, "GET", gid, c))["confirmed"]
    assert "confirmations" not in ok(ask(client, "GET", gid, c))
    assert ok(consent(client, a, gid, version, "withdraw"))["status"] == "pending"
    assert not ok(ask(client, "GET", gid, a))["confirmed"]
    with ThreadPoolExecutor(max_workers=4) as pool:
        outcomes = list(pool.map(lambda actor: ok(consent(client, actor, gid, version))["status"], (a, b, c, d)))
    assert sorted(outcomes) == ["active", "pending", "pending", "pending"]
    assert ok(consent(client, a, gid, version))["status"] == "active"
    assert change_db(lambda db: db.query(Group).filter_by(status="active").count()) == 1
    assert change_db(lambda db: db.query(GroupMember).count()) == 4
    assert change_db(lambda db: db.query(Match).count()) == old


def test_publication_pins_review_and_decline_closes_neutrally(client, people, pairs):
    a, b, c, d, _ = people
    one, two, first, second = pairs
    gid, rev = propose_group(client, people, pairs)
    ok(consent(client, b, gid, rev))
    new = profile(client, a, b, "A different published pair profile", base=first)
    assert consent(client, c, gid, rev).status_code == 404
    assert ok(ask(client, "GET", "", c))["groups"] == [{"id": gid.split("/")[-1], "status": "closed"}]
    new_gid, next_rev = propose_group(client, people, (one, two, new, second))
    assert new_gid != gid and next_rev != rev
    assert ok(consent(client, c, new_gid, next_rev, "decline"))["status"] == "closed"
    assert ask(client, "GET", new_gid, a).status_code == 404
    assert {row["title"] for row in notices(client, a) if "closed" in row["title"]} == {"Double Date closed"}


def send(client, actor, gid, text, **extra):
    return ask(client, "POST", gid + "/messages", actor, {"content": text, "client_id": str(uuid4()), **extra})


def test_chat_cross_scope_reply_search_reaction_edit_and_deletion(client, people, room):
    a, b, c, d, outsider = people
    initial = "Temporary fictional group draft"
    key = str(uuid4())
    msg = ok(send(client, a, room, initial, client_id=key))
    assert ok(send(client, a, room, initial, client_id=key))["id"] == msg["id"]
    assert send(client, a, room, "other text", client_id=key).status_code == 409
    assert ask(client, "GET", room + "/messages", outsider).status_code == 404
    assert send(client, outsider, room, "Intrusion").status_code == 404
    assert send(client, b, room, "wrong group message", reply_to_id=99999).status_code == 404
    uri = room + "/messages/" + str(msg["id"])
    answer = ok(send(client, b, room, "A reply to that", reply_to_id=msg["id"]))
    assert answer["reply"]["text"] == initial
    assert ask(client, "PATCH", uri, c, {"content": "Not my message"}).status_code == 404
    edited = ok(ask(client, "PATCH", uri, a, {"content": "Corrected group draft"}))
    assert edited["edited"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda actor: ok(ask(client, "PUT", uri + "/reaction", actor, {"emoji": "heart"})), (c, d)))
    assert ok(ask(client, "GET", uri, b))["reactions"] == [{"emoji": "heart", "count": 2, "mine": False}]
    assert ask(client, "DELETE", uri, c).status_code == 204
    assert ask(client, "GET", uri, c).status_code == 404
    assert ok(ask(client, "GET", uri, d))["content"] == "Corrected group draft"
    views = ok(ask(client, "GET", room + "/messages", c))["messages"]
    assert next(row for row in views if row["id"] == answer["id"])["reply"]["available"] is False
    assert ok(ask(client, "GET", room + "/messages?q=Corrected", c))["messages"] == []
    assert ask(client, "DELETE", uri + "?everyone=true", b).status_code == 404
    assert ask(client, "DELETE", uri + "?everyone=true", a).status_code == 204
    assert ok(ask(client, "GET", uri, d))["deleted"] and not ok(ask(client, "GET", uri, d))["reactions"]
    assert ok(ask(client, "GET", room + "/messages?q=Corrected", d))["messages"] == []
    assert ask(client, "PATCH", uri, a, {"content": "restore"}).status_code == 404
    assert all("Corrected" not in row["body"] and initial not in row["body"] for row in notices(client, b))


def test_group_voice_and_photo_urls_reauthorize_after_leaving(client, people, room):
    a, b, c, d, outsider = people
    uri = BASE + room + "/voice?client_id=" + str(uuid4())
    signed = {**a, "Content-Type": "audio/wav"}
    assert client.post(uri, headers=signed, content=b"not a wave").status_code == 422
    row = ok(client.post(uri, headers=signed, content=wav()))
    url = row["voice_url"]
    assert row["duration_ms"] == 100
    assert client.get(url, headers=outsider).status_code == 404
    client.cookies.clear()
    assert client.get(url).status_code == 401
    part = client.get(url, headers={**b, "Range": "bytes=0-43"})
    assert part.status_code == 206 and part.content == wav()[:44]
    assert client.head(url, headers=c).headers["cache-control"] == "private, no-store"
    assert ask(client, "DELETE", room + f"/messages/{row['id']}", c).status_code == 204
    assert client.get(url, headers=c).status_code == 404
    assert client.get(url, headers=b).is_success
    assert ask(client, "DELETE", room, d).status_code == 204
    for actor in (a, b, c, d):
        assert client.get(url, headers=actor).status_code == 404
        assert ask(client, "GET", room + "/messages", actor).status_code == 404
    assert change_db(lambda db: db.query(GroupVoice).count()) == 0


def test_vibe_secret_before_fourth_answer_websocket_and_export(client, people, room):
    a, b, c, d, outsider = people
    vibe = ok(ask(client, "POST", room + "/vibes", a))
    assert len(vibe["questions"]) == len({row["id"] for row in vibe["questions"]}) == 5
    action = room + "/vibes/" + vibe["id"]
    assert ask(client, "PUT", action, outsider, {"answers": [0, 0, 0, 0, 0]}).status_code == 404
    assert ask(client, "PUT", action, a, {"answers": [True, 0, 0, 0, 0]}).status_code == 422
    with client.websocket_connect("/api/v1/auth/ws", headers=socket_headers(d)) as peer:
        with client.websocket_connect("/api/v1/auth/ws", headers=socket_headers(outsider)) as stranger:
            for actor in (a, b, c):
                response = ok(ask(client, "PUT", action, actor, {"answers": [1, 1, None, 1, 1]}))
                assert "results" not in response
            peer.send_json({"type": "ping"})
            assert peer.receive_json() == {"type": "pong"}
            visible = ok(ask(client, "GET", room + "/activities", d))["vibe"]
            assert visible["answered"] is False and "results" not in visible and "your_answers" not in visible
            assert not ok(client.get("/api/v1/profile/export", headers=d))["double_dates"]["vibe_answers"]
            result = ok(ask(client, "PUT", action, d, {"answers": [0, None, None, 0, 1]}))
            assert result["status"] == "revealed" and len(result["results"]["participants"]) == 4
            assert result["results"]["summary"][2]["skipped"] == 4
            assert peer.receive_json() == {"type": "double_dates_changed", "payload": {}}
            assert peer.receive_json() == {"type": "notification", "payload": {}}
            stranger.send_json({"type": "ping"})
            assert stranger.receive_json() == {"type": "pong"}
    assert ask(client, "PUT", action, c, {"answers": [0, 0, 0, 0, 0]}).status_code == 409
    assert len(STARTERS) >= 30 and len(set(STARTERS)) == len(STARTERS)
    new = ok(ask(client, "POST", room + "/vibes", a))
    assert not {q["id"] for q in new["questions"]} & {q["id"] for q in vibe["questions"]}
    assert ask(client, "DELETE", room + "/vibes/" + new["id"], b).status_code == 204


def plan_action(client, actor, uri, action, version, **extra):
    return ask(client, "POST", uri + "/actions", actor, {"action": action, "version": version, **extra})


def test_four_plan_approvals_and_firm_conflict_preserve_exact_version(client, people, room):
    a, b, c, d, _ = people
    plan = ok(ask(client, "POST", room + "/plans", a))
    uri = room + "/plans/" + plan["id"]
    default = {key: {"option": values[0], "strict": False} for key, values in PLAN_MENUS.items()}
    mine = {**default, "activity": {"option": "Coffee", "strict": True}}
    theirs = {**default, "activity": {"option": "Badminton", "strict": True}}
    for actor, choices in [(a, mine), (b, theirs), (c, default)]:
        own = ok(ask(client, "PUT", uri + "/preferences", actor, {"version": 0, "choices": choices}))
        assert own["proposal"] is None
    unseen = ok(ask(client, "GET", room + "/activities", d))["plan"]
    assert unseen["your_choices"] is None and unseen["proposal"] is None
    assert ok(client.get("/api/v1/profile/export", headers=d))["double_dates"]["plan_preferences"] == []
    latest = ok(ask(client, "PUT", uri + "/preferences", d, {"version": 0, "choices": default}))
    assert latest["proposal"]["categories"]["activity"]["firm_conflict"]
    assert plan_action(client, a, uri, "approve", latest["version"]).status_code == 409
    theirs["activity"]["strict"] = False
    current = ok(ask(client, "PUT", uri + "/preferences", b, {"version": latest["version"], "choices": theirs}))
    assert current["proposal"]["categories"]["activity"]["alternatives"] == ["Coffee"]
    assert plan_action(client, b, uri, "approve", latest["version"]).status_code == 409
    ok(plan_action(client, a, uri, "approve", current["version"]))
    proposal = {key: values["suggestion"] for key, values in current["proposal"]["categories"].items()}
    assert plan_action(client, d, uri, "revise", current["version"], choices={**proposal, "activity": "Badminton"}).status_code == 409
    assert plan_action(client, d, uri, "revise", current["version"], choices=proposal, venue="My hostel room", public_venue=True).status_code == 422
    assert plan_action(client, d, uri, "revise", current["version"], choices=proposal, venue="Campus café").status_code == 422
    revised = ok(plan_action(client, d, uri, "revise", current["version"], choices=proposal, venue="Campus café", public_venue=True))
    assert not ok(ask(client, "GET", room + "/activities", a))["plan"]["approved_by_you"]
    assert plan_action(client, a, uri, "share", revised["version"]).status_code == 409
    for actor in (a, b, c):
        assert ok(plan_action(client, actor, uri, "approve", revised["version"]))["status"] == "proposed"
    ok(plan_action(client, a, uri, "withdraw", revised["version"]))
    assert ok(plan_action(client, d, uri, "approve", revised["version"]))["status"] == "proposed"
    assert ok(plan_action(client, a, uri, "approve", revised["version"]))["status"] == "agreed"
    saved = ok(plan_action(client, d, uri, "share", revised["version"]))
    assert saved["saved"] and saved["shared_at"]
    assert ok(ask(client, "GET", room + "/activities", b))["saved"][0]["proposal"]["venue"] == "Campus café"
    assert ok(plan_action(client, c, uri, "cancel", revised["version"]))["status"] == "cancelled"
    assert ok(ask(client, "GET", room + "/activities", a))["saved"] == []


def test_mute_archive_validation_and_neutral_block_closure(client, people, room):
    a, b, c, d, _ = people
    assert ask(client, "PATCH", room + "/preferences", b, {"muted": True}).status_code == 204
    assert client.put(INBOX + "/preferences", headers=c, json={"double_date": False}).is_success
    assert ask(client, "PATCH", room + "/preferences", d, {"archived": True}).status_code == 204
    for _ in range(2):
        ok(send(client, a, room, "Private tabletop group discussion"))
    for actor in (b,c,d):
        assert not notices(client, actor)
    assert ask(client, "GET", room + "/messages", d).is_success
    assert ask(client, "PATCH", room + "/preferences", d, {"archived": False}).status_code == 204
    ok(send(client, a, room, "A new message"))
    ok(send(client, a, room, "Only one unread notice"))
    seen = notices(client, d)
    assert len(seen) == 1 and seen[0]["title"] == "New Double Date message"
    assert "Only one unread" not in seen[0]["body"]
    target = get_id(client, b)
    assert client.post(f"/api/v1/safety/block/{target}", headers=c).is_success
    assert ask(client, "GET", room, d).status_code == 404
    assert ask(client, "GET", room + "/messages", b).status_code == 404
    assert change_db(lambda db: db.query(GroupMessage).count()) == 0
    assert notices(client, d)[0]["title"] == "Double Date closed"
    assert get_id(client, a)


def test_suspension_and_dissolution_close_without_membership_shrink(client, people, room):
    admin, b, c, d, _ = people
    target = get_id(client, c)
    response = client.post(f"/api/v1/admin/users/{target}/toggle-suspend", headers=admin)
    assert response.is_success, response.text
    assert ask(client, "GET", room, b).status_code == 404
    assert ask(client, "GET", room, c).status_code == 401
    assert change_db(lambda db: db.query(GroupMember).count()) == 4
    assert ok(ask(client, "GET", "", d))["pair"] is None
    assert ask(client, "DELETE", "/pair", admin).status_code == 204
    assert not ok(ask(client, "GET", "", b))["pair"]


def test_deletion_and_retention_clean_game_state_and_isolated_storage(client, people, room, tmp_path):
    a, b, c, d, _ = people
    assert Path(engine.url.database).parent != DEFAULT_STORAGE_DIR
    assert change_db(lambda db: Path(db.get_bind().url.database).parent) == tmp_path
    first = ok(send(client, a, room, "A message kept for the retention check"))
    old = utcnow() - timedelta(days=settings.DOUBLE_DATE_RETENTION_DAYS + 5)
    change_db(lambda db: setattr(db.get(GroupMessage, first["id"]), "created_at", old))
    assert change_db(lambda db: run_retention_cleanup(db))["dd_messages"] == 1
    assert ok(ask(client, "GET", room + "/messages", d))["messages"] == []
    vibe = ok(ask(client, "POST", room + "/vibes", a))
    ok(ask(client, "PUT", room + "/vibes/" + vibe["id"], b, {"answers": [None] * 5}))
    assert client.delete("/api/v1/profile/me", headers=b).status_code == 204
    for model in (Group, GroupMember, VibeAnswer, GroupMessage):
        assert change_db(lambda db: db.query(model).count()) == 0
    assert ask(client, "GET", room, c).status_code == 404
    assert ask(client, "GET", room + "/activities", d).status_code == 404
    assert change_db(lambda db: db.query(Match).count()) >= 1
