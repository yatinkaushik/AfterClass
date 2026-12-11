"""Conversation-scoped playlists, date suggestions and optional private reflections."""
from datetime import timedelta
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, UUID4
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v1.games import game_read
from app.core.config import settings
from app.core.database import get_db
from app.matching.engine import shared_music_taste
from app.models import Report, User
from app.models.chat import ChatReportEvidence
from app.models.experiences import DateBucketChoice, DateBucketItem, DateReflection, ExperienceNotice, PlaylistTrack, SharedPlaylist, TrackReaction
from app.models.games import Game
from app.schemas import ReportDetails
from app.schemas.music import MUSIC_PROMPTS, TrackDraft, music_key
from app.security.deps import get_current_verified_user
from app.security.rate_limit import check_rate_limit
from app.services.chat import aware, chat_profile_visible, chat_write, utcnow
from app.services.date_ideas import IDEAS, LIBRARY_VERSION
from app.services.double_dates import clean_text
from app.services.experiences import (
    IDENTIFIER, bucket_items, bucket_row, date_plan, deadline, discard_notices, experience_scope,
    notify_experience, playlist_card, playlist_output, playlist_row, reflection_view, signal_experiences,
    signature, unavailable, visible_date_plan,
)
from app.services.game_play import game_status, plan_state, summary
from app.services.games import game_hidden, game_notice, new_game
from app.services.music_content import track_content, track_key
from app.services.music_shares import aux_track, chat_track

from app.services.features import availability, feature_gate, require

router = APIRouter(prefix="/experiences", tags=["music and date experiences"])
Verified = Annotated[User, Depends(get_current_verified_user)]
Db = Annotated[Session, Depends(get_db)]
Id = Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
VersionNumber = Annotated[int, Field(strict=True, gt=0, le=2**31 - 1)]


class Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Version(Body):
    version: VersionNumber


class PlaylistText(Body):
    title: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=280)


class PlaylistCreate(PlaylistText):
    client_id: UUID4


class PlaylistEdit(PlaylistText, Version):
    pass


class PlaylistState(Version):
    action: Literal["archive", "restore", "leave", "delete"]


class AuxPick(Body):
    game_id: Id
    round: int = Field(strict=True, ge=1, le=5)
    side: Literal["you", "partner"]


class TrackCreate(Body):
    client_id: UUID4
    track: TrackDraft | None = None
    aux: AuxPick | None = None
    message_id: int | None = Field(default=None, strict=True, gt=0, le=2**63 - 1)


class TrackOrder(Version):
    ids: list[Id] = Field(max_length=100)


class React(Body):
    value: Literal["heart", "repeat", "surprise"] | None


class BucketCreate(Body):
    client_id: UUID4
    idea_id: str | None = Field(default=None, max_length=80)
    title: str | None = Field(default=None, max_length=80)
    description: str = Field(default="", max_length=280)


class BucketChoice(Body):
    interested: bool | None = Field(default=None, strict=True)
    saved: bool | None = Field(default=None, strict=True)


class Proposal(Body):
    client_id: UUID4
    window: Literal["After class", "Evening", "Weekend"] | None = None


class Reflection(Body):
    revision: VersionNumber
    occurred: bool | None = Field(default=None, strict=True)
    enjoyed: bool | None = Field(default=None, strict=True)
    again: bool | None = Field(default=None, strict=True)
    share_interest: bool = Field(default=False, strict=True)
    note: str = Field(default="", max_length=600)


def required(value: str) -> str:
    clean = clean_text(value, public_plan=True)
    if not clean:
        raise HTTPException(422, "Enter a title.")
    return clean


def version(row, expected: int):
    if row.version != expected:
        raise HTTPException(409, "This playlist changed. Review the latest version and try again.")


def scope_write(db, match_id, user):
    chat_write(db)
    return experience_scope(db, match_id, user, write=True)


def limit(db, user, category, count=40):
    check_rate_limit(db, f"experience:{category}:{user.id}", count, 3600, commit=False)


async def finish(db, user, context, *, notice=None, revoke=False):
    participants = {user.id, context.peer_id}
    recipient = {notice.user_id} if notice else set()
    db.commit()
    await signal_experiences(participants, notices=recipient, revoke=revoke)


