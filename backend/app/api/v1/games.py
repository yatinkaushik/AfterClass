from datetime import timedelta
from hashlib import sha256
import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, UUID4, ValidationError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.models import Report, User
from app.models.chat import ChatReportEvidence
from app.models.games import Game, GameOperation, HiddenGame, MutedCampusGames
from app.models.experiences import ExperienceNotice
from app.schemas import ReportDetails
from app.security.deps import get_current_verified_user
from app.security.rate_limit import check_rate_limit
from app.services.chat import chat_write, utcnow
from app.services.game_content import CATALOGUE
from app.services.features import GAME_KINDS, GAME_OPTIONS, allowed_game_kinds, availability, feature_gate, require
from app.services.experiences import discard_notices
from app.services.game_play import conflict, game_status, game_view
from app.services.games import (
    Conversation, apply_game_action, conversation, delete_game_notices, game_notice, game_rows,
    get_game, list_games, new_game, unavailable,
)
from app.websocket.manager import ws_manager

router = APIRouter(prefix="/games/{scope}/{conversation_id}", tags=["conversation games"])


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Invitation(Draft):
    kind: Literal["vibe", "truths", "date", "rapid", "rather", "favourite", "aux", "roulette"]
    rounds: int = Field(strict=True, ge=1, le=10)
    client_id: UUID4
    replay_of: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")


class Operation(Draft):
    action: Literal["accept", "start", "decline", "withdraw", "submit", "reveal", "cancel",
                    "refine", "confirm", "finish", "save", "share", "choose_theme", "react_music",
                    "reroll", "reject_idea", "propose", "withdraw_confirmation", "cancel_plan", "confirm_occurrence"]
    client_id: UUID4
    round: int = Field(strict=True, ge=1, le=10)
    plan_revision: int | None = Field(default=None, strict=True, ge=1, le=2**31 - 1)
    data: dict = Field(default_factory=dict, max_length=8)


class Mute(Draft):
    muted: bool = Field(strict=True)


async def read_draft(request: Request, model: type[BaseModel]):
    payload = bytearray()
    async for chunk in request.stream():
        if len(payload) + len(chunk) > 8192:
            raise HTTPException(413, "Game request exceeds the body limit.")
        payload.extend(chunk)
    try:
        return model.model_validate_json(payload)
    except ValidationError:
        raise HTTPException(422, "Check the game fields and try again.") from None


def game_read(db: Session) -> None:
    if db.get_bind().dialect.name == "sqlite":
        db.connection().exec_driver_sql("BEGIN")
        db.expire_all()


async def broadcast(db: Session, scope: str, key: str, user: User, context: Conversation,
                    *, notify_peer: bool = False, clear_inbox: bool = False, remove_content: bool = False) -> None:
    try:
        conversation(db, scope, key, user)
    except HTTPException:
        return
    for player in (user.id, context.peer_id):
        await ws_manager.send_to_user(player, "game_access_changed" if remove_content else "games_changed", {})
        if clear_inbox or notify_peer and player == context.peer_id:
            await ws_manager.send_to_user(player, "notification", {})


@router.get("", dependencies=[feature_gate(*GAME_OPTIONS, any_of=True)])
def index(scope: str, conversation_id: str, before: int | None = Query(default=None, gt=0, le=2**63 - 1),
          user: User = Depends(get_current_verified_user), db: Session = Depends(get_db)):
    game_read(db)
    context = conversation(db, scope, conversation_id, user)
    return list_games(db, context, user.id, utcnow(), before, allowed_game_kinds(availability(db, user.campus_id), CATALOGUE))


@router.post("")
async def invite(scope: str, conversation_id: str, request: Request,
                 user: User = Depends(get_current_verified_user), db: Session = Depends(get_db)):
    draft = await read_draft(request, Invitation)
    chat_write(db)
    context = conversation(db, scope, conversation_id, user, write=True)
    require(availability(db, user.campus_id), GAME_KINDS.get(draft.kind, "games"))
    now = utcnow()
    game, created = new_game(db, context, user.id, draft.kind, draft.rounds, draft.client_id.hex, now, draft.replay_of)
    view = game_view(game, game_rows(db, game), user.id, now)
    if created:
        notice = game_notice(db, context, game, context.peer_id, "New game invitation")
        db.commit()
        await broadcast(db, scope, conversation_id, user, context, notify_peer=notice is not None)
    return view


