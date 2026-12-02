"""Game examples for the two existing fictional demo accounts in a fresh development store."""
from datetime import datetime, timedelta
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models import Match
from app.models.games import Game
from app.services.game_content import snapshot
from app.services.game_play import answer, close_game, reveal


def seed_game_examples(db: Session, match: Match, now: datetime) -> None:
    first, second = match.user1_id, match.user2_id

    def example(kind: str, rounds: int, *, pending: bool = False, recent: set[str] | None = None) -> Game:
        game = Game(
            id=uuid4().hex, client_id=uuid4().hex, match_id=match.id, live_key=f"{match.id}:{kind}",
            inviter_id=second if pending else first, invitee_id=first if pending else second,
            kind=kind, round_count=rounds, status="pending" if pending else "active",
            version=1, round_no=1, phase="answer", created_at=now, expires_at=now + timedelta(days=3 if pending else 10),
            content=snapshot(kind, rounds, False, recent or set()),
        )
        db.add(game)
        db.flush()
        return game

    past_vibe = set()
    for kind in ("vibe", "rapid", "rather"):
        game = example(kind, 5)
        rows = {}
        for question in game.content["questions"]:
            for player in (first, second):
                value = 0 if question["options"] else "An outdoor study break with a friend."
                answer(db, game, rows, player, {"question_id": question["id"], "value": value})
        reveal(game, rows, now)
        if kind == "vibe":
            past_vibe = {question["id"] for question in game.content["questions"]}

    vibe = example("vibe", 5, recent=past_vibe)
    answer(db, vibe, {}, first, {"question_id": vibe.content["questions"][0]["id"], "value": 0})

    truths = example("truths", 2)
    answer(db, truths, {}, first, {
        "statements": ["I make my own bookmarks", "I can fold a paper boat in ten seconds", "I once won a quiz about birds"],
        "lie": 2, "explanation": "I came second in a quiz about trees.",
    })

    date = example("date", 1)
    selections = {"activity": "Coffee", "food": "Café snacks", "budget": "Under ₹200", "setting": "Outdoor",
                  "duration": "About an hour", "time": "Afternoon", "mood": "Good conversation"}
    choices = {key: {"option": value, "strict": False} for key, value in selections.items()}
    rows = {}
    for player in (first, second):
        answer(db, date, rows, player, {"choices": choices})
    reveal(date, rows, now)
    date.plan = {**date.plan, "confirmations": [first, second], "saved": True}
    date.shared_at = now
    close_game(date, "completed", now)

    favourite = example("favourite", 2)
    rows = {}
    for author, guest, category, value in ((first, second, "sport", "Badminton"), (second, first, "food", "Dosa")):
        answer(db, favourite, rows, author, {"category": category, "label": value, "custom": False})
        answer(db, favourite, rows, guest, {"guess": value})
        reveal(favourite, rows, now)
    example("favourite", 2, pending=True)
