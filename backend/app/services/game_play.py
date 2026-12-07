"""Game rules and participant-specific projections. The caller owns the write transaction."""
from datetime import datetime

from fastapi import HTTPException

from app.models.games import Game, GameSubmission
from app.moderation.guardrails import check_text_safety
from app.services.chat import aware
from app.services.experience_games import aux_answer, aux_view, roulette_preferences, suggest_date

LIVE = ("pending", "accepted", "active", "ready")
SURVEYS = {"vibe", "rapid", "rather"}
TURNS = {"truths", "favourite"}


def game_status(game: Game, now: datetime) -> str:
    return "expired" if game.status in LIVE and aware(game.expires_at) <= now else game.status


def close_game(game: Game, state: str, now: datetime) -> None:
    game.status = state
    game.live_key = None
    game.closed_at = now


def counterpart(game: Game, player: int) -> int:
    return game.invitee_id if player == game.inviter_id else game.inviter_id


def round_author(game: Game, round_no: int) -> int:
    return game.inviter_id if round_no % 2 else game.invitee_id


def conflict(message: str = "This action is no longer available. Refresh the game to continue.") -> None:
    raise HTTPException(409, message)


def invalid(message: str = "Choose a valid game answer.") -> None:
    raise HTTPException(422, message)


def safe_text(value: object, limit: int, *, optional: bool = False) -> str:
    if not isinstance(value, str) or len(value) > limit:
        invalid(f"Use up to {limit} characters.")
    value = value.strip()
    if not value and not optional:
        invalid("Write an answer or choose Skip when available.")
    ok, reason = check_text_safety(value)
    if not ok:
        invalid(reason)
    if any(ord(char) < 32 and char not in "\n\t" for char in value):
        invalid("Remove unsupported control characters.")
    return value


def values(data: dict, *keys: str) -> tuple:
    if data.keys() != set(keys):
        invalid()
    return tuple(data[key] for key in keys)


def submissions(rows: list[GameSubmission]) -> dict[tuple[int, int, str], GameSubmission]:
    return {(row.round_no, row.user_id, row.step): row for row in rows}


def answer_at(rows: dict, round_no: int, player: int, step: str = "answer") -> dict | None:
    row = rows.get((round_no, player, step))
    return row.body if row else None


def record(db, game: Game, rows: dict, player: int, body: dict, step: str = "answer") -> None:
    key = (game.round_no, player, step)
    if key in rows:
        rows[key].body = body
        return
    row = GameSubmission(game_seq=game.seq, round_no=game.round_no, user_id=player, step=step, body=body)
    rows[key] = row
    db.add(row)


def waiting_on(game: Game, player: int, rows: dict) -> bool:
    if game.kind in TURNS:
        author = round_author(game, game.round_no)
        return player == (counterpart(game, author) if game.phase == "guess" else author)
    own = answer_at(rows, game.round_no, player) or {}
    return len(own) < len(game.content["questions"]) if game.kind in SURVEYS else not own


def survey_answer(db, game: Game, rows: dict, player: int, data: dict) -> None:
    question_id, value = values(data, "question_id", "value")
    question = next((question for question in game.content["questions"] if question["id"] == question_id), None)
    if not question:
        invalid()
    if value is not None:
        if question["options"]:
            if type(value) is not int or not 0 <= value < len(question["options"]):
                invalid()
        else:
            value = safe_text(value, 160)
    own = answer_at(rows, 1, player) or {}
    if question_id in own:
        conflict("This answer has already been saved.")
    record(db, game, rows, player, {**own, question_id: value})
    if all(not waiting_on(game, user, rows) for user in (game.inviter_id, game.invitee_id)):
        game.status = "ready"


