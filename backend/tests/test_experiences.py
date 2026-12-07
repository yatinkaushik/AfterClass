from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.core.config import DEFAULT_STORAGE_DIR, settings
from app.matching.discovery import BrowseFilters
from app.matching.engine import recommendation_signals
from app.models import Campus, User
from app.models.experiences import DateBucketItem, DateReflection, MusicShare, SharedPlaylist
from app.models.games import Game
from app.services.chat import utcnow
from app.services.media import media_service
from app.services.music_content import music_link
from app.services.music_themes import AUX_THEMES
from app.services.retention import run_retention_cleanup
from test_api import client
from test_campus_hub import DEMO_EVENT, ROOT, post_request, user_id
from test_double_dates import socket_headers
from test_enhanced_chat import change_db
from test_games import accepted, act, invite, ok
from test_moments import matches_id, students

API = "/api/v1"
EXPERIENCES = API + "/experiences"
TRACK = {"track": "Light Between Pages", "artist": "The Fictional Bookmarks"}
PRIVATE_TRACK = "A Track Only I Have Picked"
PRIVATE_NOTE = "My private reflection about the fictional walk"


@pytest.fixture
def room(client, students):
    (me, peer, stranger, _, _), (uid, peer_id, *_) = students
    mid = matches_id(client, me, peer_id)
    return me, peer, stranger, uid, mid, f"{EXPERIENCES}/{mid}", f"{API}/games/match/{mid}"


def new_playlist(client, base, actor, title="After the library", **fields):
    return ok(client.post(base + "/playlists", headers=actor, json={"title": title, "client_id": str(uuid4()), **fields}))


def add_track(client, path, actor, **fields):
    return client.post(path + "/tracks", headers=actor, json={"client_id": str(uuid4()), **fields})


def notices(client, actor):
    return ok(client.get(API + "/notifications", headers=actor))