def playlist_query(db, match_id, now):
    return db.query(SharedPlaylist).filter(SharedPlaylist.match_id == match_id,
        SharedPlaylist.status != "closed", SharedPlaylist.updated_at > deadline(now))


def track_row(db, playlist, track_id):
    row = db.get(PlaylistTrack, track_id) if IDENTIFIER.fullmatch(track_id) else None
    if not row or row.playlist_id != playlist.id:
        raise unavailable()
    return row


@router.get("/library", dependencies=[feature_gate("music_chemistry", "date_planning", "campus_date_ideas", any_of=True)])
def library(user: Verified, db: Db):
    flags = availability(db, user.campus_id)
    saved = (user.profile.personality_json or {}).get("_saved_date_ideas", []) if user.profile else []
    return {"version": LIBRARY_VERSION,
            "ideas": [{**idea, "saved": key in saved} for key, idea in IDEAS.items()]
            if flags["date_planning"] or flags["campus_date_ideas"] else [],
            "music_prompts": MUSIC_PROMPTS if flags["music_chemistry"] else []}


@router.get("/{match_id}/music", dependencies=[feature_gate("music_chemistry")])
def music(match_id: int, user: Verified, db: Db):
    game_read(db)
    context = experience_scope(db, match_id, user)
    peer = db.get(User, context.peer_id)
    overlap = shared_music_taste(user.profile, peer.profile) if chat_profile_visible(db, user, peer.profile) else []
    shared = [{"kind": kind, "label": label} for kind, label in overlap]
    starter = ("What would you recommend from " + shared[0]["label"] + "?" if shared and shared[0]["kind"] == "artists"
               else "What song would you put on a playlist for the walk home?")
    now = utcnow()
    rows = playlist_query(db, match_id, now).order_by(SharedPlaylist.updated_at.desc(), SharedPlaylist.id).limit(48)
    return {"playlists": [playlist_card(row, user.id) for row in rows] if availability(db, user.campus_id)["playlists"] else [],
            "shared": shared, "starter": starter,
            "playlist_limit": settings.PLAYLIST_ACTIVE_LIMIT, "track_limit": settings.PLAYLIST_TRACK_LIMIT}


@router.post("/{match_id}/playlists", status_code=201, dependencies=[feature_gate("playlists")])
async def create_playlist(match_id: int, payload: PlaylistCreate, user: Verified, db: Db):
    context = scope_write(db, match_id, user)
    title, description = required(payload.title), clean_text(payload.description, public_plan=True)
    now = utcnow()
    digest = signature([title, description])
    prior = db.scalar(select(SharedPlaylist).where(SharedPlaylist.owner_id == user.id, SharedPlaylist.client_id == payload.client_id.hex))
    if prior:
        if prior.match_id != match_id or prior.digest != digest:
            raise HTTPException(409, "This playlist request was already used.")
        return playlist_card(playlist_row(db, context, prior.id, now), user.id)
    lists = playlist_query(db, match_id, now)
    if (lists.filter(SharedPlaylist.status == "active").count() >= settings.PLAYLIST_ACTIVE_LIMIT
            or lists.count() >= 4 * settings.PLAYLIST_ACTIVE_LIMIT):
        raise HTTPException(409, "This conversation has reached its playlist limit.")
    limit(db, user, "playlist-create", 12)
    row = SharedPlaylist(id=uuid4().hex, match_id=match_id, owner_id=user.id, client_id=payload.client_id.hex,
                         digest=digest, title=title, description=description, updated_at=now)
    db.add(row)
    db.flush()
    result = playlist_card(row, user.id)
    await finish(db, user, context)
    return result


@router.get("/{match_id}/playlists/{pid}", dependencies=[feature_gate("playlists")])
def playlist(match_id: int, pid: str, user: Verified, db: Db):
    game_read(db)
    context = experience_scope(db, match_id, user)
    return playlist_output(db, playlist_row(db, context, pid, utcnow()), user, context)


