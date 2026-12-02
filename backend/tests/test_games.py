from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from app.api.v1 import games as game_api
from app.core.config import DEFAULT_STORAGE_DIR, settings
from app.core.database import engine
from app.models import Campus, Match, Notification, User
from app.models.chat import ChatReportEvidence
from app.models.games import Game, GameNotice, GameOperation, GameSubmission
from app.services.chat import utcnow
from app.services.game_content import question_bank
from app.services.retention import run_retention_cleanup
from test_api import _login, client
from test_campus_hub import DEMO_EVENT, ROOT, STUDY, post_request, publish, user_id
from test_enhanced_chat import change_db, pair

API = "/api/v1"


def invite(client, path, who, kind, rounds=5, **extra):
    return client.post(path, headers=who, json={"kind": kind, "rounds": rounds, "client_id": str(uuid4()), **extra})


def act(client, path, who, action, number=1, data=None, **extra):
    return client.post(path + "/actions", headers=who, json={
        "action": action, "round": number, "client_id": str(uuid4()), "data": data or {}, **extra,
    })


def accepted(client, path, author, guest, kind, rounds=5):
    response = invite(client, path, author, kind, rounds)
    assert response.is_success, response.text
    game_path = path + "/" + response.json()["id"]
    ok(act(client, game_path, guest, "accept"))
    assert ok(act(client, game_path, author, "start"))["status"] == "active"
    return game_path


def ok(response):
    assert response.is_success, response.text
    return response.json()


@pytest.fixture()
def peers(client):
    author, guest, chat, match_id = pair(client)
    return author, guest, chat, f"{API}/games/match/{match_id}"


def test_library_counts_and_campus_categories():
    for kind, minimum in (("vibe", 60), ("rapid", 50), ("rather", 50)):
        items = question_bank(kind, False)
        assert len(items) >= minimum and len({question["id"] for question in items}) == len(items)
        assert all(question["id"].strip() == question["id"] and " " not in question["id"] for question in items)
    assert len({row["category"] for row in question_bank("vibe", False)}) == 10
    assert {bool(question["options"]) for question in question_bank("rapid", False)} == {False, True}
    assert {question["category"] for kind in ("rapid", "rather") for question in question_bank(kind, True)}.isdisjoint({"Dating", "Dates"})


def test_invitation_transitions_idempotence_expiration_and_limits(client, peers, monkeypatch):
    a, b, _, base = peers
    monkeypatch.setattr(settings, "GAME_INVITES_PER_HOUR", 3)
    now = utcnow()
    monkeypatch.setattr(game_api, "utcnow", lambda: now)
    monkeypatch.setattr("app.security.rate_limit.datetime", SimpleNamespace(now=lambda _zone: now))
    key = str(uuid4())
    body = {"kind": "vibe", "rounds": 5, "client_id": key}
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: ok(client.post(base, headers=a, json=body)), range(2)))
    original, replay = results
    assert original["id"] == replay["id"]
    path = base + "/" + original["id"]
    assert ok(invite(client, base, a, "vibe"))["id"] == original["id"]
    assert invite(client, base, b, "vibe").status_code == 409
    assert act(client, path, a, "accept").status_code == 409
    assert act(client, path, a, "start").status_code == 409
    assert act(client, path, b, "withdraw").status_code == 409
    assert act(client, path, b, "reveal").status_code == 409
    assert ok(act(client, path, b, "decline"))["status"] == "declined"
    assert ok(act(client, path, b, "decline"))["status"] == "declined"
    assert invite(client, base, a, "vibe").status_code == 409
    second = ok(invite(client, base, a, "rather"))
    assert ok(act(client, base + "/" + second["id"], a, "withdraw"))["status"] == "withdrawn"
    expires = ok(invite(client, base, a, "rapid"))
    assert invite(client, base, a, "truths", 2).status_code == 429
    now += timedelta(hours=settings.GAME_INVITE_HOURS + 1)
    expired = base + "/" + expires["id"]
    assert act(client, expired, b, "accept").status_code == 409
    assert ok(client.get(expired, headers=b))["status"] == "expired"
    assert ok(invite(client, base, a, "rapid"))["id"] != expires["id"]
    monkeypatch.setattr(settings, "GAME_MAX_ACTIVE", 1)
    assert invite(client, base, a, "date", 1).status_code == 409