def test_original_libraries_and_direct_music_links_never_use_the_network(client, room, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Music link validation contacted a network service")

    monkeypatch.setattr("socket.getaddrinfo", forbidden)
    me, _, _, _, _, base, _ = room
    library = ok(client.get(EXPERIENCES + "/library", headers=me))
    assert library["version"] >= 1
    assert len({row["id"] for row in library["ideas"]}) == 60
    assert len({row["category"] for row in library["ideas"]}) == 12
    assert len({row["id"] for row in AUX_THEMES}) == 42
    for supplied, stored in [
        ("https://open.spotify.com/track/0123456789abcdefghijAB?si=tracking", "https://open.spotify.com/track/0123456789abcdefghijAB"),
        ("https://music.apple.com/in/album/fictional-title/222?i=333&at=tracking", "https://music.apple.com/in/album/fictional-title/222?i=333"),
        ("https://youtu.be/Fiction0001?si=tracking", "https://www.youtube.com/watch?v=Fiction0001"),
        ("https://music.youtube.com/watch?v=Fiction0001&feature=tracking", "https://music.youtube.com/watch?v=Fiction0001"),
        ("https://soundcloud.com/example-fiction/demo-track?ref=tracking", "https://soundcloud.com/example-fiction/demo-track"),
        ("https://fictional-artist.bandcamp.com/track/example", "https://fictional-artist.bandcamp.com/track/example"),
        ("https://jiosaavn.com/song/fictional-song/track-id", "https://www.jiosaavn.com/song/fictional-song/track-id"),
    ]:
        assert music_link(supplied) == stored
    for value in (
        "javascript:alert(0)", "http://open.spotify.com/track/0123456789abcdefghijAB",
        "https://open.spotify.com.example/track/0123456789abcdefghijAB",
        "https://example.test@open.spotify.com/track/0123456789abcdefghijAB",
        "https://open.spotify.com:443/track/0123456789abcdefghijAB",
        "https://www.youtube.com/redirect?q=https://example.test/",
        "https://music.apple.com/in/album/%2Fexample/222", "https://soundcloud.com/connect/callback",
        "https://www.youtube.com/watch?v=Fiction0001&v=Fiction0002", "https://127.0.0.1:8000/health",
    ):
        with pytest.raises(HTTPException, match="direct HTTPS"):
            music_link(value)
    playlist = new_playlist(client, base, me)
    assert add_track(client, base + "/playlists/" + playlist["id"], me,
                     track={**TRACK, "link": "https://open.spotify.com.example/track/0123456789abcdefghijAB"}).status_code == 422


def test_disclosed_music_matches_normalized_metadata_and_missing_data_is_neutral(client, room):
    me, peer, _, uid, match, base, _ = room
    artist = "The Fictional Bookmarks"
    profile = API + "/profile/me"
    all_fields = {"artists": [artist], "genres": ["Ambient"], "anthem": "A fictional anthem",
                  "songs": [{"title": "Light Between Pages", "artist": artist}],
                  "albums": [{"title": "Library Notes", "artist": artist}],
                  "current": {"title": "Light Between Pages", "artist": artist},
                  "concerts": ["Campus recital"], "prompts": [{"key": "late-night", "answer": "A quiet melody"}]}
    assert client.put(profile, headers=me, json={"music_taste": {"artists": [""]}}).status_code == 422
    ok(client.put(profile, headers=me, json={"music_taste": all_fields}))
    current = ok(client.put(profile, headers=me, json={"music_taste": {"genres": ["Ambient", "ambient"]}}))
    assert current["music_taste"]["anthem"] == all_fields["anthem"]
    assert len(current["music_taste"]["genres"]) == 1 and current["music_taste"]["prompts"][0]["question"]
    ok(client.put(profile, headers=peer, json={"music_taste": {"artists": [artist.upper()], "genres": ["ambient"],
       "songs": [{"title": "Light between pages", "artist": "the   fictional bookmarks"}],
       "albums": [{"title": "LIBRARY NOTES", "artist": artist.lower()}]}}))
    shown = ok(client.get(base + "/music", headers=peer))
    assert {"artists", "genres", "albums", "tracks"} <= {item["kind"] for item in shown["shared"]}

    peer_id = next(row["other_user"]["user_id"] for row in ok(client.get(API + "/matches", headers=me)) if row["id"] == match)

    def ranking(db):
        owner = db.get(User, uid)
        other = db.get(User, peer_id).profile
        assert BrowseFilters(music="FICTIONAL BOOKMARKS").includes(owner)
        shown = recommendation_signals(other, owner.profile)
        owner.profile.music_taste_json = {}
        missing = recommendation_signals(other, owner.profile)
        assert shown.score == missing.score
        assert shown.music and not missing.music
        db.rollback()

    change_db(ranking)
    ok(client.put(profile, headers=me, json={"is_paused": True}))
    assert not ok(client.get(base + "/music", headers=peer))["shared"]
    ok(client.put(profile, headers=me, json={"is_paused": False}))
    assert ok(client.get(base + "/music", headers=peer))["shared"]
    ok(client.put(profile, headers=me, json={"music_taste": {"visible": False}}))
    hidden = ok(client.get(base + "/music", headers=peer))
    assert not hidden["shared"] and artist not in hidden["starter"]
    assert ok(client.get(profile, headers=me))["music_taste"]["artists"] == [artist]


def test_aux_invitation_secrecy_ready_reveal_reaction_and_replay(client, room):
    me, peer, stranger, _, match, base, games = room
    playlist = new_playlist(client, base, peer)
    path = accepted(client, games, me, peer, "aux", 3)
    game = ok(client.get(path, headers=me))
    initial = game["theme"]["id"]
    choice = game["available_themes"][0]["id"]
    assert act(client, path, peer, "choose_theme", data={"theme_id": choice}).status_code == 409
    assert ok(act(client, path, me, "choose_theme", data={"theme_id": choice}))["theme"]["id"] != initial
    answer = {"theme_id": choice, "track": {**TRACK, "track": PRIVATE_TRACK}}
    assert act(client, path, me, "submit", data={**answer, "theme_id": initial}).status_code == 409
    op = str(uuid4())
    with client.websocket_connect(API + "/auth/ws", headers=socket_headers(peer)) as wire:
        assert ok(act(client, path, me, "submit", data=answer, client_id=op))["status"] == "active"
        assert ok(act(client, path, me, "submit", data=answer, client_id=op))["your_answer"]["track"]["track"] == PRIVATE_TRACK
        wire.send_json({"type": "ping"})
        assert wire.receive_json() == {"type": "pong"}
        assert act(client, path, peer, "reveal").status_code == 409
        pick = {"game_id": game["id"], "round": 1, "side": "partner"}
        url = base + "/playlists/" + playlist["id"]
        assert add_track(client, url, peer, aux=pick).status_code == 404
        chat = f"{API}/matches/{match}/messages"
        assert client.post(chat, headers=peer, json={"content": "Shared music", "client_id": str(uuid4()),
                          "music": {"aux_id": game["id"]}}).status_code == 404
        assert client.get(path, headers=stranger).status_code == 404
        for endpoint in (path, games, API + "/notifications", API + "/profile/export/games"):
            result = client.get(endpoint, headers=peer)
            assert result.is_success and PRIVATE_TRACK not in result.text
        assert ok(act(client, path, peer, "submit", data={"theme_id": choice, "track": None}))["status"] == "ready"
        assert wire.receive_json() == {"type": "games_changed", "payload": {}}
        assert PRIVATE_TRACK not in client.get(path, headers=peer).text
        assert ok(act(client, path, me, "reveal"))["round"] == 2
        assert wire.receive_json() == {"type": "games_changed", "payload": {}}
        assert wire.receive_json() == {"type": "notification", "payload": {}}
        assert ok(client.get(path, headers=peer))["aux_rounds"][0]["partner"]["track"] == PRIVATE_TRACK
        assert PRIVATE_TRACK not in client.get(API + "/profile/export/games", headers=peer).text
        ok(add_track(client, url, peer, aux=pick))
        reaction = ok(act(client, path, peer, "react_music", 2, {"round": 1, "value": "repeat"}))
        assert reaction["aux_rounds"][0]["your_reaction"] == "repeat"
    for number in (2, 3):
        theme = ok(client.get(path, headers=me))["theme"]["id"]
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda actor: ok(act(client, path, actor, "submit", number,
                                {"theme_id": theme, "track": None})), (me, peer)))
        assert {row["status"] for row in results} == {"active", "ready"}
        complete = ok(act(client, path, peer, "reveal", number))
    assert complete["status"] == "completed" and len(complete["aux_rounds"]) == 3
    replay = ok(invite(client, games, peer, "aux", 3, replay_of=game["id"]))
    assert replay["id"] != game["id"] and replay["status"] == "pending"
    assert ok(act(client, games + "/" + replay["id"], peer, "withdraw"))["status"] == "withdrawn"
    decline = ok(invite(client, games, me, "aux", 5))
    assert ok(act(client, games + "/" + decline["id"], peer, "decline"))["status"] == "declined"


