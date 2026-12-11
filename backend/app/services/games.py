"""Conversation authorization, persistence and lifecycle for interactive games."""
from dataclasses import dataclass
from datetime import datetime, timedelta
import re
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import and_, case, delete, exists, or_, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Match, Notification, User
from app.models.chat import ConversationSettings
from app.models.games import Game, GameNotice, GameOperation, GameSubmission, HiddenGame, MutedCampusGames
from app.security.rate_limit import check_rate_limit
from app.services.campus_hub import accepted_request, require_campus
from app.services.chat import aware, chat_enabled, eligible_matches, get_user_match, partner_id, utcnow
from app.services.date_ideas import WINDOWS
from app.services.game_content import CATALOGUE, snapshot
from app.services.features import allowed_game_kinds, availability
from app.services.experience_games import change_theme, react_aux, roulette_preferences, suggest_date
from app.services.game_play import (
    LIVE, SURVEYS, answer, close_game, conflict, counterpart, date_answer, game_status,
    invalid, plan_state, record, reveal, submissions, summary, values, waiting_on,
)
from app.services.notifications import add_notification, preferences

PUBLIC_ID = re.compile(r"[a-f0-9]{32}")
PAGE_SIZE = 20


@dataclass(frozen=True)
class Conversation:
    match_id: int | None
    campus_request_id: str | None
    peer_id: int
    deadline: datetime | None = None

    @property
    def link(self) -> str:
        return f"/chat/{self.match_id}" if self.match_id else "/campus?view=requests"

    def query(self, db: Session):
        column = Game.match_id if self.match_id else Game.campus_request_id
        return db.query(Game).filter(column == (self.match_id or self.campus_request_id))

    def cap(self, deadline: datetime) -> datetime:
        return min(deadline, self.deadline) if self.deadline else deadline


def unavailable() -> HTTPException:
    return HTTPException(404, "Game unavailable.")


def conversation(db: Session, scope: str, key: str, user: User, *, write: bool = False) -> Conversation:
    if not chat_enabled(user):
        raise unavailable()
    if scope == "match" and re.fullmatch(r"[1-9][0-9]{0,18}", key):
        row = get_user_match(db, int(key), user.id)
        result = Conversation(row.id, None, partner_id(row, user.id))
    elif scope == "campus" and PUBLIC_ID.fullmatch(key):
        require_campus(user)
        row, peer = accepted_request(db, key, user)
        result = Conversation(None, row.id, peer.id, aware(row.expires_at))
    else:
        raise unavailable()
    if write and db.get_bind().dialect.name != "sqlite":
        # A stable lock order also serializes limits across a player's different conversations.
        db.execute(select(User.id).where(User.id.in_((user.id, result.peer_id))).order_by(User.id).with_for_update())
        db.expire_all()
        return conversation(db, scope, key, user)
    return result


def game_participant(player: int):
    return or_(Game.inviter_id == player, Game.invitee_id == player)


def game_hidden(player: int):
    return exists().where(HiddenGame.game_seq == Game.seq, HiddenGame.user_id == player)


def get_game(db: Session, context: Conversation, game_id: str, player: int, *, hidden: bool = False) -> Game:
    if PUBLIC_ID.fullmatch(game_id):
        query = context.query(db).filter(Game.id == game_id, game_participant(player))
        if not hidden:
            query = query.filter(~game_hidden(player))
        game = query.first()
        if game and counterpart(game, player) == context.peer_id:
            return game
    raise unavailable()


def game_rows(db: Session, game: Game) -> dict:
    return submissions(db.query(GameSubmission).filter_by(game_seq=game.seq).all())