@pytest.mark.parametrize(("kind", "count"), [("vibe", 5), ("rather", 10)])
def test_shared_choices_skips_concurrent_reveal_and_replay(client, peers, kind, count):
    a, b, _, base = peers
    path = accepted(client, base, a, b, kind, count)
    game = ok(client.get(path, headers=a))
    ids = [row["id"] for row in game["questions"]]
    assert len(set(ids)) == count
    assert "your_answers" in game
    for question in ids[:-1]:
        ok(act(client, path, a, "submit", data={"question_id": question, "value": 0}))
        ok(act(client, path, b, "submit", data={"question_id": question, "value": 0}))
    view = ok(client.get(path, headers=b))
    assert "result" not in view and "other_answers" not in view
    assert act(client, path, a, "reveal").status_code == 409
    requests = [(a, 0), (b, None)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        both = list(pool.map(lambda row: ok(act(client, path, row[0], "submit",
                                                data={"question_id": ids[-1], "value": row[1]})), requests))
    assert {row["status"] for row in both} == {"active", "ready"}
    with ThreadPoolExecutor(max_workers=2) as pool:
        reveal = list(pool.map(lambda actor: act(client, path, actor, "reveal"), (a, b)))
    assert sorted(row.status_code for row in reveal) == [200, 409]
    revealed = ok(client.get(path, headers=a))["result"]
    assert revealed["shared"] == revealed["compared"] == count - 1
    assert revealed["questions"][-1]["skipped"]
    alerts = [notice for user in (a, b) for notice in ok(client.get(API + "/notifications", headers=user))
              if notice["title"] == "Game answers are ready to reveal"]
    assert len(alerts) == 1
    assert client.delete(path + "/history", headers=a).status_code == 204
    assert client.get(path, headers=a).status_code == 404
    assert client.get(path, headers=b).is_success
    assert not any(item["id"] == game["id"] for item in ok(client.get(base, headers=a))["history"])
    new = ok(invite(client, base, b, kind, count, replay_of=game["id"]))
    assert new["id"] != game["id"]
    new_path = base + "/" + new["id"]
    ok(act(client, new_path, a, "accept"))
    new_game = ok(act(client, new_path, b, "start"))
    assert not set(ids) & {question["id"] for question in new_game["questions"]}


def test_rapid_fire_private_resumption_retry_validation_reports_and_socket(client, peers, monkeypatch):
    a, b, _, base = peers
    monkeypatch.setattr("app.services.game_content.SystemRandom", lambda: SimpleNamespace(shuffle=lambda _: None))
    path = accepted(client, base, a, b, "rapid")
    game = ok(client.get(path, headers=a))
    question = game["questions"][0]
    assert not question["options"]
    secret = "My unpublished collection of sunshine bookmarks"
    digest_key = str(uuid4())
    data = {"question_id": question["id"], "value": secret}
    assert act(client, path, a, "submit", data={**data, "value": "x" * 161}).status_code == 422
    assert act(client, path, a, "submit", data={**data, "value": "send nudes"}).status_code == 422
    assert act(client, path, a, "submit", data={**data, "on_behalf_of": 7}).status_code == 422
    assert client.post(path + "/actions", headers=a, content=b"x" * 8193).status_code == 413

    def headers(auth):
        return {"origin": "http://localhost:5173", "cookie": f"afterclass_session={auth['Authorization'].split()[1]}"}

    with client.websocket_connect(API + "/auth/ws", headers=headers(b)) as guest_socket:
        with client.websocket_connect(API + "/auth/ws", headers=headers(a)) as author_socket:
            first = ok(act(client, path, a, "submit", data=data, client_id=digest_key))
            assert author_socket.receive_json() == {"type": "games_changed", "payload": {}}
            guest_socket.send_json({"type": "ping"})
            assert guest_socket.receive_json() == {"type": "pong"}
            assert ok(act(client, path, a, "submit", data=data, client_id=digest_key)) == first
            assert act(client, path, a, "submit", data={**data, "value": "A different answer"}, client_id=digest_key).status_code == 409
            assert act(client, path, a, "submit", data=data).status_code == 409
            for endpoint in (path, base, API + "/notifications", API + "/profile/export/games"):
                response = client.get(endpoint, headers=b)
                assert response.is_success and secret not in response.text
            assert ok(client.get(path, headers=a))["your_answers"][question["id"]] == secret
            assert client.post(path + "/report", headers=b, json={"category": "other", "details": "Please review this game."}).status_code == 204
            assert change_db(lambda db: db.query(ChatReportEvidence).count()) == 0
            for row in game["questions"][1:]:
                ok(act(client, path, a, "submit", data={"question_id": row["id"], "value": None}))
                assert author_socket.receive_json() == {"type": "games_changed", "payload": {}}
            for row in game["questions"]:
                ok(act(client, path, b, "submit", data={"question_id": row["id"], "value": None}))
                assert guest_socket.receive_json() == {"type": "games_changed", "payload": {}}
            assert author_socket.receive_json() == {"type": "games_changed", "payload": {}}
            assert author_socket.receive_json() == {"type": "notification", "payload": {}}
            assert secret not in client.get(path, headers=b).text
            assert secret in act(client, path, b, "reveal").text
            assert guest_socket.receive_json() == {"type": "games_changed", "payload": {}}
            assert author_socket.receive_json() == {"type": "games_changed", "payload": {}}
            assert author_socket.receive_json() == {"type": "notification", "payload": {}}
            assert secret not in client.get(API + "/notifications", headers=a).text
            assert secret not in client.get(API + "/notifications", headers=b).text


def test_two_truths_alternates_and_shows_lie_only_after_reveal(client, peers):
    a, b, _, base = peers
    path = accepted(client, base, a, b, "truths", 2)
    answer = {"statements": ["I built a model raft", "I can juggle three oranges", "I learned to knit last summer"],
              "lie": 1, "explanation": "I lose count after two oranges"}
    assert act(client, path, b, "submit", data=answer).status_code == 409
    ok(act(client, path, a, "submit", data=answer))
    guess_view = ok(client.get(path, headers=b))
    assert guess_view["visible_prompt"] == {"statements": answer["statements"]}
    assert "your_answer" not in guess_view and not guess_view["rounds"]
    assert answer["explanation"] not in json.dumps(guess_view)
    ok(act(client, path, b, "submit", data={"guess": 2}))
    assert act(client, path, a, "submit", data=answer).status_code == 409
    assert answer["explanation"] not in client.get(path, headers=b).text
    after = ok(act(client, path, b, "reveal"))
    assert after["round"] == 2 and after["you_author"] and after["your_turn"]
    assert after["rounds"][0]["answer"] == answer and after["rounds"][0]["guess"] == 2
    assert act(client, path, a, "submit", data={"guess": 1}).status_code == 409
    ok(act(client, path, b, "submit", 2, answer))
    ok(act(client, path, a, "submit", 2, {"guess": 1}))
    final = ok(act(client, path, a, "reveal", 2))
    assert final["status"] == "completed" and [row["guess"] for row in final["rounds"]] == [2, 1]


def test_favourite_custom_judgement_and_curated_choices(client, peers):
    a, b, _, base = peers
    path = accepted(client, base, a, b, "favourite", 2)
    secret = "The Lantern Clock Trio"
    ok(act(client, path, a, "submit", data={"category": "artist", "label": secret, "custom": True}))
    assert ok(client.get(path, headers=b))["visible_prompt"] == {"category": "artist", "custom": True}
    assert secret not in client.get(path, headers=b).text
    guess = "Lantern Club"
    ok(act(client, path, b, "submit", data={"guess": guess}))
    assert act(client, path, b, "reveal").status_code == 409
    assert ok(client.get(path, headers=a))["guess_for_review"] == guess
    assert "guess_for_review" not in ok(client.get(path, headers=b))
    ok(act(client, path, a, "submit", data={"judgement": "close"}))
    assert secret not in client.get(path, headers=b).text
    view = ok(act(client, path, a, "reveal"))
    assert view["rounds"][0]["judgement"] == "close" and view["rounds"][0]["answer"]["label"] == secret
    ok(act(client, path, b, "submit", 2, {"category": "season", "label": "Monsoon", "custom": False}))
    view = ok(client.get(path, headers=a))
    assert view["visible_prompt"] == {"category": "season", "custom": False}
    assert "label" not in view["visible_prompt"] and len(view["rounds"]) == 1
    ok(act(client, path, a, "submit", 2, {"guess": "Monsoon"}))
    assert ok(act(client, path, b, "reveal", 2))["rounds"][1]["judgement"] == "correct"


def test_date_conflicting_firm_preferences_and_revision_scoped_agreement(client, peers):
    a, b, _, base = peers
    path = accepted(client, base, a, b, "date", 1)
    game = ok(client.get(path, headers=a))
    choices = {menu["id"]: {"option": menu["options"][0], "strict": False} for menu in game["menus"]}
    mine = {**choices, "activity": {"option": "Coffee", "strict": True}}
    theirs = {**choices, "activity": {"option": "Badminton", "strict": True}}
    ok(act(client, path, a, "submit", data={"choices": mine}))
    assert "partner_choices" not in ok(client.get(path, headers=b))
    ok(act(client, path, b, "submit", data={"choices": theirs}))
    assert "plan" not in ok(client.get(path, headers=b))
    plan = ok(act(client, path, a, "reveal"))["plan"]
    assert plan["categories"][0]["suggested"] is None and not plan["categories"][0]["alternatives"]
    assert act(client, path, a, "confirm", plan_revision=plan["revision"]).status_code == 409
    theirs["activity"]["strict"] = False
    next_plan = ok(act(client, path, b, "refine", data={"choices": theirs}, plan_revision=plan["revision"]))["plan"]
    assert next_plan["categories"][0]["alternatives"] == ["Coffee"]
    assert act(client, path, b, "confirm", plan_revision=plan["revision"]).status_code == 409
    assert ok(act(client, path, b, "confirm", plan_revision=next_plan["revision"]))["status"] == "active"
    mine["mood"] = {"option": "Creative", "strict": False}
    updated = ok(act(client, path, a, "refine", data={"choices": mine}, plan_revision=next_plan["revision"]))["plan"]
    assert updated["confirmations"] == {"you": False, "partner": False}
    assert act(client, path, a, "share").status_code == 409
    ok(act(client, path, b, "confirm", plan_revision=updated["revision"]))
    complete = ok(act(client, path, a, "confirm", plan_revision=updated["revision"]))
    assert complete["status"] == "completed" and all(complete["plan"]["confirmations"].values())
    assert ok(act(client, path, a, "save"))["plan"]["saved"]
    assert ok(act(client, path, a, "share"))["shared_at"]
    assert ok(client.get(base, headers=b))["history"][0]["shared_at"]


def test_game_authorization_termination_block_and_suspension(client, peers):
    a, b, _, base = peers
    third = _login(client, "rohan.ai@demo.afterclass.example")
    a_id, b_id, third_id = [user_id(client, actor) for actor in (a, b, third)]
    path = accepted(client, base, a, b, "vibe")
    assert client.get(path, headers=third).status_code == 404
    assert act(client, path, third, "cancel").status_code == 404
    client.cookies.clear()
    assert client.get(path).status_code == 401
    assert client.post(base, json={"kind": "vibe", "rounds": 5}).status_code == 401
    assert client.get(base.replace("/match/", "/blind/"), headers=a).status_code == 404

    def other_match(db):
        match = Match(user1_id=min(a_id, third_id), user2_id=max(a_id, third_id), is_active=True)
        db.add(match)
        db.flush()
        return match.id

    other = change_db(other_match)
    assert client.get(f"{API}/games/match/{other}/{path.rsplit('/', 1)[1]}", headers=a).status_code == 404
    assert client.get(path, headers=a).headers["cache-control"] == "private, no-store"
    campus_id = change_db(lambda db: db.get(User, b_id).campus_id)
    change_db(lambda db: setattr(db.get(User, b_id), "campus_id", db.query(Campus.id).filter(Campus.id != campus_id).first()[0]))
    assert client.get(path, headers=a).status_code == 404
    change_db(lambda db: setattr(db.get(User, b_id), "campus_id", campus_id))
    change_db(lambda db: setattr(db.get(User, b_id), "is_suspended", True))
    assert client.get(path, headers=a).status_code == 404
    assert client.get(path, headers=b).status_code in {401, 403}
    change_db(lambda db: setattr(db.get(User, b_id), "is_suspended", False))
    block = client.post(f"{API}/safety/block/{b_id}", headers=a)
    assert block.is_success
    assert client.get(path, headers=b).status_code == 404
    assert change_db(lambda db: db.query(Game.status).filter_by(id=path.rsplit("/", 1)[1]).scalar()) == "cancelled"


def test_academic_consent_separation_and_end_connection(client):
    a = _login(client, "rohan.ai@demo.afterclass.example")
    b = _login(client, "kabir.biotech@demo.afterclass.example")
    b_id = user_id(client, b)
    publish(client, a, "study", STUDY)
    publish(client, b, "study", STUDY)
    before = change_db(lambda db: db.query(Match).count())
    request = ok(post_request(client, a, b_id, "study"))
    base = f"{API}/games/campus/{request['id']}"
    assert client.get(base, headers=a).status_code == 404
    assert invite(client, base, a, "rapid").status_code == 404
    ok(client.post(f"{ROOT}/requests/{request['id']}/accept", headers=b))
    assert {row["kind"] for row in ok(client.get(base, headers=b))["catalogue"]} == {"rapid", "rather"}
    for kind, count in [("vibe", 5), ("truths", 2), ("date", 1), ("favourite", 2)]:
        assert invite(client, base, a, kind, count).status_code == 404
    assert client.put(base + "/notifications", headers=b, json={"muted": True}).is_success
    path = accepted(client, base, a, b, "rapid")
    assert not any(row["type"] == "game" for row in ok(client.get(API + "/notifications", headers=b)))
    assert not any(row["category"] == "Dating" for row in ok(client.get(path, headers=a))["questions"])
    assert change_db(lambda db: db.query(Match).count()) == before
    ok(client.post(f"{ROOT}/requests/{request['id']}/end", headers=b))
    assert client.get(path, headers=a).status_code == 404
    assert act(client, path, b, "cancel").status_code == 404


def test_revocation_export_reporting_and_retention(client, peers):
    a, b, chat, base = peers
    assert client.patch(chat + "/settings", headers=b, json={"muted": True}).is_success
    cancel = accepted(client, base, a, b, "rapid")
    assert not any(notice["type"] == "game" for notice in ok(client.get(API + "/notifications", headers=b)))
    assert ok(act(client, cancel, a, "cancel"))["status"] == "cancelled"
    assert "your_answers" not in ok(client.get(cancel, headers=b))
    assert client.patch(chat + "/settings", headers=b, json={"muted": False, "archived": True}).is_success
    path = accepted(client, base, a, b, "truths", 2)
    assert not any(row["type"] == "game" for row in ok(client.get(API + "/notifications", headers=b)))
    assert client.put(API + "/notifications/preferences", headers=a, json={"game": False}).is_success
    secret = {"statements": ["I printed a comic", "I made a chess board", "I started a garden"], "lie": 1,
              "explanation": "Unrevealed private explanation"}
    ok(act(client, path, a, "submit", data=secret))
    assert secret["explanation"] in client.get(API + "/profile/export", headers=a).text
    assert secret["explanation"] not in client.get(API + "/profile/export/games", headers=b).text
    assert not any(row["type"] == "game" for row in ok(client.get(API + "/notifications", headers=a)))
    assert client.post(path + "/report", headers=b, json={"category": "other", "details": "Please review the submitted statements."}).status_code == 204
    evidence = change_db(lambda db: db.query(ChatReportEvidence.text).order_by(ChatReportEvidence.report_id.desc()).first()[0])
    assert secret["statements"][0] in evidence and secret["explanation"] not in evidence and "lie" not in evidence
    now = utcnow() + timedelta(days=settings.GAME_ACTIVE_DAYS + 1)
    cleanup = change_db(lambda db: run_retention_cleanup(db, now=now))
    assert cleanup["expired_games"] >= 1
    assert change_db(lambda db: db.query(GameSubmission).count()) == 0
    assert secret["explanation"] not in client.get(API + "/profile/export", headers=a).text
    later = now + timedelta(days=settings.GAME_HISTORY_DAYS + 1)
    assert change_db(lambda db: run_retention_cleanup(db, now=later))["deleted_games"] >= 2
    assert change_db(lambda db: db.query(GameOperation).count()) == 0


def test_campus_event_cancellation_revokes_game_answers_and_notifications(client):
    admin = _login(client, "aarav.cse@demo.afterclass.example")
    a = _login(client, "ananya.ece@demo.afterclass.example")
    b = _login(client, "rohan.ai@demo.afterclass.example")
    event = f"{ROOT}/events/{DEMO_EVENT}"
    for actor in (a, b):
        ok(client.put(event + "/interest", headers=actor, json={"intention": "friendship", "discoverable": True}))
    request = ok(post_request(client, a, user_id(client, b), "event", event_id=DEMO_EVENT))
    ok(client.post(f"{ROOT}/requests/{request['id']}/accept", headers=b))
    path = accepted(client, f"{API}/games/campus/{request['id']}", a, b, "rather")
    question = ok(client.get(path, headers=a))["questions"][0]["id"]
    ok(act(client, path, a, "submit", data={"question_id": question, "value": 0}))
    assert any(notice["type"] == "game" for notice in ok(client.get(API + "/notifications", headers=a)))
    assert ok(client.post(event + "/cancel", headers=admin))["status"] == "cancelled"
    for actor in (a, b):
        assert client.get(path, headers=actor).status_code == 404
        assert not any(notice["type"] == "game" for notice in ok(client.get(API + "/notifications", headers=actor)))
    assert change_db(lambda db: db.query(GameSubmission).count()) == 0


def test_account_deletion_and_unmatch_revoke_game_data(client, peers):
    a, b, chat, base = peers
    path = accepted(client, base, a, b, "rapid")
    assert client.delete(chat, headers=b).status_code == 204
    assert client.get(path, headers=a).status_code == 404
    match_id = int(base.rsplit("/", 1)[1])
    change_db(lambda db: setattr(db.get(Match, match_id), "is_active", True))
    assert ok(client.get(path, headers=b))["status"] == "cancelled"
    fresh = accepted(client, base, a, b, "truths", 2)
    assert client.delete(API + "/profile/me", headers=b).status_code == 204
    assert client.get(fresh, headers=a).status_code == 404
    assert change_db(lambda db: db.query(Game).filter_by(match_id=match_id).count()) == 0
    assert change_db(lambda db: db.query(GameNotice).count()) == 0
    assert change_db(lambda db: db.query(Notification).filter_by(type="game").count()) == 0
    assert change_db(lambda db: db.query(GameSubmission).count()) == 0


def test_game_tests_use_isolated_database_and_media(client, tmp_path):
    from app.services.media import media_service

    assert Path(engine.url.database).parent != DEFAULT_STORAGE_DIR
    assert change_db(lambda db: Path(db.get_bind().url.database).parent) == tmp_path
    assert media_service.upload_dir == tmp_path / "uploads"