def test_playlist_concurrency_limits_ownership_and_revoked_chat_references(client, room, monkeypatch):
    me, peer, stranger, _, match, base, _ = room
    monkeypatch.setattr(settings, "PLAYLIST_ACTIVE_LIMIT", 1)
    monkeypatch.setattr(settings, "PLAYLIST_TRACK_LIMIT", 2)
    key = str(uuid4())
    first = new_playlist(client, base, me, client_id=key)
    assert new_playlist(client, base, me, client_id=key)["id"] == first["id"]
    assert client.post(base + "/playlists", headers=peer, json={"title": "Second list", "client_id": str(uuid4())}).status_code == 409
    url = base + "/playlists/" + first["id"]
    assert client.get(url, headers=stranger).status_code == 404
    dupe = {**TRACK, "track": "light   between pages", "artist": TRACK["artist"].upper()}
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda spec: add_track(client, url, spec[0], track=spec[1]), [(me, TRACK), (peer, dupe)]))
    assert sorted(row.status_code for row in outcomes) == [201, 409]
    contributor, other = (me, peer) if outcomes[0].status_code == 201 else (peer, me)
    tid = next(row.json()["id"] for row in outcomes if row.is_success)
    key = str(uuid4())
    edition = {**TRACK, "edition": "Acoustic"}
    second = ok(add_track(client, url, other, track=edition, client_id=key))
    assert ok(add_track(client, url, other, track=edition, client_id=key)) == second
    assert add_track(client, url, me, track={**TRACK, "edition": "Live"}).status_code == 409
    current = ok(client.get(url, headers=me))
    ids = [item["id"] for item in current["tracks"]]
    order = {"version": current["version"], "ids": list(reversed(ids))}
    with ThreadPoolExecutor(max_workers=2) as pool:
        writes = list(pool.map(lambda actor: client.put(url + "/order", headers=actor, json=order), (me, peer)))
    assert sorted(row.status_code for row in writes) == [204, 409]
    current = ok(client.get(url, headers=me))
    assert [item["id"] for item in current["tracks"]] == order["ids"]
    assert client.delete(url + "/tracks/" + tid, headers=other).status_code == 404
    assert client.put(url + "/tracks/" + tid + "/reaction", headers=other, json={"value": "heart"}).status_code == 204
    assert next(item for item in ok(client.get(url, headers=contributor))["tracks"] if item["id"] == tid)["partner_reaction"] == "heart"
    assert client.post(url + "/state", headers=me, json={"version": current["version"], "action": "delete"}).status_code == 409
    chat = f"{API}/matches/{match}/messages"
    msg = ok(client.post(chat, headers=me, json={"content": "Shared music", "client_id": str(uuid4()),
                                                "music": {"playlist_id": first["id"]}}))
    detail = chat + "/" + str(msg["id"])
    assert ok(client.get(detail, headers=peer))["music"]["title"] == first["title"]
    with client.websocket_connect(API + "/auth/ws", headers=socket_headers(peer)) as wire:
        assert client.post(url + "/state", headers=me, json={"version": current["version"], "action": "leave"}).status_code == 204
        assert wire.receive_json() == {"type": "experience_access_changed", "payload": {}}
    assert client.get(url, headers=peer).status_code == 404
    assert ok(client.get(detail, headers=peer))["music"] == {"kind": "unavailable"}
    assert ok(client.get(API + "/profile/export", headers=peer))["experiences"]["playlist_tracks"][0]["playlist_id"] == first["id"]


