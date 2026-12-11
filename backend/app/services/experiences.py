"""Authorization and projections for shared music and date experiences."""
from datetime import timedelta
from hashlib import sha256
import json
import re

from fastapi import HTTPException
from sqlalchemy import and_, delete, exists, or_, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Match, Message, Notification, Profile, User
from app.models.campus_hub import CampusMessage
from app.models.chat import ConversationSettings
from app.models.experiences import (
    DateBucketChoice, DateBucketItem, DateReflection, ExperienceNotice, MusicShare, PlaylistTrack, SharedPlaylist, TrackReaction,
)
from app.models.games import Game
from app.services.chat import aware, chat_enabled, eligible_matches, utcnow
from app.services.game_play import game_status, plan_state, summary
from app.services.games import Conversation, conversation, game_hidden, notifications_muted, archived
from app.services.notifications import add_notification, preferences
from app.websocket.manager import ws_manager

IDENTIFIER = re.compile(r"[a-f0-9]{32}")


def unavailable():
    return HTTPException(404, "Experience unavailable.")


def deadline(now):
    return now - timedelta(days=settings.EXPERIENCE_RETENTION_DAYS)


def signature(value: object) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return sha256(payload.encode()).hexdigest()


def experience_scope(db: Session, match_id: int, user: User, *, write: bool = False) -> Conversation:
    return conversation(db, "match", str(match_id), user, write=write)


def playlist_row(db: Session, context: Conversation, playlist_id: str, now, *, editable: bool = False) -> SharedPlaylist:
    row = db.get(SharedPlaylist, playlist_id) if IDENTIFIER.fullmatch(playlist_id) else None
    if not row or row.match_id != context.match_id or row.status == "closed" or aware(row.updated_at) <= deadline(now):
        raise unavailable()
    if editable and row.status != "active":
        raise HTTPException(409, "This playlist is archived.")
    return row


def playlist_card(row: SharedPlaylist, viewer: int) -> dict:
    return {"id": row.id, "title": row.title, "description": row.description, "status": row.status,
            "version": row.version, "mine": row.owner_id == viewer,
            "expires_at": aware(row.updated_at) + timedelta(days=settings.EXPERIENCE_RETENTION_DAYS)}


def playlist_output(db: Session, row: SharedPlaylist, user: User, context: Conversation) -> dict:
    tracks = list(db.scalars(select(PlaylistTrack).where(PlaylistTrack.playlist_id == row.id)
                             .order_by(PlaylistTrack.position, PlaylistTrack.id).limit(settings.PLAYLIST_TRACK_LIMIT)))
    people = dict(db.execute(select(Profile.user_id, Profile.display_name)
                             .where(Profile.user_id.in_((user.id, context.peer_id)))).all())
    by_track = {}
    for reaction in db.scalars(select(TrackReaction).where(TrackReaction.track_id.in_([item.id for item in tracks]))):
        by_track.setdefault(reaction.track_id, {})[reaction.user_id] = reaction.value
    return {**playlist_card(row, user.id),
            "can_delete": row.owner_id == user.id and all(item.author_id == user.id for item in tracks),
            "tracks": [{"id": item.id, **item.content, "author": people.get(item.author_id, "Connection"),
                        "mine": item.author_id == user.id, "my_reaction": by_track.get(item.id, {}).get(user.id),
                        "partner_reaction": by_track.get(item.id, {}).get(context.peer_id)} for item in tracks]}


def bucket_row(db: Session, context: Conversation, item_id: str, now) -> DateBucketItem:
    row = db.get(DateBucketItem, item_id) if IDENTIFIER.fullmatch(item_id) else None
    if not row or row.match_id != context.match_id or aware(row.created_at) <= deadline(now):
        raise unavailable()
    return row


def visible_date_plan(game: Game, now) -> bool:
    return bool(game.plan and (game_status(game, now) == "active" or (
        game.status == "completed" and game.closed_at
        and aware(game.closed_at) > now - timedelta(days=settings.GAME_HISTORY_DAYS)
    )))