@router.patch("/{match_id}/playlists/{pid}", dependencies=[feature_gate("playlists")])
async def edit_playlist(match_id: int, pid: str, payload: PlaylistEdit, user: Verified, db: Db):
    context = scope_write(db, match_id, user)
    row = playlist_row(db, context, pid, utcnow(), editable=True)
    version(row, payload.version)
    limit(db, user, "playlist-edit", 60)
    row.title, row.description = required(payload.title), clean_text(payload.description, public_plan=True)
    row.version += 1
    row.updated_at = utcnow()
    result = playlist_card(row, user.id)
    await finish(db, user, context)
    return result


@router.post("/{match_id}/playlists/{pid}/state", status_code=204, dependencies=[feature_gate("playlists")])
async def playlist_state(match_id: int, pid: str, payload: PlaylistState, user: Verified, db: Db):
    context = scope_write(db, match_id, user)
    now = utcnow()
    row = playlist_row(db, context, pid, now)
    version(row, payload.version)
    limit(db, user, "playlist-edit", 60)
    closed = payload.action in ("leave", "delete")
    if payload.action == "delete":
        if row.owner_id != user.id or db.scalar(select(PlaylistTrack.id).where(
            PlaylistTrack.playlist_id == pid, PlaylistTrack.author_id != user.id,
        ).limit(1)):
            raise HTTPException(409, "A playlist with another member’s contributions can be archived or left.")
        db.delete(row)
    elif payload.action == "restore":
        if row.status == "archived" and playlist_query(db, match_id, now).filter(
            SharedPlaylist.status == "active",
        ).count() >= settings.PLAYLIST_ACTIVE_LIMIT:
            raise HTTPException(409, "Archive an active playlist before restoring this one.")
        row.status = "active"
    else:
        row.status = "closed" if closed else "archived"
    if payload.action != "delete":
        row.version += 1
        row.updated_at = now
    if closed:
        discard_notices(db, ExperienceNotice.playlist_id == pid)
    await finish(db, user, context, revoke=closed)


@router.post("/{match_id}/playlists/{pid}/tracks", status_code=201, dependencies=[feature_gate("playlists")])
async def add_track(match_id: int, pid: str, payload: TrackCreate, user: Verified, db: Db):
    context = scope_write(db, match_id, user)
    now = utcnow()
    row = playlist_row(db, context, pid, now, editable=True)
    if sum(value is not None for value in (payload.track, payload.aux, payload.message_id)) != 1:
        raise HTTPException(422, "Choose exactly one source for the track.")
    if payload.track:
        content = track_content(payload.track)
    elif payload.aux:
        content = aux_track(db, context, user.id, payload.aux.game_id, payload.aux.round, payload.aux.side, now)
    else:
        content = chat_track(db, context, user.id, payload.message_id, now)
    key = track_key(content)
    request = db.scalar(select(PlaylistTrack).where(PlaylistTrack.playlist_id == pid, PlaylistTrack.client_id == payload.client_id.hex,
                                                    PlaylistTrack.author_id == user.id))
    if request:
        if request.content != content:
            raise HTTPException(409, "This track request was already used.")
        return {"id": request.id}
    tracks = db.query(PlaylistTrack).filter(PlaylistTrack.playlist_id == pid)
    if tracks.filter(PlaylistTrack.track_key == key).first():
        raise HTTPException(409, "This version of the track is already on the playlist.")
    if tracks.count() >= settings.PLAYLIST_TRACK_LIMIT:
        raise HTTPException(409, "This playlist has reached its track limit.")
    limit(db, user, "playlist-tracks", 80)
    last = tracks.with_entities(func.max(PlaylistTrack.position)).scalar()
    item = PlaylistTrack(id=uuid4().hex, playlist_id=pid, author_id=user.id, client_id=payload.client_id.hex,
                         track_key=key, content=content, position=1 if last is None else last + 1)
    db.add(item)
    row.version += 1
    row.updated_at = now
    result = {"id": item.id}
    notice = notify_experience(db, context, context.peer_id, "playlist", playlist=row)
    await finish(db, user, context, notice=notice)
    return result


