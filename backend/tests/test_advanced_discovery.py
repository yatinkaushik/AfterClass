from datetime import date, datetime, timedelta, timezone

from sqlalchemy import event, select

from app.api.v1 import discovery
from app.models import Campus, Profile, Report, User
from app.utils.profile_helpers import DISCOVERY_MIN_AGE
from test_phase3_security import isolated_client
from test_rich_profiles import login


def page(client, headers, name="for-you", **params):
    response = client.get(f"/api/v1/discovery/collection/{name}", headers=headers, params=params)
    assert response.is_success, response.text
    assert response.headers["cache-control"] == "private, no-store"
    return response.json()


def active_demo_subset(sessions, *handles):
    with sessions.begin() as db:
        ids = {}
        for user in db.scalars(select(User)):
            profile = user.profile
            if profile.handle not in handles:
                user.is_active = False
                continue
            ids[profile.handle] = user.id
            profile.interested_in_json = ["all"]
            profile.is_incognito = False
            profile.interests_json = ["Live music", "Campus walks"]
            profile.intent = "dating"
            profile.discovery_json = None
        return ids


def test_preferred_strict_reciprocal_and_private_values(isolated_client):
    client, sessions = isolated_client
    ids = active_demo_subset(sessions, "ananya.ece", "rohan.ai", "kabir.biotech")
    viewer = login(client, "ananya.ece")
    rohan = login(client, "rohan.ai")
    rohan_id, kabir_id = ids["rohan.ai"], ids["kabir.biotech"]
    owner_url = "/api/v1/profile/discovery-preferences"

    private = {"attributes": {"food": {"values": ["Private vegan answer"], "visible": False},
                              "intent": {"values": [], "visible": False},
                              "hobbies": {"values": [], "visible": False}}}
    assert client.put(owner_url, headers=rohan, json=private).is_success
    visible = next(card for card in page(client, viewer)["cards"] if card["user_id"] == rohan_id)
    assert visible["intent"] == "" and not visible["interests"] and not visible["shared_interests"]
    assert "food" not in visible["attributes"] and "compatibility_score" not in visible
    assert "Private vegan answer" not in str(visible) and "discovery_preferences" not in visible

    rule = {"matching": {"food": {"mode": "preferred", "values": ["Private vegan answer"]}}}
    assert client.put(owner_url, headers=viewer, json=rule).is_success
    assert {card["user_id"] for card in page(client, viewer)["cards"]} == {rohan_id, kabir_id}
    rule["matching"]["food"]["mode"] = "dealbreaker"
    assert client.put(owner_url, headers=viewer, json=rule).is_success
    strict = page(client, viewer)
    assert strict["has_dealbreakers"] and strict["cards"] == []
    direct = client.post("/api/v1/discovery/swipe", headers=viewer, json={"target_user_id": rohan_id, "action": "like"})
    assert direct.status_code == 404

    private["attributes"]["food"]["visible"] = True
    assert client.put(owner_url, headers=rohan, json=private).is_success
    assert [card["user_id"] for card in page(client, viewer)["cards"]] == [rohan_id]
    private["matching"] = {"languages": {"mode": "dealbreaker", "values": ["Tamil"]}}
    assert client.put(owner_url, headers=rohan, json=private).is_success
    assert page(client, viewer)["cards"] == []


def test_most_compatible_midnight_stability_rotation_and_weekly_pick(isolated_client, monkeypatch):
    client, sessions = isolated_client
    ids = active_demo_subset(sessions, "ananya.ece", "rohan.ai", "kabir.biotech", "vikram.mech")
    viewer = login(client, "ananya.ece")
    now = datetime(2026, 12, 1, 18, 29, tzinfo=timezone.utc)
    clock = [now]
    original_window = discovery._day_window
    monkeypatch.setattr(discovery, "_day_window", lambda user: original_window(user, clock[0]))
    weekly = client.get("/api/v1/discovery/weekly-pick", headers=viewer).json()
    first = page(client, viewer, "most-compatible")
    card = first["cards"][0]
    assert first["day"] == "2026-12-01"
    assert datetime.fromisoformat(first["refresh_at"]).astimezone(timezone.utc) == now + timedelta(minutes=1)
    assert card["user_id"] != weekly["card"]["user_id"]
    assert card["compatibility_reasons"] and page(client, viewer, "most-compatible") == first

    clock[0] += timedelta(minutes=2)
    second = page(client, viewer, "most-compatible")
    assert second["day"] == "2026-12-02" and second["cards"][0]["user_id"] != card["user_id"]
    old_action = {"target_user_id": card["user_id"], "action": "pass",
                  "collection": "most-compatible", "daily_period": first["day"]}
    assert client.post("/api/v1/discovery/swipe", headers=viewer, json=old_action).status_code == 409
    selected = second["cards"][0]
    choice = selected["poll"]
    assert choice
    action = {**old_action, "target_user_id": selected["user_id"], "action": "super_note",
              "daily_period": second["day"], "note": "I would try that after class.",
              "liked_item_type": "poll", "liked_item_ref": f"{choice['id']}:0"}
    assert client.post("/api/v1/discovery/swipe", headers=viewer, json=action).is_success
    assert page(client, viewer, "most-compatible")["cards"] == []
    sent = client.get("/api/v1/discovery/likes-sent", headers=viewer).json()
    assert next(item for item in sent if item["user_id"] == selected["user_id"])["poll_context"]["answer"] == choice["answers"][0]
    assert client.get("/api/v1/discovery/weekly-pick", headers=viewer).json()["card"]["user_id"] == weekly["card"]["user_id"]
    assert selected["user_id"] in ids.values()