def bucket_items(db: Session, context: Conversation, viewer: int, now, offset: int) -> tuple[list[dict], int | None]:
    rows = list(db.scalars(select(DateBucketItem).where(DateBucketItem.match_id == context.match_id,
        DateBucketItem.created_at > deadline(now)).order_by(DateBucketItem.created_at.desc(), DateBucketItem.id)
        .offset(offset).limit(25)))
    ids = [row.id for row in rows[:24]]
    choices = {(c.item_id, c.user_id): c for c in db.scalars(select(DateBucketChoice)
               .where(DateBucketChoice.item_id.in_(ids), DateBucketChoice.user_id.in_((viewer, context.peer_id))))}
    games = {game.seq: game for game in db.scalars(context.query(db).filter(
        Game.seq.in_([row.game_seq for row in rows if row.game_seq]), ~game_hidden(viewer),
    ).statement) if visible_date_plan(game, now)}
    result = []
    for row in rows[:24]:
        own = choices.get((row.id, viewer))
        other = choices.get((row.id, context.peer_id))
        game = games.get(row.game_seq)
        state = plan_state(game) if game else None
        result.append({"id": row.id, "idea": row.idea, "mine": row.owner_id == viewer,
                       "interested": bool(own and own.interested), "saved": bool(own and own.saved),
                       "both_interested": bool(own and own.interested and other and other.interested),
                       "plan": summary(game, viewer, now) if game else None, "state": state})
    return result, offset + 24 if len(rows) > 24 and offset < 1200 else None


def date_plan(db: Session, context: Conversation, game_id: str, viewer: int) -> Game:
    from app.services.games import get_game
    from app.services.features import availability, require

    game = get_game(db, context, game_id, viewer)
    if game.kind == "roulette":
        require(availability(db, db.get(User, viewer).campus_id), "date_roulette")
    if game.kind not in ("date", "roulette") or not visible_date_plan(game, utcnow()):
        raise unavailable()
    return game


def reflection_match(rows) -> bool:
    return len(rows) == 2 and all(row.occurred is True and row.again is True and row.share_interest for row in rows)


def reflection_view(db: Session, game: Game, viewer: int) -> dict:
    revision = game.plan["revision"]
    if plan_state(game) not in ("agreed", "completed"):
        raise unavailable()
    rows = list(db.scalars(select(DateReflection).where(DateReflection.game_seq == game.seq,
        DateReflection.revision == revision, DateReflection.updated_at > deadline(utcnow()))))
    owner = next((row for row in rows if row.user_id == viewer), None)
    own = {key: getattr(owner, key) for key in ("occurred", "enjoyed", "again", "share_interest", "note")} if owner else None
    return {"revision": revision, "own": own, "mutual_interest": reflection_match(rows)}


def notify_experience(db: Session, context: Conversation, recipient: int, kind: str, *,
                      playlist: SharedPlaylist | None = None, bucket: DateBucketItem | None = None, game: Game | None = None):
    if notifications_muted(db, context, recipient) or archived(db, context, recipient):
        return None
    if kind != "reflection" and db.scalar(select(Notification.id).join(
        ExperienceNotice, ExperienceNotice.notification_id == Notification.id,
    ).where(ExperienceNotice.match_id == context.match_id, ExperienceNotice.kind == kind,
            Notification.user_id == recipient, Notification.created_at > utcnow() - timedelta(minutes=30)).limit(1)):
        return None
    title = {"playlist": "A shared playlist has a new track", "bucket": "A date idea was added",
             "reflection": "You both shared interest in meeting again"}[kind]
    link = (f"/music?match={context.match_id}" if kind == "playlist" else f"/date-experiences?match={context.match_id}")
    notification = add_notification(db, Notification(user_id=recipient, type="experience", title=title,
                                                       body="Open AfterClass to see the update.", link=link))
    if notification:
        db.flush()
        db.add(ExperienceNotice(notification_id=notification.id, match_id=context.match_id,
               playlist_id=playlist.id if playlist else None, bucket_id=bucket.id if bucket else None,
               game_seq=game.seq if game else None, kind=kind))
    return notification


