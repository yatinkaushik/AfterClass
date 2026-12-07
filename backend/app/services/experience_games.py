"""Music rounds and date ideas using the existing two-person game transaction."""
from hashlib import blake2b
from itertools import product

from pydantic import ValidationError

from app.models.games import Game, GameSubmission
from app.schemas.music import TrackDraft
from app.services.date_ideas import BUDGETS, IDEAS, WINDOWS
from app.services.music_content import track_content

MUSIC_REACTIONS = ("heart", "repeat", "surprise")
DURATIONS = {"Up to 45 minutes": 45, "Up to 75 minutes": 75, "Up to two hours": 120}


def aux_answer(db, game, rows, player, data):
    from app.services.game_play import answer_at, conflict, invalid, record, values

    theme, draft = values(data, "theme_id", "track")
    if theme != game.content["questions"][game.round_no - 1]["id"] or answer_at(rows, game.round_no, player):
        conflict("This theme or submission has changed.")
    body = None
    if draft is not None:
        try:
            body = track_content(TrackDraft.model_validate(draft))
        except ValidationError:
            invalid("Enter a track title and artist, or skip this theme.")
    record(db, game, rows, player, {"track": body})
    if all(answer_at(rows, game.round_no, member) for member in (game.inviter_id, game.invitee_id)):
        game.status = "ready"


def change_theme(game, rows, player, data):
    from app.services.game_play import answer_at, conflict, round_author, values

    theme_id, = values(data, "theme_id")
    if round_author(game, game.round_no) != player or any(
        answer_at(rows, game.round_no, member) for member in (game.inviter_id, game.invitee_id)
    ):
        conflict("The theme is locked once a submission arrives.")
    used = {item["id"] for item in game.content["questions"]}
    choice = next((item for item in game.content["themes"] if item["id"] == theme_id and item["id"] not in used), None)
    if not choice:
        conflict("Choose a theme that has not been assigned to another round.")
    questions = list(game.content["questions"])
    questions[game.round_no - 1] = choice
    game.content = {**game.content, "questions": questions}


def aux_revealed(game: Game, number: int) -> bool:
    return game.kind == "aux" and game.status in ("active", "ready", "completed") and (
        1 <= number < game.round_no or game.status == "completed" and number == game.round_no
    )


def react_aux(db, game, rows, player, data):
    from app.services.game_play import answer_at, counterpart, invalid, values

    number, value = values(data, "round", "value")
    if (type(number) is not int or not aux_revealed(game, number) or value not in (*MUSIC_REACTIONS, None)
            or not (answer_at(rows, number, counterpart(game, player)) or {}).get("track")):
        invalid("Choose a reaction to a revealed song.")
    key = (number, player, "music_react")
    row = rows.get(key)
    if not row:
        row = GameSubmission(game_seq=game.seq, round_no=number, user_id=player, step="music_react", body={})
        rows[key] = row
        db.add(row)
    row.body = {"value": value}


def aux_view(game, rows, player, status):
    from app.services.game_play import answer_at, counterpart, round_author

    peer = counterpart(game, player)
    rounds = [{
        "number": number, "theme": game.content["questions"][number - 1]["prompt"],
        "yours": (answer_at(rows, number, player) or {}).get("track"),
        "partner": (answer_at(rows, number, peer) or {}).get("track"),
        "your_reaction": (answer_at(rows, number, player, "music_react") or {}).get("value"),
        "partner_reaction": (answer_at(rows, number, peer, "music_react") or {}).get("value"),
    } for number in range(1, game.round_count + 1) if aux_revealed(game, number)]
    assigned = {item["id"] for item in game.content["questions"]}
    own = answer_at(rows, game.round_no, player)
    # The first submission locks the theme. The chooser sees no peer submit indicator:
    # a theme requested after a submission receives the same neutral state-conflict response.
    return {
        "theme": game.content["questions"][game.round_no - 1],
        "available_themes": [item for item in game.content["themes"] if item["id"] not in assigned]
        if status == "active" and round_author(game, game.round_no) == player and not own else [],
        "your_answer": own, "aux_rounds": rounds,
    }


def roulette_preferences(game, data):
    from app.services.game_play import invalid, values

    choices, = values(data, "choices")
    if not isinstance(choices, dict) or set(choices) - {menu["id"] for menu in game.content["menus"]}:
        invalid("Choose a listed date preference.")
    result = {}
    for menu in game.content["menus"]:
        key = menu["id"]
        if key not in choices:
            continue
        entry = choices[key]
        if not isinstance(entry, dict):
            invalid()
        options, firm = values(entry, "options", "strict")
        if (not isinstance(options, list) or not 1 <= len(options) <= (4 if menu.get("multiple") else 1)
                or type(firm) is not bool or any(not isinstance(option, str) or option not in menu["options"] for option in options)
                or len(set(options)) != len(options)):
            invalid("Choose valid options for " + menu["label"].lower() + ".")
        result[key] = {"options": options, "strict": firm}
    return {"choices": result}


def fits_idea(selection: dict, key: str, options: list[str]) -> bool:
    if key == "budget":
        return BUDGETS.index(selection["budget"]) <= BUDGETS.index(options[0])
    if key == "duration":
        return selection["minutes"] <= DURATIONS[options[0]]
    return selection[key] in options


def suggest_date(game, rows, *, excluded=()):
    from app.services.game_play import answer_at

    preferences = [(key, rule) for uid in (game.inviter_id, game.invitee_id)
                   for key, rule in answer_at(rows, 1, uid)["choices"].items()]
    ranked = []
    for idea in IDEAS.values():
        if idea["id"] in excluded:
            continue
        settings = ("Indoor", "Outdoor") if idea["setting"] == "Either setting" else (idea["setting"],)
        for window, setting, food in product(WINDOWS, settings, idea["food"]):
            selection = {**idea, "window": window, "setting": setting, "food": food}
            fits = [fits_idea(selection, key, rule["options"]) for key, rule in preferences]
            if any(rule["strict"] and not match for (_, rule), match in zip(preferences, fits)):
                continue
            # The same session and inputs always give the same choice and stable tiebreaking.
            rotation = blake2b(f"{game.id}:{idea['id']}:{window}:{setting}:{food}".encode(), digest_size=8).digest()
            ranked.append((sum(fits), rotation, idea, window, setting, food))
    match = max(ranked, key=lambda entry: entry[:2], default=None)
    return {"idea": match[2] if match else None, "window": match[3] if match else None,
            "setting": match[4] if match else None, "food": match[5] if match else None,
            "categories": [], "revision": game.version + 1, "confirmations": [], "saved": False,
            "proposed": False, "rejected": list(excluded),
            "empty_reason": "Try adjusting a preference together." if not match else None}