@router.put("/notifications", dependencies=[feature_gate("games")])
async def set_notifications(scope: str, conversation_id: str, request: Request,
                            user: User = Depends(get_current_verified_user), db: Session = Depends(get_db)):
    draft = await read_draft(request, Mute)
    chat_write(db)
    context = conversation(db, scope, conversation_id, user, write=True)
    if not context.campus_request_id:
        raise unavailable()
    check_rate_limit(db, f"game-notifications:{user.id}", 30, commit=False)
    row = db.get(MutedCampusGames, (context.campus_request_id, user.id))
    if draft.muted and not row:
        db.add(MutedCampusGames(request_id=context.campus_request_id, user_id=user.id))
        delete_game_notices(db, context.query(db).with_entities(Game.seq).statement, user.id)
    elif not draft.muted and row:
        db.delete(row)
    db.commit()
    await ws_manager.send_to_user(user.id, "notification", {})
    await ws_manager.send_to_user(user.id, "games_changed", {})
    return {"muted": draft.muted}


@router.get("/{game_id}")
def detail(scope: str, conversation_id: str, game_id: str, user: User = Depends(get_current_verified_user),
           db: Session = Depends(get_db)):
    game_read(db)
    context = conversation(db, scope, conversation_id, user)
    game = get_game(db, context, game_id, user.id)
    require(availability(db, user.campus_id), GAME_KINDS.get(game.kind, "games"))
    return game_view(game, game_rows(db, game), user.id, utcnow())


@router.post("/{game_id}/actions")
async def act(scope: str, conversation_id: str, game_id: str, request: Request,
              user: User = Depends(get_current_verified_user), db: Session = Depends(get_db)):
    draft = await read_draft(request, Operation)
    chat_write(db)
    context = conversation(db, scope, conversation_id, user, write=True)
    game = get_game(db, context, game_id, user.id)
    flag = GAME_KINDS.get(game.kind, "games")
    flags = availability(db, user.campus_id)
    if draft.action not in {"cancel", "withdraw", "decline", "cancel_plan", "withdraw_confirmation"}:
        require(flags, flag)
    now = utcnow()
    digest = sha256(json.dumps(draft.model_dump(mode="json", exclude={"client_id"}), sort_keys=True).encode()).hexdigest()
    prior = db.get(GameOperation, (game.seq, user.id, draft.client_id.hex))
    rows = game_rows(db, game)
    if prior:
        if prior.digest != digest:
            conflict("This action was already submitted.")
        return game_view(game, rows, user.id, now)
    terminal = {"cancel": "cancelled", "decline": "declined", "withdraw": "withdrawn"}
    # Revocations remove sensitive submissions and action digests. Retrying the same terminal action is harmless.
    if terminal.get(draft.action) == game.status:
        if draft.action == "decline" and user.id != game.invitee_id or draft.action == "withdraw" and user.id != game.inviter_id:
            conflict()
        return game_view(game, {}, user.id, now) if flags[flag] else {"id": game.id, "status": game.status}
    if (draft.action in {"refine", "confirm", "finish", "reroll", "reject_idea", "propose", "withdraw_confirmation",
                         "cancel_plan", "confirm_occurrence"}
            and (not game.plan or draft.plan_revision != game.plan["revision"])):
        conflict("The plan changed. Review the current suggestion before continuing.")
    if draft.data and draft.action not in {"submit", "refine", "choose_theme", "react_music"}:
        raise HTTPException(422, "This action does not accept an answer.")
    check_rate_limit(db, f"game-actions:{user.id}", 120, commit=False)
    title = apply_game_action(db, game, context, user.id, draft.action, draft.round, draft.data, rows, now)
    game.version += 1
    if draft.action not in terminal:
        db.add(GameOperation(game_seq=game.seq, user_id=user.id, client_id=draft.client_id.hex, digest=digest))
    if draft.action == "accept":
        delete_game_notices(db, [game.seq], user.id)
    if draft.action == "cancel_plan":
        delete_game_notices(db, [game.seq])
        discard_notices(db, ExperienceNotice.game_seq == game.seq)
    notice = game_notice(db, context, game, context.peer_id, title) if title else None
    view = game_view(game, rows, user.id, now)
    db.commit()
    # Partial simultaneous answers stay private, including their progress and event timing.
    private_step = ((draft.action == "submit" and game.kind in {"vibe", "rapid", "rather", "date", "aux", "roulette"}
                     or draft.action == "confirm_occurrence" and len(game.plan.get("attendance", [])) < 2) and not title)
    if private_step:
        await ws_manager.send_to_user(user.id, "games_changed", {})
    else:
        await broadcast(db, scope, conversation_id, user, context, notify_peer=notice is not None,
                        clear_inbox=draft.action in {"accept", "cancel", "decline", "withdraw", "cancel_plan"},
                        remove_content=draft.action in ("cancel", "cancel_plan"))
    if not flags[flag]:
        return {"id": game.id, "status": game.status}
    return view


