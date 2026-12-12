from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from struct import pack
from uuid import uuid4

from app.core.config import settings
from app.core.database import get_db
from app.models import Campus, Match, Message, Notification, Report, User
from app.models.chat import ChatReportEvidence, ChatVoice, ConversationSettings, MessageReaction
from app.services.chat import due_reminders, utcnow
from app.services.retention import run_retention_cleanup
from test_api import _login, app, client  # reuse isolated fixtures

API = "/api/v1"


def wav(samples=1600):
    length = samples * 2
    return pack("<4sI4s4sIHHIIHH4sI", b"RIFF", length + 36, b"WAVE", b"fmt ", 16, 1, 1, 16000,
                32000, 2, 16, b"data", length) + bytes(length)


def pair(client):
    sender = _login(client, "aarav.cse@demo.afterclass.example")
    peer = _login(client, "meera.arch@demo.afterclass.example")
    rows = client.get(API + "/matches", headers=sender).json()
    match = next(item for item in rows if item["other_user"]["display_name"] == "Meera Nair")
    return sender, peer, f"{API}/matches/{match['id']}", match["id"]


def send(client, route, auth, content, **extra):
    return client.post(route + "/messages", headers=auth, json={
        "content": content, "client_id": str(uuid4()), **extra,
    })


def voice(client, route, auth, body=None, *, key=None, content_type="audio/wav"):
    return client.post(route + "/voice", params={"client_id": key or str(uuid4())},
                       headers={**auth, "Content-Type": content_type}, content=wav() if body is None else body)


def change_db(callback):
    endpoint = app.dependency_overrides[get_db]()
    try:
        db = next(endpoint)
        result = callback(db)
        db.commit()
        return result
    finally:
        endpoint.close()


def test_voice_upload_validation_limits_dedup_and_revocation(client, monkeypatch):
    sender, peer, route, match_id = pair(client)
    outsider = _login(client, "rohan.ai@demo.afterclass.example")
    assert voice(client, route, outsider).status_code == 404
    assert voice(client, route, sender, content_type="text/plain").status_code == 415
    corrupt = bytearray(wav())
    corrupt[22] = 2
    assert voice(client, route, sender, bytes(corrupt)).status_code == 422
    assert voice(client, route, sender, wav(60 * 16000 + 1)).status_code == 413
    monkeypatch.setattr(settings, "CHAT_VOICE_MAX_BYTES", len(wav()) - 1)
    assert voice(client, route, sender).status_code == 413
    monkeypatch.setattr(settings, "CHAT_VOICE_MAX_BYTES", 1_920_044)
    monkeypatch.setattr(settings, "CHAT_VOICE_TOTAL_BYTES", len(wav()) + 5)

    key = str(uuid4())
    sent = voice(client, route, sender, key=key)
    assert sent.status_code == 201, sent.text
    record = sent.json()
    assert record["duration_ms"] == 100 and record["voice_url"]
    assert voice(client, route, sender, key=key).json()["id"] == record["id"]
    assert voice(client, route, sender, wav(1601), key=key).status_code == 409
    assert voice(client, route, sender).status_code == 413
    url = record["voice_url"]
    client.cookies.clear()
    assert client.get(url).status_code == 401
    assert client.get(url, headers=outsider).status_code == 404
    assert client.head(url, headers=peer).headers["content-length"] == str(len(wav()))
    response = client.get(url, headers={**peer, "Range": "bytes=0-43"})
    assert response.status_code == 206 and response.content == wav()[:44]
    assert response.headers["cache-control"] == "private, no-store"
    assert client.get(url, headers={**peer, "Sec-Fetch-Site": "cross-site"}).status_code == 404
    export = client.get(API + "/profile/export", headers=sender).json()["chat"]
    assert any(row["voice_download"] == url for row in export["sent"])
    assert all(row["id"] != record["id"] for row in client.get(API + "/profile/export/chat", headers=peer).json()["sent"])
    assert client.delete(route + f"/messages/{record['id']}", headers=peer).status_code == 204
    assert client.get(url, headers=peer).status_code == 404
    assert client.get(url, headers=sender).status_code == 200
    assert client.delete(route + f"/messages/{record['id']}?everyone=true", headers=sender).status_code == 204
    assert client.get(url, headers=sender).status_code == 404
    assert client.get(route + "/messages", headers=sender).json()[-1]["withdrawn"]
    assert not any(row["id"] == record["id"] for row in client.get(API + "/profile/export/chat", headers=sender).json()["sent"])
    monkeypatch.setattr(settings, "CHAT_VOICE_UPLOADS_PER_HOUR", 1)
    assert voice(client, route, sender).status_code == 429