@router.put("/{match_id}/playlists/{pid}/order", status_code=204, dependencies=[feature_gate("playlists")])
async def order_tracks(match_id: int, pid: str, payload: TrackOrder, user: Verified, db: Db):
    context = scope_write(db, match_id, user)
    row = playlist_row(db, context, pid, utcnow(), editable=True)
    version(row, payload.version)
    tracks = {item.id: item for item in db.scalars(select(PlaylistTrack).where(PlaylistTrack.playlist_id == pid))}
    if set(payload.ids) != set(tracks) or len(payload.ids) != len(tracks):
        raise HTTPException(409, "Review the complete current track list before reordering.")
    limit(db, user, "playlist-edit", 60)
    for index, key in enumerate(payload.ids):
        tracks[key].position = index
    row.version += 1
    row.updated_at = utcnow()
    await finish(db, user, context)


@router.delete("/{match_id}/playlists/{pid}/tracks/{tid}", status_code=204, dependencies=[feature_gate("playlists")])
async def remove_track(match_id: int, pid: str, tid: str, user: Verified, db: Db):
    context = scope_write(db, match_id, user)
    row = playlist_row(db, context, pid, utcnow(), editable=True)
    item = track_row(db, row, tid)
    if item.author_id != user.id:
        raise unavailable()
    limit(db, user, "playlist-tracks", 80)
    db.delete(item)
    row.version += 1
    row.updated_at = utcnow()
    await finish(db, user, context)


@router.put("/{match_id}/playlists/{pid}/tracks/{tid}/reaction", status_code=204, dependencies=[feature_gate("playlists")])
async def react(match_id: int, pid: str, tid: str, payload: React, user: Verified, db: Db):
    context = scope_write(db, match_id, user)
    row = playlist_row(db, context, pid, utcnow(), editable=True)
    item = track_row(db, row, tid)
    reaction = db.get(TrackReaction, (item.id, user.id))
    if (reaction.value if reaction else None) == payload.value:
        return
    limit(db, user, "playlist-reaction", 100)
    if payload.value:
        if reaction:
            reaction.value = payload.value
        else:
            db.add(TrackReaction(track_id=item.id, user_id=user.id, value=payload.value))
    else:
        db.delete(reaction)
    await finish(db, user, context)


@router.get("/{match_id}/dates", dependencies=[feature_gate("date_planning")])
def dates(match_id: int, user: Verified, db: Db, after: int = Query(0, ge=0, le=1200),
          before_plan: int | None = Query(None, gt=0, le=2**63 - 1)):
    game_read(db)
    context = experience_scope(db, match_id, user)
    now = utcnow()
    flags = availability(db, user.campus_id)
    items, next_after = bucket_items(db, context, user.id, now, after) if flags["date_bucket_list"] else ([], None)
    kinds = ("date", "roulette") if flags["date_roulette"] else ("date",)
    query = context.query(db).filter(Game.kind.in_(kinds), Game.plan.is_not(None), ~game_hidden(user.id))
    if before_plan:
        query = query.filter(Game.seq < before_plan)
    games = query.order_by(Game.seq.desc()).limit(21).all()
    plans = [{**summary(game, user.id, now), "state": plan_state(game), "saved": game.plan["saved"],
              "title": (game.plan.get("idea") or {}).get("title") or next(
                  (item["suggested"] for item in game.plan["categories"] if item["id"] == "activity" and item["suggested"]),
                  "Date suggestion",
              ),
              "revision": game.plan["revision"]} for game in games[:20] if visible_date_plan(game, now)]
    return {"bucket": items, "next_after": next_after, "plans": plans,
            "next_plan": games[19].seq if len(games) == 21 else None}