def turn_answer(db, game: Game, rows: dict, player: int, data: dict) -> None:
    if not waiting_on(game, player, rows):
        conflict("Wait for the other participant to take their turn.")
    if game.phase == "answer":
        if game.kind == "truths":
            statements, lie, explanation = values(data, "statements", "lie", "explanation")
            if not isinstance(statements, list) or len(statements) != 3 or type(lie) is not int or not 0 <= lie < 3:
                invalid("Write three statements and mark the invented one.")
            statements = [safe_text(value, 160) for value in statements]
            if len({value.casefold() for value in statements}) != 3:
                invalid("Write three different statements.")
            body = {"statements": statements, "lie": lie, "explanation": safe_text(explanation, 240, optional=True)}
        else:
            category, label, custom = values(data, "category", "label", "custom")
            menu = next((menu for menu in game.content["menus"] if menu["id"] == category), None)
            if not menu or type(custom) is not bool:
                invalid("Choose a category and enter a favourite.")
            if custom:
                label = safe_text(label, 100)
            elif label not in menu["options"]:
                invalid()
            body = {"category": category, "label": label, "custom": custom}
        record(db, game, rows, player, body)
        game.phase = "guess"
    elif game.phase == "guess":
        guess, = values(data, "guess")
        secret = answer_at(rows, game.round_no, counterpart(game, player))
        if game.kind == "truths":
            if type(guess) is not int or not 0 <= guess < 3:
                invalid("Choose one statement.")
        elif secret["custom"]:
            guess = safe_text(guess, 100)
        else:
            menu = next(menu for menu in game.content["menus"] if menu["id"] == secret["category"])
            if guess not in menu["options"]:
                invalid()
        record(db, game, rows, player, {"guess": guess}, "guess")
        if game.kind == "favourite" and secret["custom"]:
            game.phase = "judge"
        else:
            game.status = "ready"
    else:
        judgement, = values(data, "judgement")
        if judgement not in ("correct", "close", "different"):
            invalid()
        record(db, game, rows, player, {"judgement": judgement}, "judge")
        game.status = "ready"


def date_choices(game: Game, data: dict) -> dict:
    choices, = values(data, "choices")
    if not isinstance(choices, dict) or choices.keys() != {menu["id"] for menu in game.content["menus"]}:
        invalid("Choose a preference in each date category.")
    for menu in game.content["menus"]:
        choice = choices[menu["id"]]
        if not isinstance(choice, dict):
            invalid()
        option, strict = values(choice, "option", "strict")
        if option not in menu["options"] or type(strict) is not bool:
            invalid()
        if strict and option in {"Flexible budget", "Either setting"}:
            invalid("Choose a specific option for a firm preference.")
    return choices


def build_plan(game: Game, rows: dict) -> dict:
    first = answer_at(rows, 1, game.inviter_id)
    second = answer_at(rows, 1, game.invitee_id)
    categories = []
    for menu in game.content["menus"]:
        key = menu["id"]
        left, right = first[key], second[key]
        must = {choice["option"] for choice in (left, right) if choice["strict"]}
        allowed = [
            option for option in dict.fromkeys((left["option"], right["option"]))
            if not must or must == {option}
        ]
        categories.append({"id": key, "label": menu["label"], "alternatives": allowed,
                           "suggested": allowed[0] if allowed else None})
    return {"categories": categories, "confirmations": [], "revision": game.version + 1, "saved": False}


def date_answer(db, game: Game, rows: dict, player: int, data: dict, *, refine: bool = False) -> None:
    if not refine and not waiting_on(game, player, rows):
        conflict("Your preferences are already saved.")
    record(db, game, rows, player, date_choices(game, data))
    if refine:
        game.plan = build_plan(game, rows)
    elif all(not waiting_on(game, user, rows) for user in (game.inviter_id, game.invitee_id)):
        game.status = "ready"


def answer(db, game: Game, rows: dict, player: int, data: dict) -> None:
    if game.kind in SURVEYS:
        survey_answer(db, game, rows, player, data)
    elif game.kind in TURNS:
        turn_answer(db, game, rows, player, data)
    elif game.kind == "aux":
        aux_answer(db, game, rows, player, data)
    elif game.kind == "roulette":
        if not waiting_on(game, player, rows):
            conflict("Your preferences are already saved.")
        record(db, game, rows, player, roulette_preferences(game, data))
        if all(not waiting_on(game, uid, rows) for uid in (game.inviter_id, game.invitee_id)):
            game.status = "ready"
    else:
        date_answer(db, game, rows, player, data)


def reveal(game: Game, rows: dict, now: datetime) -> None:
    if game.kind in ("date", "roulette"):
        game.plan = build_plan(game, rows) if game.kind == "date" else suggest_date(game, rows)
        game.phase = "plan"
        game.status = "active"
    elif (game.kind in TURNS or game.kind == "aux") and game.round_no < game.round_count:
        game.round_no += 1
        game.phase = "answer"
        game.status = "active"
    else:
        close_game(game, "completed", now)