def list_games(db: Session, context: Conversation, player: int, now: datetime, before: int | None,
               kinds: list[str] | None = None) -> dict:
    kinds = list(CATALOGUE) if kinds is None else kinds
    base = context.query(db).filter(
        Game.kind.in_(kinds),
        game_participant(player),
        or_(and_(Game.inviter_id == player, Game.invitee_id == context.peer_id),
            and_(Game.invitee_id == player, Game.inviter_id == context.peer_id)),
        ~game_hidden(player),
    )
    live = and_(Game.status.in_(LIVE), Game.expires_at > now)
    running = base.filter(live).order_by(Game.seq.desc()).limit(16).all() if before is None else []
    history = base.filter(~live)
    if before:
        history = history.filter(Game.seq < before)
    recent = history.order_by(Game.seq.desc()).limit(PAGE_SIZE + 1).all()
    visible_turns = [game.seq for game in running if game.status == "active"]
    mine = {row.game_seq: submissions([row]) for row in db.query(GameSubmission).filter(
        GameSubmission.game_seq.in_(visible_turns), GameSubmission.user_id == player,
        GameSubmission.step == "answer", GameSubmission.round_no == Game.round_no, GameSubmission.game_seq == Game.seq,
    )} if visible_turns else {}
    active_games = []
    for game in running:
        card = summary(game, player, now)
        card["your_turn"] = game.status == "active" and game.phase != "plan" and waiting_on(
            game, player, mine.get(game.seq, {}),
        )
        active_games.append(card)
    return {
        "live": active_games,
        "history": [summary(game, player, now) for game in recent[:PAGE_SIZE]],
        "next_before": recent[PAGE_SIZE - 1].seq if len(recent) > PAGE_SIZE else None,
        "catalogue": [{"kind": kind, **info} for kind, info in CATALOGUE.items()
                      if kind in kinds and (context.match_id or info.get("campus"))],
        "muted": notifications_muted(db, context, player),
        "archived": archived(db, context, player),
    }


def delete_game_notices(db: Session, game_ids, player: int | None = None) -> None:
    notice_ids = select(GameNotice.notification_id).where(GameNotice.game_seq.in_(game_ids))
    statement = delete(Notification).where(Notification.id.in_(notice_ids))
    if player is not None:
        statement = statement.where(Notification.user_id == player)
    db.execute(statement.execution_options(synchronize_session=False))


def discard_game_content(db: Session, game_ids) -> None:
    delete_game_notices(db, game_ids)
    for model in (GameSubmission, GameOperation):
        db.execute(delete(model).where(model.game_seq.in_(game_ids)).execution_options(synchronize_session=False))


def discard_game(db: Session, game: Game, status: str, now: datetime) -> None:
    discard_game_content(db, [game.seq])
    close_game(game, status, now)
    game.plan = None
    game.shared_at = None
    game.version += 1


def new_game(db: Session, context: Conversation, player: int, kind: str, count: int, client_id: str,
             now: datetime, replay_of: str | None = None) -> tuple[Game, bool]:
    info = CATALOGUE[kind]
    if not context.match_id and not info.get("campus"):
        raise unavailable()
    if count not in info["rounds"]:
        raise HTTPException(422, "Choose a supported round length.")
    prior = db.query(Game).filter_by(inviter_id=player, client_id=client_id).first()
    if prior:
        if (prior.match_id, prior.campus_request_id, prior.kind, prior.round_count, prior.invitee_id) == (
                context.match_id, context.campus_request_id, kind, count, context.peer_id):
            return prior, False
        conflict("This invitation was already sent.")
    if replay_of:
        source = get_game(db, context, replay_of, player)
        if source.status != "completed" or source.kind != kind or source.round_count != count:
            conflict("Choose a completed game to replay.")
    # Check the key before taking invitation quota. Repeated clicks receive the same live game.
    live_key = f"{context.match_id or context.campus_request_id}:{kind}"
    active = db.query(Game).filter_by(live_key=live_key).first()
    if active and game_status(active, now) != "expired":
        if active.inviter_id == player and active.status == "pending" and active.round_count == count:
            return active, False
        conflict("This conversation already has this game open.")
    if active:
        discard_game(db, active, "expired", now)
        db.flush()
    recent_decline = context.query(db).filter(
        Game.kind == kind, Game.status == "declined", Game.inviter_id == player,
        Game.closed_at > now - timedelta(minutes=30),
    ).first()
    if recent_decline:
        conflict("Give this conversation a little time before sending that invitation again.")
    limit = settings.GAME_MAX_ACTIVE
    for participant in (player, context.peer_id):
        count_open = db.query(Game.seq).filter(
            game_participant(participant), Game.status.in_(LIVE), Game.expires_at > now,
        ).limit(limit).count()
        if count_open >= limit:
            conflict("This conversation cannot open another game right now. Try again after a game ends.")
    check_rate_limit(db, f"game-invites:{player}", settings.GAME_INVITES_PER_HOUR, 3600, commit=False)
    recent_ids = set()
    if kind in SURVEYS or kind == "aux":
        for (content,) in context.query(db).with_entities(Game.content).filter(Game.kind == kind).order_by(
                Game.seq.desc()).limit(8):
            recent_ids.update(question["id"] for question in content.get("questions", []))
    game = Game(id=uuid4().hex, client_id=client_id, live_key=live_key, match_id=context.match_id,
                campus_request_id=context.campus_request_id, inviter_id=player, invitee_id=context.peer_id,
                kind=kind, round_count=count, status="pending", created_at=now,
                expires_at=context.cap(now + timedelta(hours=settings.GAME_INVITE_HOURS)),
                content=snapshot(kind, count, not context.match_id, recent_ids))
    db.add(game)
    db.flush()
    return game, True