@router.delete("/{game_id}/history", status_code=204)
async def hide(scope: str, conversation_id: str, game_id: str,
               user: User = Depends(get_current_verified_user), db: Session = Depends(get_db)):
    chat_write(db)
    context = conversation(db, scope, conversation_id, user, write=True)
    game = get_game(db, context, game_id, user.id, hidden=True)
    require(availability(db, user.campus_id), GAME_KINDS.get(game.kind, "games"))
    if game_status(game, utcnow()) != "completed":
        conflict("Only completed games can be hidden.")
    if not db.get(HiddenGame, (user.id, game.seq)):
        db.add(HiddenGame(user_id=user.id, game_seq=game.seq))
        delete_game_notices(db, [game.seq], user.id)
        db.commit()
        await ws_manager.send_to_user(user.id, "game_access_changed", {})
        await ws_manager.send_to_user(user.id, "notification", {})


def report_excerpt(view: dict) -> str | None:
    peer_content = {}
    if view.get("visible_prompt", {}).get("statements"):
        peer_content["statements offered for guessing"] = view["visible_prompt"]["statements"]
    if view.get("guess_for_review"):
        peer_content["guess offered for review"] = view["guess_for_review"]
    if view.get("result"):
        peer_content["revealed responses"] = [
            {"question": row["question"]["prompt"],
             "answer": row["question"]["options"][row["other"]]
             if isinstance(row["other"], int) else row["other"]}
            for row in view["result"]["questions"] if row["other"] is not None
        ]
    if view.get("rounds"):
        peer_content["revealed rounds"] = [
            row["guess"] if row["you_authored"] else row["answer"] for row in view["rounds"]
        ]
    if view.get("partner_choices"):
        peer_content["revealed date preferences"] = view["partner_choices"]
    if view.get("aux_rounds"):
        peer_content["revealed tracks"] = [row["partner"] for row in view["aux_rounds"] if row["partner"]]
    return json.dumps(peer_content, ensure_ascii=False)[:6000] if peer_content else None


@router.post("/{game_id}/report", status_code=204)
async def report(scope: str, conversation_id: str, game_id: str, request: Request,
                 user: User = Depends(get_current_verified_user), db: Session = Depends(get_db)):
    draft = await read_draft(request, ReportDetails)
    if len(draft.details.strip()) < 5:
        raise HTTPException(422, "Describe what happened.")
    chat_write(db)
    context = conversation(db, scope, conversation_id, user, write=True)
    game = get_game(db, context, game_id, user.id)
    now = utcnow()
    check_rate_limit(db, f"game-report:{user.id}", 5, 3600, commit=False)
    report = Report(reporter_id=user.id, reported_user_id=context.peer_id, category=draft.category,
                    details=f"{CATALOGUE[game.kind]['title']} game: {draft.details.strip()}")
    db.add(report)
    db.flush()
    excerpt = report_excerpt(game_view(game, game_rows(db, game), user.id, now))
    if excerpt:
        db.add(ChatReportEvidence(report_id=report.id, reporter_id=user.id, text=excerpt,
                                  expires_at=now + timedelta(days=settings.CHAT_REPORT_RETENTION_DAYS)))
    db.commit()
