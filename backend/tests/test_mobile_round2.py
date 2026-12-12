from app.core.database import get_db
from app.main import app
from app.models import User, Profile, Notification, Message, Match
from test_api import client, _login


def test_duplicate_names_verified_identity_and_public_boundaries(client):
    accounts = []
    for email in ("Round.Two@srmist.edu.in", "round.other@srmist.edu.in"):
        registration = dict(email=email, display_name="Shared Name", password="Only-a-fictional-test",
                            birth_date="2002-05-12", age_confirmed_18_plus=True)
        assert client.post("/api/v1/auth/register", json=registration).status_code == 201
        assert client.post("/api/v1/auth/register", json={**registration, "email": email.lower()}).status_code == 409
        code = client.post("/api/v1/auth/dev-outbox", json={"email": email.lower()}).json()[0]["code"]
        response = client.post("/api/v1/auth/verify", json={"email": email, "code": code})
        headers = {"Authorization": "Bearer " + response.json()["access_token"]}
        me = client.get("/api/v1/profile/me", headers=headers).json()
        assert me["display_name"] == "Shared Name" and "handle" not in me
        accounts.append(me["user_id"])
        session = app.dependency_overrides[get_db]()
        try:
            user = next(session).get(User, me["user_id"])
            assert user.institutional_identifier == email.lower().split("@")[0]
            assert user.institutional_domain == "srmist.edu.in" and user.email_verified_at
        finally:
            session.close()
    assert accounts[0] != accounts[1]
    viewer = _login(client, "aarav.cse@demo.afterclass.example")
    for path in ("discovery/feed", "matches", "discovery/likes-received", "notifications"):
        response = client.get("/api/v1/" + path, headers=viewer)
        assert response.is_success
        for key in ('"email"', '"handle"', '"institutional_identifier"', '"registration_number"', '@demo.afterclass.example'):
            assert key not in response.text


def test_crush_name_collision_needs_a_visible_choice(client):
    viewer = _login(client, "aarav.cse@demo.afterclass.example")
    session = app.dependency_overrides[get_db]()
    db = next(session)
    try:
        for profile in db.query(Profile).filter(Profile.handle.in_(("ananya.ece", "meera.arch"))):
            profile.display_name = "Shared Name"
        db.commit()
        path = "/api/v1/secret-crush"
        payload = {"display_name": "Shared Name"}
        options = client.post(path + "/choices", headers=viewer, json=payload).json()
        assert len(options) == 2 and all("handle" not in row and "email" not in row for row in options)
        assert client.post(path, headers=viewer, json=payload).status_code == 409
        assert client.post(path, headers=viewer, json={**payload, "user_id": 999999}).status_code == 409
        assert client.post(path, headers=viewer, json={**payload, "user_id": options[0]["user_id"]}).status_code == 201
    finally:
        session.close()


def test_indicators_are_owned_scoped_and_read_per_thread(client):
    viewer = _login(client, "aarav.cse@demo.afterclass.example")
    root = "/api/v1/notifications"
    def state():
        response = client.get(root + "/indicators", headers=viewer)
        assert response.status_code == 200
        return response.json()

    assert client.get(root + "/indicators").status_code == 401
    likes = client.get("/api/v1/discovery/likes-received", headers=viewer).json()
    assert state()["likes"] == sum(row["unread"] for row in likes) == 2
    client.post(f"/api/v1/discovery/likes-received/{likes[0]['user_id']}/seen", headers=viewer)
    assert state()["likes"] == 1 and not state()["secret-crush"]
    assert len(client.get("/api/v1/discovery/likes-received", headers=viewer).json()) == 2
    session = app.dependency_overrides[get_db]()
    db = next(session)
    try:
        me = db.query(Profile).filter_by(handle="aarav.cse").one().user_id
        for kind in ("verification", "discovery", "secret_crush"):
            db.add(Notification(user_id=me, type=kind, title="Review", body="Test", link="/discover"))
        before = state()["chat"]
        created = []
        for handle in ("meera.arch", "kabir.biotech"):
            peer = db.query(Profile).filter_by(handle=handle).one().user_id
            a, b = sorted((me, peer))
            match = db.query(Match).filter_by(user1_id=a, user2_id=b).first()
            if not match:
                match = Match(user1_id=a, user2_id=b, compatibility_score=0)
                db.add(match)
                db.flush()
            msg = Message(match_id=match.id, sender_id=peer, content="A synthetic note", message_type="text")
            db.add(msg)
            db.flush()
            created.append((match.id, msg.id))
        db.commit()
        assert state()["chat"] == before + 2
        assert state()["discover"] and state()["profile"] and not state()["secret-crush"]
        assert client.post(root + "/seen/discover", headers=viewer).status_code == 204
        assert not state()["discover"] and state()["profile"]
        mid, msg_id = created[-1]
        assert client.post(f"/api/v1/matches/{mid}/read/{msg_id}", headers=viewer).status_code == 204
        assert state()["chat"] == before + 1
        assert client.put(root + "/preferences", headers=viewer, json={"message": False}).is_success
        assert state()["chat"] == 0
    finally:
        session.close()