def archived(db: Session, context: Conversation, player: int) -> bool:
    row = db.get(ConversationSettings, (context.match_id, player)) if context.match_id else None
    return bool(row and row.archived)


def notifications_muted(db: Session, context: Conversation, player: int) -> bool:
    if context.match_id:
        row = db.get(ConversationSettings, (context.match_id, player))
        return bool(row and row.muted)
    return db.get(MutedCampusGames, (context.campus_request_id, player)) is not None


def game_notice(db: Session, context: Conversation, game: Game, player: int, title: str) -> Notification | None:
    if notifications_muted(db, context, player) or archived(db, context, player):
        return None
    if game.kind in {"aux", "roulette"} and db.scalar(select(Notification.id).join(
        GameNotice, Notification.id == GameNotice.notification_id,
    ).where(GameNotice.game_seq == game.seq, Notification.user_id == player, Notification.title == title,
            Notification.created_at > utcnow() - timedelta(minutes=10)).limit(1)):
        return None
    notice = add_notification(db, Notification(
        user_id=player, type="game", title=title, body="Open your conversation to see the game.", link=context.link,
    ))
    if notice:
        db.flush()
        db.add(GameNotice(notification_id=notice.id, game_seq=game.seq))
    return notice


def allowed_game_notices(db: Session, user: User, ids: list[int], now: datetime) -> set[int]:
    if not ids or not chat_enabled(user) or not preferences(user.profile)["game"]:
        return set()
    rows = db.query(GameNotice.notification_id, Game.match_id, Game.campus_request_id).join(
        Game, Game.seq == GameNotice.game_seq,
    ).filter(
        GameNotice.notification_id.in_(ids), game_participant(user.id), ~game_hidden(user.id),
        Game.kind.in_(allowed_game_kinds(availability(db, user.campus_id), CATALOGUE)),
        or_(Game.status == "completed", and_(Game.status.in_(LIVE), Game.expires_at > now)),
    ).all()
    matches = {row.match_id for row in rows if row.match_id}
    allowed_matches = {row[0] for row in eligible_matches(db, user).with_entities(Match.id).filter(
        Match.id.in_(matches), ~exists().where(
            ConversationSettings.match_id == Match.id, ConversationSettings.user_id == user.id,
            or_(ConversationSettings.muted.is_(True), ConversationSettings.archived.is_(True)),
        ),
    )} if matches else set()
    campus = {row.campus_request_id for row in rows if row.campus_request_id}
    campus -= {row[0] for row in db.query(MutedCampusGames.request_id).filter(
        MutedCampusGames.user_id == user.id, MutedCampusGames.request_id.in_(campus),
    )} if campus else set()
    allowed_campus = set()
    for request_id in campus:
        try:
            accepted_request(db, request_id, user)
            allowed_campus.add(request_id)
        except HTTPException:
            continue
    return {row.notification_id for row in rows
            if row.match_id in allowed_matches or row.campus_request_id in allowed_campus}