def test_chat_track_send_idempotency_report_and_withdraw(client, room):
    me, peer, _, _, mid, base, _ = room
    chat = f"{API}/matches/{mid}/messages"
    plan = new_playlist(client, base, peer)
    body = {"content": "Shared music", "client_id": str(uuid4()), "music": {"track": TRACK}}
    with client.websocket_connect(API + "/auth/ws", headers=socket_headers(peer)) as wire:
        msg = ok(client.post(chat, headers=me, json=body))
        events = [wire.receive_json(), wire.receive_json()]
        assert events == [{"type": "conversation_updated", "payload": {"match_id": mid}},
                          {"type": "notification", "payload": {}}]
        assert ok(client.post(chat, headers=me, json=body))["id"] == msg["id"]
    assert client.post(chat, headers=me, json={**body, "music": {"track": {**TRACK, "note": "Another note"}}}).status_code == 409
    path = chat + "/" + str(msg["id"])
    assert ok(client.get(path, headers=peer))["music"]["track"]["track"] == TRACK["track"]
    assert ok(client.get(API + "/profile/export", headers=me))["experiences"]["shared_tracks"][0]["track"] == TRACK["track"]
    assert not ok(client.get(API + "/profile/export", headers=peer))["experiences"]["shared_tracks"]
    assert add_track(client, base + "/playlists/" + plan["id"], peer, message_id=msg["id"]).is_success
    assert client.post(path + "/report", headers=peer, json={"category": "other", "details": "Please review this track."}).is_success
    assert client.delete(path + "?everyone=true", headers=me).status_code == 204
    assert ok(client.get(path, headers=peer))["music"] is None
    assert add_track(client, base + "/playlists/" + plan["id"], peer, message_id=msg["id"]).status_code == 404
    assert not ok(client.get(API + "/profile/export", headers=me))["experiences"]["shared_tracks"]
    assert TRACK["track"] not in client.get(API + "/notifications", headers=peer).text