def discard_notices(db: Session, scope) -> None:
    ids = select(ExperienceNotice.notification_id).where(scope)
    db.execute(delete(Notification).where(Notification.id.in_(ids)).execution_options(synchronize_session=False))


def allowed_experience_notices(db: Session, user: User, ids: list[int], now) -> set[int]:
    from app.services.features import availability
    if not ids or not chat_enabled(user) or not preferences(user.profile)["experience"]:
        return set()
    matches = eligible_matches(db, user).with_entities(Match.id).filter(~exists().where(
        ConversationSettings.match_id == Match.id, ConversationSettings.user_id == user.id,
        or_(ConversationSettings.muted.is_(True), ConversationSettings.archived.is_(True)),
    ))
    rows = db.scalars(select(ExperienceNotice).where(
        ExperienceNotice.notification_id.in_(ids), ExperienceNotice.match_id.in_(matches),
    )).all()
    playlists = set(db.scalars(select(SharedPlaylist.id).where(
        SharedPlaylist.id.in_([row.playlist_id for row in rows if row.playlist_id]), SharedPlaylist.status != "closed",
        SharedPlaylist.updated_at > deadline(now),
    )))
    buckets = set(db.scalars(select(DateBucketItem.id).where(
        DateBucketItem.id.in_([row.bucket_id for row in rows if row.bucket_id]), DateBucketItem.created_at > deadline(now),
    )))
    revealed = set()
    for game in db.scalars(select(Game).where(
        Game.seq.in_([row.game_seq for row in rows if row.game_seq]), ~game_hidden(user.id),
    )):
        if visible_date_plan(game, now) and plan_state(game) in ("agreed", "completed") and reflection_view(db, game, user.id)["mutual_interest"]:
            revealed.add(game.seq)
    flags = availability(db, user.campus_id)
    return {row.notification_id for row in rows if (
        flags["playlists"] and row.playlist_id in playlists
        or flags["date_bucket_list"] and row.bucket_id in buckets
        or flags["date_reflections"] and row.game_seq in revealed
    )}


async def signal_experiences(users: set[int], *, revoke=False, notices: set[int] | None = None):
    for uid in users:
        await ws_manager.send_to_user(uid, "experience_access_changed" if revoke else "experiences_changed", {})
        if revoke or uid in (notices or ()):
            await ws_manager.send_to_user(uid, "notification", {})


def match_peers(db: Session, user_id: int) -> set[int]:
    from app.services.chat import partner_id

    return {partner_id(row, user_id) for row in db.scalars(select(Match).where(Match.is_active.is_(True),
             or_(Match.user1_id == user_id, Match.user2_id == user_id)))}


def close_match_experiences(db: Session, match_id: int, now) -> None:
    discard_notices(db, ExperienceNotice.match_id == match_id)
    db.execute(update(SharedPlaylist).where(SharedPlaylist.match_id == match_id, SharedPlaylist.status != "closed")
               .values(status="closed", updated_at=now))
    db.execute(delete(DateBucketItem).where(DateBucketItem.match_id == match_id))
    db.execute(update(MusicShare).where(MusicShare.message_id.in_(select(Message.id).where(Message.match_id == match_id)))
               .values(content=None, playlist_id=None, game_seq=None, expires_at=now))


def account_notices(db: Session, uid: int) -> None:
    memberships = select(Match.id).where(or_(Match.user1_id == uid, Match.user2_id == uid))
    discard_notices(db, ExperienceNotice.match_id.in_(memberships))