def apply_game_action(db: Session, game: Game, context: Conversation, player: int, action: str,
                      number: int | None, data: dict, rows: dict, now: datetime) -> str | None:
    """Return a generic notice title for the other player, when useful."""
    status = game_status(game, now)
    if number is not None and number != game.round_no:
        conflict()
    if action == "accept" and status == "pending" and player == game.invitee_id:
        game.status = "accepted"
        game.expires_at = context.cap(now + timedelta(days=settings.GAME_ACTIVE_DAYS))
        return "Game invitation accepted"
    if action == "start" and status == "accepted":
        game.status = "active"
        return "A game is ready to play"
    if action == "decline" and status == "pending" and player == game.invitee_id:
        discard_game(db, game, "declined", now)
        return None
    if action == "withdraw" and status == "pending" and player == game.inviter_id:
        discard_game(db, game, "withdrawn", now)
        return None
    if action == "cancel" and status in ("accepted", "active", "ready"):
        discard_game(db, game, "cancelled", now)
        return None
    if game.kind == "aux":
        if action == "choose_theme" and status == "active":
            change_theme(game, rows, player, data)
            return None
        if action == "react_music" and status in ("active", "ready", "completed"):
            react_aux(db, game, rows, player, data)
            return None
    if action == "submit" and status == "active" and game.phase != "plan":
        phase = game.phase
        answer(db, game, rows, player, data)
        if game.status == "ready":
            return "Game answers are ready to reveal"
        if phase != game.phase:
            return "It’s your turn in a game"
        return None
    if action == "reveal" and status == "ready":
        reveal(game, rows, now)
        if game.phase == "plan":
            return "Your date suggestion is ready"
        if game.status == "completed":
            return "Game completed"
        if game.kind == "aux":
            return "A new music theme is ready"
        return "It’s your turn in a game" if waiting_on(game, context.peer_id, rows) else None
    if game.kind == "roulette" and status == "active" and game.phase == "plan":
        plan = game.plan
        if plan.get("bucket_id"):
            if action == "refine":
                window, = values(data, "window")
                if window is not None and window not in WINDOWS:
                    invalid("Choose a general time window.")
                if window != plan["window"]:
                    game.plan = {**plan, "window": window, "revision": game.version + 1, "confirmations": []}
                    return "Date proposal updated"
                return None
        elif action == "refine":
            record(db, game, rows, player, roulette_preferences(game, data))
            game.plan = suggest_date(game, rows, excluded=plan.get("rejected", []))
            return "Date proposal updated" if plan["proposed"] else None
        if action in {"reroll", "reject_idea"} and not plan["proposed"]:
            excluded = [*plan.get("rejected", []), *([plan["idea"]["id"]] if plan.get("idea") else [])]
            game.plan = suggest_date(game, rows, excluded=excluded)
            if action == "reject_idea":
                game.plan = {**game.plan, "idea": None, "window": None, "setting": None, "food": None,
                             "empty_reason": "Suggestion set aside."}
            return None
        if action == "propose" and plan.get("idea") and not plan["proposed"]:
            game.plan = {**plan, "proposed": True, "revision": game.version + 1}
            return "Review a date proposal"
    if game.kind == "date" and action == "refine" and status == "active" and game.phase == "plan":
        if game.version >= 40:
            conflict("This plan has reached its revision limit.")
        date_answer(db, game, rows, player, data, refine=True)
        return None
    if action == "confirm" and status == "active" and game.phase == "plan":
        plan = game.plan
        if (not plan.get("proposed", True) or game.kind == "roulette" and not plan.get("idea")
                or any(category["suggested"] is None for category in plan["categories"])):
            conflict("Resolve the firm preferences before confirming this plan.")
        if player not in plan["confirmations"]:
            game.plan = {**plan, "confirmations": [*plan["confirmations"], player]}
            if len(game.plan["confirmations"]) == 2:
                close_game(game, "completed", now)
                return "Date plan confirmed by both participants"
        return None
    if action == "withdraw_confirmation" and status == "active" and game.phase == "plan":
        game.plan = {**game.plan, "confirmations": [uid for uid in game.plan["confirmations"] if uid != player]}
        return None
    if action == "cancel_plan" and status in {"active", "completed"} and plan_state(game) in {"proposed", "awaiting confirmation", "agreed"}:
        game.plan = {**game.plan, "cancelled": True, "confirmations": [], "attendance": []}
        game.shared_at = None
        close_game(game, "completed", now)
        return "Date plan cancelled"
    if action == "confirm_occurrence" and plan_state(game) in {"agreed", "completed"}:
        if player not in game.plan.get("attendance", []):
            game.plan = {**game.plan, "attendance": [*game.plan.get("attendance", []), player]}
        return None
    if action == "finish" and status == "active" and game.phase == "plan":
        game.plan = {**game.plan, "confirmations": []}
        close_game(game, "completed", now)
        return "Game completed"
    if action in {"save", "share"} and plan_state(game) in {"agreed", "completed"}:
        game.plan = {**game.plan, "saved": True}
        if action == "share" and not game.shared_at:
            game.shared_at = now
            return "A date plan was shared in your conversation"
        return None
    conflict()