def test_roulette_strict_conflicts_reroll_and_plan_revision_consent(client, room):
    me, peer, _, _, _, _, games = room
    path = accepted(client, games, me, peer, "roulette", 1)
    mine = {"choices": {"window": {"options": ["Weekend"], "strict": True}, "budget": {"options": ["Free"], "strict": True},
                        "setting": {"options": ["Indoor"], "strict": True}}}
    theirs = {"choices": {"window": {"options": ["Evening"], "strict": True}}}
    assert not ok(act(client, path, me, "submit", data=mine)).get("plan")
    assert ok(client.get(path, headers=peer))["roulette_choices"] == {}
    ok(act(client, path, peer, "submit", data=theirs))
    plan = ok(act(client, path, me, "reveal"))["plan"]
    assert plan["idea"] is None
    assert act(client, path, peer, "confirm", plan_revision=plan["revision"]).status_code == 409
    conflict = {"choices": {"setting": {"options": ["Outdoor"], "strict": True}}}
    plan = ok(act(client, path, peer, "refine", data=conflict, plan_revision=plan["revision"]))["plan"]
    assert plan["idea"] is None
    plan = ok(act(client, path, peer, "refine", data={"choices": {}}, plan_revision=plan["revision"]))["plan"]
    assert (plan["window"], plan["setting"], plan["idea"]["budget"]) == ("Weekend", "Indoor", "Free")
    old = plan["idea"]["id"]
    plan = ok(act(client, path, me, "reroll", plan_revision=plan["revision"]))["plan"]
    assert plan["idea"]["id"] != old
    plan = ok(act(client, path, me, "propose", plan_revision=plan["revision"]))["plan"]
    assert plan["state"] == "proposed"
    prior = plan["revision"]
    plan = ok(act(client, path, me, "confirm", plan_revision=prior))["plan"]
    assert plan["state"] == "awaiting confirmation"
    changed = ok(act(client, path, me, "refine", data=mine, plan_revision=prior))["plan"]
    assert not any(changed["confirmations"].values())
    assert act(client, path, peer, "confirm", plan_revision=prior).status_code == 409
    plan = ok(act(client, path, peer, "propose", plan_revision=changed["revision"]))["plan"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda actor: ok(act(client, path, actor, "confirm",
                                                    plan_revision=plan["revision"])), (me, peer)))
    assert {result["plan"]["state"] for result in results} == {"awaiting confirmation", "agreed"}


def test_bucket_privacy_reflection_occurrence_and_cancellation(client, room):
    me, peer, stranger, _, _, base, games = room
    fields = {"title": "Browse fictional zines", "description": "Compare covers in a public place.", "client_id": str(uuid4())}
    bucket = ok(client.post(base + "/bucket", headers=me, json=fields))
    assert ok(client.post(base + "/bucket", headers=me, json=fields)) == bucket
    assert client.post(base + "/bucket", headers=peer, json={**fields, "client_id": str(uuid4())}).status_code == 409
    url = base + "/bucket/" + bucket["id"]
    assert client.put(url + "/choice", headers=stranger, json={"saved": True}).status_code == 404
    assert client.delete(url, headers=peer).status_code == 404
    assert client.put(url + "/choice", headers=me, json={"interested": True, "saved": True}).status_code == 204
    item = ok(client.get(base + "/dates", headers=peer))["bucket"][0]
    assert not any(item[key] for key in ("interested", "saved", "both_interested"))
    assert client.put(url + "/choice", headers=peer, json={"interested": True}).status_code == 204
    assert ok(client.get(base + "/dates", headers=me))["bucket"][0]["both_interested"]
    pid = ok(client.post(url + "/plan", headers=me, json={"window": "Weekend", "client_id": str(uuid4())}))["game_id"]
    path = games + "/" + pid
    rev = ok(act(client, path, me, "confirm", plan_revision=1))["plan"]["revision"]
    new = ok(act(client, path, peer, "refine", data={"window": "Evening"}, plan_revision=rev))["plan"]
    assert new["window"] == "Evening" and not any(new["confirmations"].values())
    assert act(client, path, peer, "confirm", plan_revision=rev).status_code == 409
    rev = new["revision"]
    ok(act(client, path, peer, "confirm", plan_revision=rev))
    assert ok(act(client, path, me, "confirm", plan_revision=rev))["plan"]["state"] == "agreed"
    reflection = base + "/plans/" + pid + "/reflection"
    draft = {"revision": rev, "occurred": True, "enjoyed": True, "again": True, "share_interest": True, "note": PRIVATE_NOTE}
    with client.websocket_connect(API + "/auth/ws", headers=socket_headers(peer)) as wire:
        ok(client.put(reflection, headers=me, json=draft))
        wire.send_json({"type": "ping"})
        assert wire.receive_json() == {"type": "pong"}
        own = ok(client.get(reflection, headers=peer))
        assert own["own"] is None and not own["mutual_interest"]
        assert client.get(reflection, headers=stranger).status_code == 404
        assert PRIVATE_NOTE not in client.get(API + "/profile/export", headers=peer).text
        assert not ok(client.put(reflection, headers=peer, json={**draft, "note": "", "share_interest": False}))["mutual_interest"]
        assert wire.receive_json() == {"type": "experiences_changed", "payload": {}}
        own = ok(client.put(reflection, headers=peer, json={**draft, "note": ""}))
        assert own["mutual_interest"] and own["own"]["note"] == ""
        assert wire.receive_json() == {"type": "experiences_changed", "payload": {}}
        assert wire.receive_json() == {"type": "notification", "payload": {}}
    assert PRIVATE_NOTE in client.get(API + "/profile/export", headers=me).text
    assert PRIVATE_NOTE not in client.get(API + "/notifications", headers=peer).text
    assert any(row["title"] == "You both shared interest in meeting again" for row in notices(client, peer))
    assert client.delete(reflection, headers=me).status_code == 204
    assert not ok(client.get(reflection, headers=peer))["mutual_interest"]
    assert not any(row["title"] == "You both shared interest in meeting again" for row in notices(client, peer))
    assert ok(act(client, path, me, "confirm_occurrence", plan_revision=rev))["plan"]["state"] == "agreed"
    assert ok(act(client, path, peer, "confirm_occurrence", plan_revision=rev))["plan"]["state"] == "completed"
    assert act(client, path, me, "cancel_plan", plan_revision=rev).status_code == 409