def test_opening_moves_private_snapshot_and_replies(client):
    sender, peer, route, match_id = pair(client)
    outsider = _login(client, "rohan.ai@demo.afterclass.example")
    profile = {"opening_moves": [{"category": "music", "question": "Which campus song never gets old?"}],
               "match_note": "Always up for a playlist swap."}
    endpoint = API + "/matches/preferences"
    saved = client.put(endpoint, headers=sender, json=profile)
    assert saved.status_code == 200
    move = saved.json()["opening_moves"][0]
    assert client.get(route + "/context", headers=peer).json()["other"]["match_note"] == profile["match_note"]
    assert client.get(route + "/context", headers=outsider).status_code == 404
    assert profile["match_note"] not in client.get(API + "/discovery", headers=outsider).text
    assert client.put(endpoint, headers=sender, json={"opening_moves": profile["opening_moves"] * 4}).status_code == 422
    answer = send(client, route, peer, "Anything with a good piano intro.", opening_move_id=move["id"]).json()
    assert answer["opening_question"] == move["question"]
    assert client.put(endpoint, headers=sender, json={}).status_code == 200
    assert client.get(route + f"/messages/{answer['id']}", headers=peer).json()["opening_question"] == move["question"]

    response = send(client, route, sender, "Tell me about your favourite one.", reply_to_id=answer["id"])
    assert response.status_code == 201 and response.json()["reply"]["content"] == answer["content"]
    def unrelated_message(db):
        other = db.query(Match).filter(Match.id != match_id).first()
        row = Message(match_id=other.id, sender_id=other.user1_id, content="A different fictional conversation.")
        db.add(row)
        db.flush()
        return row.id

    different = change_db(unrelated_message)
    assert send(client, route, sender, "Cross conversation", reply_to_id=different).status_code == 404
    assert send(client, route, outsider, "Outside the thread", reply_to_id=answer["id"]).status_code == 404
    assert client.delete(route + f"/messages/{answer['id']}", headers=sender).status_code == 204
    quote = client.get(route + f"/messages/{response.json()['id']}", headers=sender).json()["reply"]
    assert quote == {"id": answer["id"], "sender_id": None, "message_type": None, "content": None}
    assert client.get(route + f"/messages/{answer['id']}", headers=sender).status_code == 404
    assert client.get(route + f"/messages/{answer['id']}", headers=peer).status_code == 200


