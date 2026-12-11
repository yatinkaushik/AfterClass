from uuid import uuid4

from fastapi.testclient import TestClient

from app.api.v1.discovery import _day_window
from app.core.config import settings
from app.models import Campus, Notification, User
from app.matching.discovery import BrowseFilters, candidate_page
from app.security.deps import get_db
from app.services import features
from test_api import _login, client


ADMIN = "aarav.cse@demo.afterclass.example"
MEMBER = "meera.arch@demo.afterclass.example"
CONTROL = "/api/v1/admin/features"
FLAGS = "/api/v1/features"


def test_launch_defaults_and_each_individual_campus_toggle(client: TestClient, monkeypatch):
    monkeypatch.setattr(features, "DEFAULTS", features.PRESETS["Launch V1"])
    user = _login(client, MEMBER)
    admin = _login(client, ADMIN)
    scope = client.get(CONTROL, headers=admin).json()["scope_id"]
    assert client.get(FLAGS).status_code == 401
    assert client.get(FLAGS, headers=user).json() == features.PRESETS["Launch V1"]
    for key in features.FEATURES:
        enable = client.put(CONTROL, headers=admin, json={"scope_id": scope, "changes": {key: True}})
        assert enable.status_code == 200, enable.text
        assert client.get(FLAGS, headers=user).json()[key] is True
    for key in reversed(features.FEATURES):
        assert client.put(CONTROL, headers=admin, json={"scope_id": scope, "changes": {key: False}}).status_code == 200
        assert client.get(FLAGS, headers=user).json()[key] is False
    history = client.get(CONTROL, headers=admin).json()["history"]
    assert len(history) == 2 * len(features.FEATURES)
    assert history[0]["changes"]["standouts"] == {"before": True, "after": False}


def test_roles_presets_campus_isolation_and_dependencies(client: TestClient, monkeypatch):
    monkeypatch.setattr(features, "DEFAULTS", features.PRESETS["Launch V1"])
    user = _login(client, MEMBER)
    admin = _login(client, ADMIN)
    scope = client.get(CONTROL, headers=admin).json()["scope_id"]
    session = client.app.dependency_overrides[get_db]()
    db = next(session)
    try:
        external = Campus(slug="other-campus", name="Other Campus", short_name="Other",
                          email_domain="other.example", city="Example")
        db.add(external)
        db.commit()
        different = external.id
    finally:
        session.close()
    assert client.get(CONTROL, headers=user).status_code == 403
    assert client.put(CONTROL, headers=user, json={"scope_id": scope, "preset": "Full Experience"}).status_code == 403
    for forbidden in (0, different):
        assert client.get(CONTROL, headers=admin, params={"scope_id": forbidden}).status_code == 403
        assert client.put(CONTROL, headers=admin, json={"scope_id": forbidden, "preset": "Full Experience"}).status_code == 403
    bad = client.put(CONTROL, headers=admin, json={"scope_id": scope, "changes": {"playlists": True}})
    assert bad.status_code == 422
    monkeypatch.setattr(settings, "FEATURE_FLAG_OPERATOR_EMAILS", ADMIN)
    assert client.put(CONTROL, headers=admin, json={"scope_id": 0, "preset": "Full Experience"}).status_code == 200
    assert all(client.get(FLAGS, headers=user).json().values())
    assert client.put(CONTROL, headers=admin, json={"scope_id": scope, "changes": {"music_chemistry": False}}).status_code == 200
    campus = client.get(FLAGS, headers=user).json()
    assert not campus["music_chemistry"] and not campus["same_frequency"] and not campus["playlists"]
    assert client.get(CONTROL, headers=admin, params={"scope_id": different}).json()["enabled"]["playlists"]
    assert client.put(CONTROL, headers=admin, json={"scope_id": scope, "changes": {"music_chemistry": None}}).status_code == 200
    assert client.get(FLAGS, headers=user).json()["playlists"]