def test_experience_scope_blocks_cross_campus_suspension_and_unmatched_access(client, room):
    me, peer, _, uid, _, base, _ = room
    item = new_playlist(client, base, me)
    url = base + "/playlists/" + item["id"]

    def move(db, original=None):
        user = db.get(User, uid)
        old = user.campus_id
        user.campus_id = original or db.scalar(select(Campus.id).where(Campus.id != old).limit(1))
        return old

    original = change_db(move)
    assert client.get(url, headers=peer).status_code == 404
    change_db(lambda db: move(db, original))
    assert client.get(url, headers=peer).is_success
    assert client.post(API + f"/admin/users/{uid}/toggle-suspend", headers=peer).is_success
    assert client.get(url, headers=peer).status_code == 404
    assert client.post(API + f"/admin/users/{uid}/toggle-suspend", headers=peer).is_success
    assert client.post(API + f"/safety/block/{uid}", headers=peer).status_code == 201
    assert client.get(url, headers=peer).status_code == 404
    assert client.delete(API + f"/safety/block/{uid}", headers=peer).status_code == 204
    assert client.get(url, headers=peer).status_code == 404


def test_music_in_campus_conversations_respects_existing_boundaries(client, room, students):
    me, peer, stranger, _, _, base, _ = room
    a, b = students[0][2:4]
    event = f"{ROOT}/events/{DEMO_EVENT}"
    for actor in (a, b):
        ok(client.put(event + "/interest", headers=actor, json={"intention": "friendship", "discoverable": True}))
    request = ok(post_request(client, a, user_id(client, b), "event", event_id=DEMO_EVENT))
    messages = f"{ROOT}/conversations/{request['id']}/messages"
    body = {"content": "Shared music", "client_id": str(uuid4()), "music": {"track": TRACK}}
    assert client.post(messages, headers=a, json=body).status_code == 404
    ok(client.post(f"{ROOT}/requests/{request['id']}/accept", headers=b))
    playlist = new_playlist(client, base, me)
    assert client.post(messages, headers=a, json={**body, "music": {"playlist_id": playlist["id"]}}).status_code == 404
    assert invite(client, f"{API}/games/campus/{request['id']}", b, "aux", 3).status_code == 404
    sent = ok(client.post(messages, headers=a, json=body))
    assert ok(client.post(messages, headers=a, json=body))["id"] == sent["id"]
    assert ok(client.get(messages, headers=b))["items"][-1]["music"]["track"]["track"] == TRACK["track"]
    assert client.get(messages, headers=me).status_code == 404
    assert not ok(client.get(API + "/profile/export", headers=b))["experiences"]["shared_tracks"]
    ok(client.post(event + "/cancel", headers=peer))
    assert client.get(messages, headers=stranger).status_code == 404