def test_recheck_visibility_mutual_age_and_small_pool(isolated_client):
    client, sessions = isolated_client
    ids = active_demo_subset(sessions, "ananya.ece", "rohan.ai")
    viewer = login(client, "ananya.ece")
    rohan = login(client, "rohan.ai")
    target_id = ids["rohan.ai"]

    with sessions.begin() as db:
        profile = db.get(User, target_id).profile
        profile.personality_json = {**profile.personality_json, DISCOVERY_MIN_AGE: 90}
    assert page(client, viewer)["cards"] == []
    with sessions.begin() as db:
        profile = db.get(User, target_id).profile
        profile.personality_json = {**profile.personality_json, DISCOVERY_MIN_AGE: 18}
        profile.is_incognito = True
    assert page(client, viewer, "standouts")["cards"] == []
    assert client.post("/api/v1/discovery/swipe", headers=rohan, json={
        "target_user_id": ids["ananya.ece"], "action": "like", "collection": "for-you",
    }).is_success
    daily = page(client, viewer, "most-compatible")
    assert [card["user_id"] for card in daily["cards"]] == [target_id]

    def check_unavailable():
        assert page(client, viewer, "most-compatible")["cards"] == []
        action = {"target_user_id": target_id, "action": "like", "collection": "most-compatible", "daily_period": daily["day"]}
        assert client.post("/api/v1/discovery/swipe", headers=viewer, json=action).status_code in (403, 404)

    with sessions.begin() as db:
        target = db.get(User, target_id)
        campus_id = target.campus_id
        target.campus_id = db.scalar(select(Campus.id).where(Campus.slug == "iitm"))
    check_unavailable()
    with sessions.begin() as db:
        target = db.get(User, target_id)
        target.campus_id = campus_id
        target.is_suspended = True
    check_unavailable()
    with sessions.begin() as db:
        target = db.get(User, target_id)
        target.is_suspended = False
        target.profile.onboarding_completed = False
    check_unavailable()
    with sessions.begin() as db:
        db.get(User, target_id).profile.onboarding_completed = True
    assert client.post(f"/api/v1/safety/block/{target_id}", headers=viewer).is_success
    check_unavailable()


def test_second_chance_filters_reports_and_remembers_a_second_pass(isolated_client):
    client, sessions = isolated_client
    ids = active_demo_subset(sessions, "ananya.ece", "rohan.ai", "kabir.biotech", "vikram.mech")
    viewer = login(client, "ananya.ece")
    for target in ("rohan.ai", "kabir.biotech", "vikram.mech"):
        assert client.post("/api/v1/discovery/swipe", headers=viewer, json={
            "target_user_id": ids[target], "action": "pass", "collection": "for-you",
        }).is_success
    assert page(client, viewer)["cards"] == []
    with sessions.begin() as db:
        db.add(Report(reporter_id=ids["ananya.ece"], reported_user_id=ids["kabir.biotech"],
                      category="spam", details="Fictional report", status="dismissed"))
    assert client.post(f"/api/v1/safety/block/{ids['vikram.mech']}", headers=viewer).is_success
    assert [card["user_id"] for card in page(client, viewer, "second-chance")["cards"]] == [ids["rohan.ai"]]
    assert client.post("/api/v1/discovery/swipe", headers=viewer, json={
        "target_user_id": ids["kabir.biotech"], "collection": "second-chance", "action": "like",
    }).status_code == 404
    assert client.post("/api/v1/discovery/swipe", headers=viewer, json={
        "target_user_id": ids["rohan.ai"], "collection": "second-chance", "action": "pass",
    }).is_success
    assert page(client, viewer, "second-chance")["cards"] == []


def test_collections_paginate_without_per_candidate_queries(isolated_client):
    client, sessions = isolated_client
    ids = active_demo_subset(sessions, "ananya.ece")
    viewer = login(client, "ananya.ece")
    with sessions.begin() as db:
        me = db.get(User, ids["ananya.ece"])
        for index in range(72):
            user = User(email=f"fixture-{index}@srmist.edu.in", password_hash="fixture", campus_id=me.campus_id,
                        birth_date=date(2003, 2, 1), is_verified=True, age_verified_18_plus=True, is_active=True)
            user.profile = Profile(handle=f"fixture-{index}", display_name=f"Fictional student {index}",
                                   interests_json=["Live music"], prompts_json=[
                                       {"question": "First date idea", "answer": "Trade campus playlists over filter coffee."}],
                                   completed_at=datetime.now(timezone.utc) - timedelta(days=index % 5))
            db.add(user)

    engine = sessions.kw["bind"]
    queries = []
    def count(_conn, _cursor, statement, _parameters, _context, _many):
        queries.append(statement)

    event.listen(engine, "before_cursor_execute", count)
    try:
        one = page(client, viewer, "new-faces")
        assert len(queries) < 16
    finally:
        event.remove(engine, "before_cursor_execute", count)
    assert len(one["cards"]) == 36 and one["next_cursor"]
    two = page(client, viewer, "new-faces", cursor=one["next_cursor"])
    assert len(two["cards"]) == 36 and two["next_cursor"] is None
    assert not ({card["user_id"] for card in one["cards"]} & {card["user_id"] for card in two["cards"]})
    assert all("completed_at" not in card for card in one["cards"])
    assert page(client, viewer, "common-ground")["cards"]
    assert page(client, viewer, "standouts")["cards"]