def test_launch_routes_and_notifications_hide_data_without_deleting_it(client: TestClient, monkeypatch):
    monkeypatch.setattr(features, "DEFAULTS", features.PRESETS["Launch V1"])
    admin = _login(client, ADMIN)
    scope = client.get(CONTROL, headers=admin).json()["scope_id"]
    session = client.app.dependency_overrides[get_db]()
    db = next(session)
    try:
        uid = db.query(User.id).filter_by(email=ADMIN).scalar()
        row = Notification(user_id=uid, type="activity", title="Existing hangout", body="Fictional", link="/activities")
        db.add(row)
        db.commit()
        saved = row.id
    finally:
        session.close()
    for path in (
        "/discovery/collection/standouts", "/discovery/collection/same-frequency", "/discovery/collection/new-faces",
        "/discovery/weekly-pick", "/discovery/daily-question", "/discovery/date-ideas",
        "/blind-match/status", "/activities", "/games/match/1", "/double-dates", "/moments",
        "/campus-hub/events", "/campus-hub/browse/study", "/campus-hub/browse/availability",
        "/experiences/library", "/experiences/1/music", "/experiences/1/dates",
    ):
        assert client.get("/api/v1" + path, headers=admin).status_code == 404, path
    assert client.get("/api/v1/discovery/collection/most-compatible", headers=admin).is_success
    assert client.get("/api/v1/profile/export", headers=admin).is_success
    inbox = "/api/v1/notifications"
    assert saved not in {row["id"] for row in client.get(inbox, headers=admin).json()}
    assert client.put(CONTROL, headers=admin, json={"scope_id": scope, "changes": {"hangouts": True}}).is_success
    assert saved in {row["id"] for row in client.get(inbox, headers=admin).json()}


def test_disabled_game_stays_in_export_and_resumes_after_reenable(client: TestClient):
    admin = _login(client, ADMIN)
    scope = client.get(CONTROL, headers=admin).json()["scope_id"]
    match = client.get("/api/v1/matches", headers=admin).json()[0]
    path = f"/api/v1/games/match/{match['id']}"
    sent = client.post(path, headers=admin, json={"kind": "vibe", "rounds": 5, "client_id": str(uuid4())})
    assert sent.is_success
    game = sent.json()
    detail = f"{path}/{game['id']}"
    assert client.put(CONTROL, headers=admin, json={"scope_id": scope, "changes": {"games": False}}).is_success
    assert client.get(detail, headers=admin).status_code == 404
    exported = client.get("/api/v1/profile/export/games", headers=admin).json()
    assert any(record["id"] == game["id"] for record in exported["games"])
    assert client.put(CONTROL, headers=admin, json={"scope_id": scope, "changes": {"games": True}}).is_success
    resumed = client.get(detail, headers=admin).json()
    assert resumed["id"] == game["id"] and resumed["status"] == game["status"]


def test_hidden_music_is_excluded_from_enabled_collection_ranking(client: TestClient, monkeypatch):
    monkeypatch.setattr(features, "DEFAULTS", features.PRESETS["Launch V1"])
    admin = _login(client, ADMIN)
    session = client.app.dependency_overrides[get_db]()
    db = next(session)
    try:
        viewer = db.query(User).filter_by(email=ADMIN).one()
        target = db.query(User).filter(
            User.campus_id == viewer.campus_id, User.id != viewer.id, User.is_verified.is_(True),
        ).first()
        assert target is not None and target.profile is not None
        taste = {"artists": ["Private release test artist"]}
        viewer.profile.music_taste_json = taste
        target.profile.music_taste_json = taste
        db.commit()
        day, refresh = _day_window(viewer)
        hidden, _ = candidate_page(db, viewer, day, refresh, "standouts", BrowseFilters(),
                                   size=144, include_music=False)
        assert all(not candidate.signals.music for candidate in hidden)
        assert all(not any("Private release test artist" in reason for reason in candidate.signals.reasons)
                   for candidate in hidden)
        visible, _ = candidate_page(db, viewer, day, refresh, "standouts", BrowseFilters(),
                                    size=144, include_music=True)
        assert any(candidate.signals.music for candidate in visible)
    finally:
        session.close()