def test_experience_notifications_respect_preferences_and_mute(client, room):
    me, peer, _, _, match, base, _ = room
    preferences = API + "/notifications/preferences"
    settings_path = f"{API}/matches/{match}/settings"
    playlist = new_playlist(client, base, me)
    url = base + "/playlists/" + playlist["id"]
    ok(client.put(preferences, headers=peer, json={"experience": False}))
    ok(add_track(client, url, me, track=TRACK))
    assert not any(item["type"] == "experience" for item in notices(client, peer))
    ok(client.put(preferences, headers=peer, json={"experience": True}))
    ok(client.patch(settings_path, headers=peer, json={"muted": True}))
    ok(add_track(client, url, me, track={**TRACK, "edition": "Quiet"}))
    assert not any(item["type"] == "experience" for item in notices(client, peer))
    ok(client.patch(settings_path, headers=peer, json={"muted": False}))
    ok(add_track(client, url, me, track={**TRACK, "edition": "Live"}))
    ok(add_track(client, url, me, track={**TRACK, "edition": "Rehearsal"}))
    updates = [item for item in notices(client, peer) if item["type"] == "experience"]
    assert len(updates) == 1 and "Light Between Pages" not in str(updates)
    ok(client.patch(settings_path, headers=peer, json={"archived": True}))
    assert not any(item["type"] == "experience" for item in notices(client, peer))


def test_experience_expiration_cleanup_deletion_and_test_isolation(client, room, tmp_path):
    me, peer, _, uid, mid, base, games = room
    assert media_service.upload_dir.resolve().is_relative_to(tmp_path.resolve())
    assert not media_service.upload_dir.resolve().is_relative_to(DEFAULT_STORAGE_DIR.resolve())
    playlist = new_playlist(client, base, me)
    bucket = ok(client.post(base + "/bucket", headers=me, json={"title": "Fictional tea break", "client_id": str(uuid4())}))
    plan = ok(client.post(base + "/bucket/" + bucket["id"] + "/plan", headers=me, json={"client_id": str(uuid4())}))
    path = games + "/" + plan["game_id"]
    ok(act(client, path, me, "confirm", plan_revision=1))
    ok(act(client, path, peer, "confirm", plan_revision=1))
    reflection = base + "/plans/" + plan["game_id"] + "/reflection"
    ok(client.put(reflection, headers=me, json={"revision": 1, "note": PRIVATE_NOTE}))
    msg = ok(client.post(f"{API}/matches/{mid}/messages", headers=me,
                         json={"content": "Shared music", "client_id": str(uuid4()), "music": {"track": TRACK}}))
    old = utcnow() - timedelta(days=settings.EXPERIENCE_RETENTION_DAYS + 1)

    def age(db):
        db.get(SharedPlaylist, playlist["id"]).updated_at = old
        db.get(DateBucketItem, bucket["id"]).created_at = old
        game = db.scalar(select(Game).where(Game.id == plan["game_id"]))
        db.get(DateReflection, (game.seq, uid)).updated_at = old
        db.scalar(select(MusicShare).where(MusicShare.message_id == msg["id"])).expires_at = old

    change_db(age)
    assert client.get(base + "/playlists/" + playlist["id"], headers=peer).status_code == 404
    assert not ok(client.get(base + "/dates", headers=peer))["bucket"]
    assert ok(client.get(reflection, headers=me))["own"] is None
    detail = f"{API}/matches/{mid}/messages/{msg['id']}"
    assert ok(client.get(detail, headers=peer))["music"] == {"kind": "unavailable"}
    change_db(lambda db: run_retention_cleanup(db))
    assert change_db(lambda db: db.get(SharedPlaylist, playlist["id"])) is None
    assert change_db(lambda db: db.get(DateBucketItem, bucket["id"])) is None
    assert change_db(lambda db: db.scalar(select(MusicShare.content).where(MusicShare.message_id == msg["id"]))) is None
    new = new_playlist(client, base, me)
    ok(add_track(client, base + "/playlists/" + new["id"], peer, track=TRACK))
    assert client.delete(API + "/profile/me", headers=me).status_code == 204
    assert client.get(base + "/playlists/" + new["id"], headers=peer).status_code == 404
    assert change_db(lambda db: db.get(SharedPlaylist, new["id"])) is None