@router.post("/{match_id}/bucket", status_code=201, dependencies=[feature_gate("date_bucket_list")])
async def add_bucket(match_id: int, payload: BucketCreate, user: Verified, db: Db):
    context = scope_write(db, match_id, user)
    now = utcnow()
    if payload.idea_id:
        idea = IDEAS.get(payload.idea_id)
        if not idea or payload.title is not None or payload.description:
            raise HTTPException(422, "Pick a library idea or write a custom activity.")
    elif payload.title is not None:
        idea = {"title": required(payload.title), "description": clean_text(payload.description, public_plan=True)}
    else:
        raise HTTPException(422, "Choose an activity.")
    digest = signature(idea)
    key = signature(music_key(idea["title"]))
    prior = db.scalar(select(DateBucketItem).where(DateBucketItem.owner_id == user.id,
                                                  DateBucketItem.client_id == payload.client_id.hex))
    if prior:
        if prior.match_id != match_id or prior.digest != digest:
            raise HTTPException(409, "This date idea request was already used.")
        return {"id": bucket_row(db, context, prior.id, now).id}
    query = db.query(DateBucketItem).filter(DateBucketItem.match_id == match_id)
    duplicate = query.filter(DateBucketItem.idea_key == key).first()
    if duplicate:
        if aware(duplicate.created_at) > deadline(now):
            raise HTTPException(409, "This idea is already on the bucket list.")
        discard_notices(db, ExperienceNotice.bucket_id == duplicate.id)
        db.delete(duplicate)
        db.flush()
    if query.filter(DateBucketItem.created_at > deadline(now)).count() >= settings.DATE_BUCKET_LIMIT:
        raise HTTPException(409, "This bucket list has reached its limit.")
    limit(db, user, "bucket-add", 20)
    row = DateBucketItem(id=uuid4().hex, match_id=match_id, owner_id=user.id, client_id=payload.client_id.hex,
                         idea_key=key, digest=digest, idea=idea, created_at=now)
    db.add(row)
    db.flush()
    notice = notify_experience(db, context, context.peer_id, "bucket", bucket=row)
    result = {"id": row.id}
    await finish(db, user, context, notice=notice)
    return result


@router.put("/{match_id}/bucket/{bid}/choice", status_code=204, dependencies=[feature_gate("date_bucket_list")])
async def bucket_choice(match_id: int, bid: str, payload: BucketChoice, user: Verified, db: Db):
    context = scope_write(db, match_id, user)
    row = bucket_row(db, context, bid, utcnow())
    choice = db.get(DateBucketChoice, (row.id, user.id))
    limit(db, user, "bucket-choice", 100)
    if not choice:
        choice = DateBucketChoice(item_id=row.id, user_id=user.id)
        db.add(choice)
    changed_interest = payload.interested is not None and payload.interested != choice.interested
    for key, value in payload.model_dump(exclude_none=True).items():
        setattr(choice, key, value)
    if changed_interest:
        peer = db.get(DateBucketChoice, (row.id, context.peer_id))
        if peer and peer.interested:
            await finish(db, user, context)
            return
    uid = user.id
    db.commit()
    await signal_experiences({uid})


@router.delete("/{match_id}/bucket/{bid}", status_code=204, dependencies=[feature_gate("date_bucket_list")])
async def remove_bucket(match_id: int, bid: str, user: Verified, db: Db):
    context = scope_write(db, match_id, user)
    row = bucket_row(db, context, bid, utcnow())
    if row.owner_id != user.id:
        raise unavailable()
    discard_notices(db, ExperienceNotice.bucket_id == bid)
    db.delete(row)
    await finish(db, user, context, revoke=True)


@router.post("/{match_id}/bucket/{bid}/plan", status_code=201, dependencies=[feature_gate("date_bucket_list")])
async def propose_bucket(match_id: int, bid: str, payload: Proposal, user: Verified, db: Db):
    context = scope_write(db, match_id, user)
    now = utcnow()
    row = bucket_row(db, context, bid, now)
    existing = db.get(Game, row.game_seq) if row.game_seq else None
    if existing and not db.scalar(select(Game.seq).where(Game.seq == existing.seq, game_hidden(user.id))):
        if game_status(existing, now) in ("active", "completed") and plan_state(existing) not in ("cancelled", "finished"):
            return {"game_id": existing.id}
    game, created = new_game(db, context, user.id, "roulette", 1, payload.client_id.hex, now)
    if not created:
        if game.plan and game.plan.get("bucket_id") == row.id and game.plan.get("window") == payload.window:
            return {"game_id": game.id}
        raise HTTPException(409, "Finish your open Date Roulette before making this proposal.")
    game.status = "active"
    game.phase = "plan"
    game.expires_at = now + timedelta(days=settings.GAME_ACTIVE_DAYS)
    game.plan = {"idea": row.idea, "window": payload.window, "bucket_id": row.id, "categories": [], "revision": 1,
                 "proposed": True, "confirmations": [], "saved": False}
    row.game_seq = game.seq
    notice = game_notice(db, context, game, context.peer_id, "Review a date proposal")
    result = {"game_id": game.id}
    await finish(db, user, context, notice=notice)
    return result