def survey_result(game: Game, rows: dict, player: int) -> dict:
    first = answer_at(rows, 1, player)
    second = answer_at(rows, 1, counterpart(game, player))
    results = []
    for question in game.content["questions"]:
        mine, other = first[question["id"]], second[question["id"]]
        skipped = mine is None or other is None
        shared = not skipped and (mine == other if isinstance(mine, int) else mine.casefold() == other.casefold())
        results.append({"question": question, "mine": mine, "other": other, "skipped": skipped, "shared": shared})
    follow_up = next((entry for entry in results if not entry["skipped"] and not entry["shared"]), None)
    return {
        "questions": results,
        "compared": sum(not entry["skipped"] for entry in results),
        "shared": sum(entry["shared"] for entry in results),
        "starter": "What made you pick your different answers?" if follow_up else
        "Was there an answer you were surprised to share?" if any(entry["shared"] for entry in results) else None,
    }


def turn_result(game: Game, rows: dict, player: int, number: int) -> dict:
    author = round_author(game, number)
    secret = answer_at(rows, number, author)
    guess = answer_at(rows, number, counterpart(game, author), "guess")["guess"]
    result = {"round": number, "you_authored": player == author, "answer": secret, "guess": guess}
    if game.kind == "favourite":
        judgement = answer_at(rows, number, author, "judge")
        result["judgement"] = judgement["judgement"] if judgement else "correct" if secret["label"] == guess else "different"
    return result


def summary(game: Game, player: int, now: datetime) -> dict:
    status = game_status(game, now)
    return {
        "id": game.id, "kind": game.kind, "status": status, "invited_by_you": game.inviter_id == player,
        "round": game.round_no, "round_count": game.round_count, "expires_at": aware(game.expires_at),
        "shared_at": aware(game.shared_at) if status == "completed" and game.shared_at else None,
    }


def plan_state(game: Game) -> str | None:
    plan = game.plan
    if not plan:
        return None
    if plan.get("cancelled"):
        return "cancelled"
    if len(plan["confirmations"]) == 2:
        return "completed" if len(plan.get("attendance", [])) == 2 else "agreed"
    if game.status == "completed":
        return "finished"
    if not plan.get("proposed", True):
        return "suggested"
    return "awaiting confirmation" if plan["confirmations"] else "proposed"


def game_view(game: Game, rows: dict, player: int, now: datetime) -> dict:
    view = summary(game, player, now)
    status = view["status"]
    if status not in ("active", "ready", "completed"):
        return view
    other = counterpart(game, player)
    own = answer_at(rows, game.round_no, player)
    view.update({"content_version": game.content["version"], "phase": game.phase,
                 "your_turn": status == "active" and game.phase != "plan" and waiting_on(game, player, rows)})
    if game.kind in SURVEYS:
        view.update({"questions": game.content["questions"], "your_answers": own or {}})
        if status == "completed":
            view["result"] = survey_result(game, rows, player)
    elif game.kind == "aux":
        view.update(aux_view(game, rows, player, status))
    elif game.kind in TURNS:
        author = round_author(game, game.round_no)
        view.update({"you_author": author == player,
                     "rounds": [turn_result(game, rows, player, number) for number in range(
                         1, game.round_no + (status == "completed"))]})
        if status == "completed":
            return view
        if game.kind == "favourite":
            view["menus"] = game.content["menus"]
        if own:
            view["your_answer"] = own
        if author != player and game.phase != "answer":
            secret = answer_at(rows, game.round_no, other)
            if game.kind == "truths":
                view["visible_prompt"] = {"statements": secret["statements"]}
            else:
                view["visible_prompt"] = {"category": secret["category"], "custom": secret["custom"]}
        if author == player and game.phase == "judge":
            view["guess_for_review"] = answer_at(rows, game.round_no, other, "guess")["guess"]
    else:
        view["menus"] = game.content["menus"]
        if game.kind == "roulette":
            view["roulette_choices"] = (own or {}).get("choices", {})
        else:
            view["your_choices"] = own
        if game.plan:
            if game.kind == "date":
                view["partner_choices"] = answer_at(rows, 1, other)
            plan = {key: value for key, value in game.plan.items() if key not in ("attendance", "rejected", "reflection_notice")}
            view["plan"] = {**plan, "state": plan_state(game), "confirmed_occurrence": player in game.plan.get("attendance", []),
                            "confirmations": {"you": player in plan["confirmations"], "partner": other in plan["confirmations"]}}
    return view