def cleanup_games(db: Session, now: datetime) -> dict[str, int]:
    expired = db.query(Game).filter(Game.status.in_(LIVE), Game.expires_at <= now).order_by(
        Game.expires_at).limit(200).all()
    for game in expired:
        close_game(game, "expired", now)
        game.plan = None
        game.version += 1
    discard_game_content(db, [game.seq for game in expired])
    old = select(Game.seq).where(Game.closed_at <= now - timedelta(days=settings.GAME_HISTORY_DAYS)).order_by(
        Game.closed_at).limit(200)
    ids = list(db.scalars(old))
    if ids:
        delete_game_notices(db, ids)
        db.execute(delete(Game).where(Game.seq.in_(ids)).execution_options(synchronize_session=False))
    return {"expired_games": len(expired), "deleted_games": len(ids)}


def revoke_game_notices(db: Session, user_id: int) -> None:
    delete_game_notices(db, select(Game.seq).where(game_participant(user_id)))


def end_games(db: Session, scope, now: datetime, *, active_only: bool = False) -> None:
    # Matches can become active again after a new reciprocal like. End old game consent here.
    eligible = and_(scope, Game.status.in_(LIVE if active_only else (*LIVE, "completed")))
    discard_game_content(db, select(Game.seq).where(eligible))
    db.execute(update(Game).where(eligible).values(
        live_key=None, status="cancelled", closed_at=now, plan=None, shared_at=None, version=Game.version + 1,
    ).execution_options(synchronize_session=False))


def game_peers(db: Session, user_id: int) -> list[int]:
    return list(db.scalars(select(
        case((Game.inviter_id == user_id, Game.invitee_id), else_=Game.inviter_id),
    ).where(game_participant(user_id), Game.status.in_((*LIVE, "completed"))).distinct()))


def export_games(db: Session, owner: User, now: datetime, before: int | None = None) -> dict:
    query = db.query(Game).filter(game_participant(owner.id), ~game_hidden(owner.id), or_(
        Game.status == "completed", and_(Game.status.in_(LIVE), Game.expires_at > now),
    ))
    if before:
        query = query.filter(Game.seq < before)
    page = query.order_by(Game.seq.desc()).limit(51).all()
    games = page[:50]
    own = {}
    for row in db.query(GameSubmission).filter(
        GameSubmission.game_seq.in_([game.seq for game in games]), GameSubmission.user_id == owner.id,
    ).order_by(GameSubmission.round_no, GameSubmission.step) if games else []:
        own.setdefault(row.game_seq, []).append({"round": row.round_no, "step": row.step, "answer": row.body})
    return {
        "games": [{
            **summary(game, owner.id, now), "question_snapshot": game.content, "my_submissions": own.get(game.seq, []),
        } for game in games],
        "next_before": games[-1].seq if len(page) > len(games) else None,
    }