@router.get("/{match_id}/plans/{gid}/reflection", dependencies=[feature_gate("date_reflections")])
def get_reflection(match_id: int, gid: str, user: Verified, db: Db):
    game_read(db)
    context = experience_scope(db, match_id, user)
    return reflection_view(db, date_plan(db, context, gid, user.id), user.id)


@router.put("/{match_id}/plans/{gid}/reflection", dependencies=[feature_gate("date_reflections")])
async def save_reflection(match_id: int, gid: str, payload: Reflection, user: Verified, db: Db):
    context = scope_write(db, match_id, user)
    game = date_plan(db, context, gid, user.id)
    before = reflection_view(db, game, user.id)
    if payload.revision != before["revision"]:
        raise HTTPException(409, "Review the current plan first.")
    if payload.share_interest and (payload.again is not True or payload.occurred is not True):
        raise HTTPException(422, "Confirm that the date happened and that you want to meet again.")
    limit(db, user, "reflection", 40)
    note = clean_text(payload.note)
    row = db.get(DateReflection, (game.seq, user.id))
    if not row:
        row = DateReflection(game_seq=game.seq, user_id=user.id)
        db.add(row)
    for key, value in {**payload.model_dump(), "note": note, "updated_at": utcnow()}.items():
        setattr(row, key, value)
    db.flush()
    response = reflection_view(db, game, user.id)
    changed = before["mutual_interest"] != response["mutual_interest"]
    notified = set()
    if changed and response["mutual_interest"] and not game.plan.get("reflection_notice"):
        game.plan = {**game.plan, "reflection_notice": True}
        for uid in (user.id, context.peer_id):
            if notify_experience(db, context, uid, "reflection", game=game):
                notified.add(uid)
    if changed and not response["mutual_interest"]:
        discard_notices(db, ExperienceNotice.game_seq == game.seq)
    participants = {user.id, context.peer_id} if changed else {user.id}
    db.commit()
    await signal_experiences(participants, revoke=changed and not response["mutual_interest"], notices=notified)
    return response


@router.delete("/{match_id}/plans/{gid}/reflection", status_code=204, dependencies=[feature_gate("date_reflections")])
async def remove_reflection(match_id: int, gid: str, user: Verified, db: Db):
    context = scope_write(db, match_id, user)
    game = date_plan(db, context, gid, user.id)
    before = reflection_view(db, game, user.id)
    row = db.get(DateReflection, (game.seq, user.id))
    if not row:
        return
    db.delete(row)
    visible = before["mutual_interest"]
    if visible:
        discard_notices(db, ExperienceNotice.game_seq == game.seq)
    participants = {user.id, context.peer_id} if visible else {user.id}
    db.commit()
    await signal_experiences(participants, revoke=visible)


def report_content(db, user, subject, draft, content):
    import json

    if subject == user.id:
        raise unavailable()
    limit(db, user, "report", 10)
    details = draft.details.strip()
    if len(details) < 5:
        raise HTTPException(422, "Describe what happened.")
    report = Report(reporter_id=user.id, reported_user_id=subject, category=draft.category, details=details)
    db.add(report)
    db.flush()
    db.add(ChatReportEvidence(report_id=report.id, reporter_id=user.id, text=json.dumps(content, ensure_ascii=False)[:4000],
                              expires_at=utcnow() + timedelta(days=settings.CHAT_REPORT_RETENTION_DAYS)))
    db.commit()


@router.post("/{match_id}/playlists/{pid}/tracks/{tid}/report", status_code=204)
def report_track(match_id: int, pid: str, tid: str, payload: ReportDetails, user: Verified, db: Db):
    context = scope_write(db, match_id, user)
    item = track_row(db, playlist_row(db, context, pid, utcnow()), tid)
    report_content(db, user, item.author_id, payload, item.content)


@router.post("/{match_id}/bucket/{bid}/report", status_code=204)
def report_bucket(match_id: int, bid: str, payload: ReportDetails, user: Verified, db: Db):
    context = scope_write(db, match_id, user)
    item = bucket_row(db, context, bid, utcnow())
    report_content(db, user, item.owner_id, payload, item.idea)