def cleanup_experiences(db: Session, now) -> dict:
    cutoff = deadline(now)
    playlists = select(SharedPlaylist.id).where(SharedPlaylist.updated_at <= cutoff).limit(200)
    buckets = select(DateBucketItem.id).where(DateBucketItem.created_at <= cutoff).limit(200)
    discard_notices(db, or_(ExperienceNotice.playlist_id.in_(playlists), ExperienceNotice.bucket_id.in_(buckets)))
    list_count = db.execute(delete(SharedPlaylist).where(SharedPlaylist.id.in_(playlists))).rowcount
    bucket_count = db.execute(delete(DateBucketItem).where(DateBucketItem.id.in_(buckets))).rowcount
    reflections = db.execute(delete(DateReflection).where(DateReflection.updated_at <= cutoff)).rowcount
    expired = select(MusicShare.id).where(MusicShare.expires_at <= now, or_(
        MusicShare.content.is_not(None), MusicShare.playlist_id.is_not(None), MusicShare.game_seq.is_not(None),
    )).limit(200)
    shares = db.execute(update(MusicShare).where(MusicShare.id.in_(expired))
                        .values(content=None, playlist_id=None, game_seq=None)).rowcount
    return {"expired_playlists": list_count, "expired_date_ideas": bucket_count, "expired_reflections": reflections,
            "expired_music_shares": shares}


def export_experiences(db: Session, user: User, now) -> dict:
    cutoff = deadline(now)
    lists = db.scalars(select(SharedPlaylist).where(SharedPlaylist.owner_id == user.id,
        SharedPlaylist.updated_at > cutoff).order_by(SharedPlaylist.updated_at.desc()).limit(100))
    tracks = db.execute(select(SharedPlaylist.id, PlaylistTrack).join(
        PlaylistTrack, PlaylistTrack.playlist_id == SharedPlaylist.id,
    ).where(PlaylistTrack.author_id == user.id, SharedPlaylist.updated_at > cutoff)
        .order_by(SharedPlaylist.updated_at.desc(), PlaylistTrack.id).limit(100)).all()
    reactions = db.scalars(select(TrackReaction).join(PlaylistTrack).join(SharedPlaylist).where(
        TrackReaction.user_id == user.id, SharedPlaylist.updated_at > cutoff,
    ).order_by(SharedPlaylist.updated_at.desc(), TrackReaction.track_id).limit(100))
    shared_tracks = db.scalars(select(MusicShare).outerjoin(Message).outerjoin(CampusMessage).where(
        MusicShare.kind == "track", MusicShare.content.is_not(None), MusicShare.expires_at > now,
        or_(and_(Message.sender_id == user.id, Message.withdrawn_at.is_(None)), CampusMessage.sender_id == user.id),
    ).order_by(MusicShare.expires_at.desc(), MusicShare.id).limit(100))
    buckets = db.scalars(select(DateBucketItem).where(
        DateBucketItem.owner_id == user.id, DateBucketItem.created_at > cutoff,
    ).order_by(DateBucketItem.created_at.desc()).limit(100))
    choices = db.scalars(select(DateBucketChoice).join(DateBucketItem).where(
        DateBucketChoice.user_id == user.id, DateBucketItem.created_at > cutoff,
    ).order_by(DateBucketItem.created_at.desc(), DateBucketItem.id).limit(100))
    reflections = db.execute(select(Game.id, DateReflection).join(Game).where(DateReflection.user_id == user.id,
        DateReflection.updated_at > cutoff).order_by(DateReflection.updated_at.desc(), Game.id).limit(100))
    return {
        "playlists": [{"id": row.id, "title": row.title, "description": row.description, "status": row.status} for row in lists],
        "playlist_tracks": [{"playlist_id": pid, **row.content} for pid, row in tracks],
        "track_reactions": [{"track_id": row.track_id, "value": row.value} for row in reactions],
        "shared_tracks": [row.content for row in shared_tracks],
        "date_suggestions": [{"id": row.id, "idea": row.idea, "created_at": aware(row.created_at)} for row in buckets],
        "bucket_choices": [{"id": row.item_id, "interested": row.interested, "saved": row.saved} for row in choices],
        "reflections": [{"plan_id": gid, **{key: getattr(row, key) for key in
                         ("revision", "occurred", "enjoyed", "again", "share_interest", "note", "updated_at")}}
                        for gid, row in reflections],
    }