def test_edit_withdraw_reaction_concurrency_and_no_preview_leak(client):
    sender, peer, route, match_id = pair(client)
    record = send(client, route, sender, "Fictional antique postcard collection").json()
    url = route + f"/messages/{record['id']}"
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda emoji: client.put(url + "/reaction", headers=peer, json={"emoji": emoji}).status_code,
                                ("heart", "fire")))
    assert results == [200, 200]
    assert change_db(lambda db: db.query(MessageReaction).filter_by(message_id=record["id"]).count()) == 1
    assert client.put(url + "/reaction", headers=peer, json={"emoji": None}).json()["reactions"] == {}
    assert client.patch(url, headers=peer, json={"content": "Changed by someone else"}).status_code == 404
    edited = client.patch(url, headers=sender, json={"content": "Fictional origami collection"})
    assert edited.status_code == 200 and edited.json()["edited_at"]
    quoted = send(client, route, peer, "I would love to see it.", reply_to_id=record["id"]).json()
    assert client.get(API + "/matches/search", headers=peer, params={"q": "origami"}).json()[0]["id"] == record["id"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        patch = pool.submit(client.patch, url, headers=sender, json={"content": "Fictional updated origami"})
        withdraw = pool.submit(client.delete, url + "?everyone=true", headers=sender)
        assert patch.result().status_code in {200, 404}
        assert withdraw.result().status_code == 204
    assert client.patch(url, headers=sender, json={"content": "Restore"}).status_code == 404
    assert client.get(url, headers=peer).json()["content"] == ""
    assert client.get(API + "/matches/search", headers=peer, params={"q": "origami"}).json() == []
    assert client.get(route + f"/messages/{quoted['id']}", headers=peer).json()["reply"]["content"] is None
    assert "origami" not in client.get(API + "/notifications", headers=peer).text
    assert change_db(lambda db: db.query(Notification).filter_by(chat_message_id=record["id"]).count()) == 0
    old = send(client, route, sender, "Older fictional note").json()
    change_db(lambda db: setattr(db.get(Message, old["id"]), "created_at", utcnow() - timedelta(days=2)))
    assert client.patch(route + f"/messages/{old['id']}", headers=sender, json={"content": "Changed"}).status_code == 409
    assert client.delete(route + f"/messages/{old['id']}?everyone=true", headers=sender).status_code == 409


def test_mute_archive_reminders_and_suspension(client):
    sender, peer, route, match_id = pair(client)
    peer_id = client.get(API + "/profile/me", headers=peer).json()["user_id"]
    endpoint = route + "/settings"
    assert client.get(API + "/notifications/preferences", headers=peer).json()["conversation_reminder"] is False
    assert client.put(API + "/notifications/preferences", headers=peer, json={"conversation_reminder": True}).status_code == 200
    assert client.patch(endpoint, headers=peer, json={"reminder_hours": 24}).status_code == 200
    assert send(client, route, sender, "A fictional message for reminders.").status_code == 201
    future = utcnow() + timedelta(hours=25)
    assert change_db(lambda db: due_reminders(db, future)) == [peer_id]
    assert change_db(lambda db: due_reminders(db, future)) == []
    reminders = [row for row in client.get(API + "/notifications", headers=peer).json()
                 if row["type"] == "conversation_reminder"]
    assert len(reminders) == 1 and "fictional" not in reminders[0]["body"]
    assert client.delete(API + f"/notifications/{reminders[0]['id']}/reminder", headers=peer).status_code == 204
    assert client.patch(endpoint, headers=peer, json={"archived": True, "muted": True, "marked_unread": True}).status_code == 200
    sent = send(client, route, sender, "Another fictional reminder.").json()
    assert change_db(lambda db: due_reminders(db, future)) == []
    assert change_db(lambda db: db.query(Notification).filter_by(chat_message_id=sent["id"]).count()) == 0
    assert client.get(route + "/summary", headers=peer).json()["archived"]
    assert not client.get(route + "/summary", headers=sender).json()["archived"]
    assert client.patch(endpoint, headers=peer, json={"archived": False, "muted": False}).status_code == 200
    url = voice(client, route, sender).json()["voice_url"]
    change_db(lambda db: setattr(db.get(User, peer_id), "is_suspended", True))
    assert client.get(url, headers=peer).status_code == 403
    assert client.get(url, headers=sender).status_code == 404
    assert client.get(API + "/matches/search", headers=sender, params={"q": "fictional"}).json() == []


def test_moderated_voice_keeps_only_bounded_evidence_and_cascades(client):
    sender, peer, route, _ = pair(client)
    sender_id = client.get(API + "/profile/me", headers=sender).json()["user_id"]
    peer_id = client.get(API + "/profile/me", headers=peer).json()["user_id"]

    def old_report(db):
        row = Report(reporter_id=peer_id, reported_user_id=sender_id, category="other",
                     details="An earlier fictional report.")
        db.add(row)
        db.flush()
        return row.id

    first_report = change_db(old_report)
    item = voice(client, route, sender).json()
    report_path = route + f"/messages/{item['id']}/report"
    assert client.post(report_path, headers=peer, json={"category": "other", "details": "A fictional safety report."}).status_code == 201
    evidence_id = change_db(lambda db: db.query(Report.id).filter_by(chat_message_id=item["id"]).scalar())
    queue = client.get(API + "/admin/reports", headers=sender, params={"limit": 1}).json()
    assert queue[0]["id"] == evidence_id and queue[0]["chat_audio"]
    previous = client.get(API + "/admin/reports", headers=sender, params={"before_id": evidence_id, "limit": 1}).json()
    assert previous[0]["id"] == first_report and not previous[0]["chat_audio"]
    evidence_path = f"/uploads/chat-report/{evidence_id}"
    assert client.get(evidence_path, headers=peer).status_code == 404
    assert client.delete(route + f"/messages/{item['id']}?everyone=true", headers=sender).status_code == 204
    assert client.get(evidence_path, headers=sender).content == wav()
    another = voice(client, route, sender).json()
    counts = change_db(lambda db: run_retention_cleanup(db, now=utcnow() + timedelta(days=100)))
    assert counts["expired_chat_voice"] == 1 and counts["expired_chat_evidence"] == 1
    assert client.get(evidence_path, headers=sender).status_code == 404
    assert client.get(another["voice_url"], headers=peer).status_code == 404
    item = voice(client, route, sender).json()
    assert client.delete(API + "/profile/me", headers=sender).status_code == 204
    assert change_db(lambda db: db.query(ChatVoice).count()) == 0
    assert change_db(lambda db: db.query(ChatReportEvidence).count()) == 0


def test_conversation_access_ends_after_block_or_campus_change(client):
    sender, peer, route, _ = pair(client)
    peer_id = client.get(API + "/profile/me", headers=peer).json()["user_id"]
    item = voice(client, route, sender).json()
    campus = change_db(lambda db: db.get(User, peer_id).campus_id)
    alternate = change_db(lambda db: db.query(Campus.id).filter(Campus.id != campus).first()[0])
    change_db(lambda db: setattr(db.get(User, peer_id), "campus_id", alternate))
    assert client.get(item["voice_url"], headers=peer).status_code == 404
    assert client.get(item["voice_url"], headers=sender).status_code == 404
    assert client.get(route + "/context", headers=peer).status_code == 404
    change_db(lambda db: setattr(db.get(User, peer_id), "campus_id", campus))
    assert client.post(API + f"/safety/block/{peer_id}", headers=sender).status_code == 201
    assert client.get(item["voice_url"], headers=peer).status_code == 404
    assert send(client, route, peer, "A fictional post-block send.").status_code == 404
    assert client.get(route + "/messages", headers=sender).status_code == 404


def test_hidden_interests_and_private_daily_answers_are_omitted_from_starters(client):
    sender, peer, route, _ = pair(client)
    sender_id = client.get(API + "/profile/me", headers=sender).json()["user_id"]
    peer_id = client.get(API + "/profile/me", headers=peer).json()["user_id"]

    def choose_interests(db):
        own = db.get(User, sender_id).profile
        other = db.get(User, peer_id).profile
        own.interests_json = ["Orchid propagation"]
        other.interests_json = ["Orchid propagation"]
        other.discovery_json = {
            "attributes": {"hobbies": {"visible": False, "values": ["Orchid propagation"]}},
        }
        other.daily_answer_json = {"date": utcnow().date().isoformat(), "question": "A quiet day?",
                                   "answer": "A private answer", "shared": False}

    change_db(choose_interests)
    context = client.get(route + "/context", headers=sender)
    assert context.status_code == 200
    assert "orchid" not in " ".join(context.json()["starters"]).lower()
    assert "Daily Question" not in " ".join(context.json()["starters"])
    assert "A private answer" not in context.text
