from datetime import timedelta
import json
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from pydantic import Field
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.config import settings
from app.core.database import get_db
from app.models import Report, User
from app.models.moments import (
    Moment, MomentAudience, MomentMedia, MomentMute, MomentNotice, MomentOption, MomentPreference, MomentReaction,
    MomentReport, MomentViewerState, MomentVote,
)
from app.schemas import ReportDetails
from app.security.deps import get_current_verified_user
from app.security.rate_limit import check_rate_limit
from app.services.chat import aware, chat_write, send_digest, utcnow
from app.services.media import IMAGE_CONTENT_TYPES, MAX_UPLOAD_BYTES, compact_webp, read_upload
from app.services.moment_content import AudienceDraft, Body, Publication, Reaction, publication_content
from app.services.moment_lifecycle import (
    archive_rows, audience_targets, author_targets, close_moment, conversation_alert_allowed, discard_notices,
    moment_notice, signals,
)
from app.services.moments import (
    ACTIVITIES, CATEGORIES, Peers, account_open, can_participate, candidate_connections, details, feed,
    live, missing, moment_card, options_by_id, read_snapshot, require_view,
)

router = APIRouter(prefix="/moments", tags=["Campus Moments"])
Verified = Annotated[User, Depends(get_current_verified_user)]
Db = Annotated[Session, Depends(get_db)]


class Preferences(Body):
    enabled: bool | None = Field(default=None, strict=True)
    archive: bool | None = Field(default=None, strict=True)
    poll_updates: bool | None = Field(default=None, strict=True)


class State(Body):
    seen: bool | None = Field(default=None, strict=True)
    saved: bool | None = Field(default=None, strict=True)
    hidden: bool | None = Field(default=None, strict=True)


class Vote(Body):
    position: int = Field(strict=True, ge=0, le=3)


class ReactionDraft(Body):
    value: Reaction | None


def preference_output(db: Db, user: User) -> dict:
    row = db.get(MomentPreference, user.id)
    return {
        "enabled": not row or row.enabled, "eligible": account_open(user),
        "available": can_participate(db, user), "archive": bool(row and row.archive),
        "poll_updates": bool(row and row.poll_updates), "categories": CATEGORIES, "activities": ACTIVITIES,
        "text_limit": settings.MOMENT_TEXT_LIMIT, "active_limit": settings.MOMENT_ACTIVE_LIMIT,
        "hours": settings.MOMENT_HOURS, "archive_days": settings.MOMENT_ARCHIVE_DAYS,
    }


def require_participation(db: Db, user: User) -> None:
    if not can_participate(db, user):
        raise HTTPException(403, "Moments needs an active, visible campus profile and Moments enabled.")


def audience_selection(db: Db, user: User, now, payload: AudienceDraft) -> dict[int, tuple[int | None, str | None]]:
    ids = set(payload.recipient_ids)
    if payload.audience != "selected":
        if ids:
            raise HTTPException(422, "Select recipients only for the selected connections audience.")
        return {}
    if not ids or user.id in ids or len(ids) != len(payload.recipient_ids):
        raise HTTPException(422, "Select one or more different eligible connections.")
    peers = Peers(db, user, ids, now)
    chosen = {uid: peers.selected_relation(uid) for uid in ids}
    if any(not (match or connection) for match, connection in chosen.values()):
        raise HTTPException(422, "One or more selected connections are unavailable. Refresh and choose again.")
    return chosen


def put_grants(db: Db, row: Moment, chosen: dict) -> None:
    for uid, (match, campus) in chosen.items():
        db.add(MomentAudience(moment_id=row.id, user_id=uid, match_id=match, campus_request_id=campus))


def own_row(db: Db, moment_id: str, user: User) -> Moment:
    row = db.get(Moment, moment_id) if len(moment_id) == 32 else None
    if not row or row.author_id != user.id or row.campus_id != user.campus_id:
        raise missing()
    return row


@router.get("")
def list_feed(user: Verified, db: Db, view: Literal["recent", "unseen", "saved"] = "recent",
              sort: Literal["recommended", "chronological"] = "recommended",
              category: str | None = Query(None, max_length=24), after: int = Query(0, ge=0, le=1800),
              preview: bool = False):
    read_snapshot(db)
    if category and category not in CATEGORIES:
        raise HTTPException(422, "Choose a Moments category.")
    page = feed(db, user, utcnow(), view, sort, category, after)
    return {"items": page["items"][:3], "next": None} if preview else page


@router.get("/settings")
def get_settings(user: Verified, db: Db):
    read_snapshot(db)
    return preference_output(db, user)


@router.patch("/settings")
async def change_settings(payload: Preferences, user: Verified, db: Db):
    chat_write(db)
    now = utcnow()
    row = db.get(MomentPreference, user.id)
    previous = not row or row.enabled
    access_changed = payload.enabled is not None and payload.enabled != previous
    changed = author_targets(db, user.id, now) if access_changed else {user.id}
    if not row:
        row = MomentPreference(user_id=user.id, enabled=True, archive=False, poll_updates=False)
        db.add(row)
    for key, value in payload.model_dump(exclude_none=True).items():
        setattr(row, key, value)
    if payload.archive is False:
        db.execute(update(Moment).where(
            Moment.author_id == user.id, Moment.status.in_(("active", "expired")), Moment.expires_at <= now,
        ).values(text=""))
    if payload.enabled is False or payload.poll_updates is False:
        scope = MomentNotice.moment_id.in_(select(Moment.id).where(Moment.author_id == user.id))
        discard_notices(db, scope if payload.enabled is False else scope & (MomentNotice.kind == "poll"))
    db.flush()
    if access_changed and row.enabled:
        changed |= author_targets(db, user.id, now)
    response = preference_output(db, user)
    db.commit()
    await signals(changed, revoke=access_changed)
    return response


@router.get("/connections")
def connections(user: Verified, db: Db):
    read_snapshot(db)
    require_participation(db, user)
    return candidate_connections(db, user, utcnow())


@router.get("/mine")
def mine(user: Verified, db: Db, after: int = Query(0, ge=0, le=1800)):
    read_snapshot(db)
    now = utcnow()
    owned = list(db.scalars(select(Moment).where(
        Moment.author_id == user.id, Moment.status == "active", Moment.expires_at > now,
    ).order_by(Moment.created_at.desc()).limit(12)))
    visible = can_participate(db, user)
    ids = [row.id for row in owned] if visible else []
    options = options_by_id(db, ids)
    photos = set(db.scalars(select(MomentMedia.moment_id).where(
        MomentMedia.moment_id.in_(ids), MomentMedia.expires_at > now,
    ))) if ids else set()
    active = [moment_card(row, user, user.id, options=options.get(row.id), photo=row.id in photos) if visible else
              {"id": row.id, "kind": row.kind, "category": row.category, "text": row.text,
               "expires_at": aware(row.expires_at), "audience": row.audience} for row in owned]
    archived = archive_rows(db, user.id, now, after)
    return {"active": active, "archive": archived, "next": after + 30 if len(archived) == 30 and after < 1800 else None}


@router.get("/mutes")
def mutes(user: Verified, db: Db):
    read_snapshot(db)
    ids = set(db.scalars(select(MomentMute.author_id).where(MomentMute.user_id == user.id)
                         .order_by(MomentMute.author_id).limit(100)))
    peers = Peers(db, user, ids, utcnow())
    return [{"id": uid, "name": peers.people[uid].profile.display_name if peers.allows(uid) else "Unavailable author"}
            for uid in sorted(ids)]


@router.delete("/mutes/{uid}", status_code=204)
async def unmute(uid: Annotated[int, Path(gt=0, le=2**63 - 1)], user: Verified, db: Db):
    chat_write(db)
    db.execute(delete(MomentMute).where(MomentMute.user_id == user.id, MomentMute.author_id == uid))
    user_id = user.id
    db.commit()
    await signals({user_id}, revoke=True)


@router.post("/photo", status_code=201)
async def stage_photo(request: Request, user: Verified, db: Db):
    chat_write(db)
    require_participation(db, user)
    check_rate_limit(db, f"moment-upload:{user.id}", settings.MOMENT_UPLOADS_PER_HOUR, 3600)
    raw = await read_upload(request, MAX_UPLOAD_BYTES, content_types=IMAGE_CONTENT_TYPES)
    image = await run_in_threadpool(compact_webp, raw, large_image_error="Choose a smaller Moment photo.")
    chat_write(db)
    require_participation(db, user)
    now = utcnow()
    used = db.scalar(select(func.sum(MomentMedia.byte_count)).where(
        MomentMedia.owner_id == user.id, MomentMedia.expires_at > now,
    )) or 0
    if used + len(image) > settings.MOMENT_PHOTO_QUOTA_BYTES:
        raise HTTPException(413, "Your Moment photo storage is full. Remove a Moment or wait for a photo to expire.")
    row = MomentMedia(id=uuid4().hex, owner_id=user.id, image=image, byte_count=len(image),
                      expires_at=now + timedelta(minutes=15))
    db.add(row)
    photo_id = row.id
    db.commit()
    return {"id": photo_id}


@router.post("", status_code=201)
async def publish(payload: Publication, user: Verified, db: Db):
    chat_write(db)
    now = utcnow()
    require_participation(db, user)
    client_id = str(payload.client_id)
    digest = send_digest(json.dumps(payload.model_dump(mode="json", exclude={"client_id"}), sort_keys=True),
                         "campus-moment", None)
    prior = db.scalar(select(Moment).where(Moment.author_id == user.id, Moment.client_id == client_id))
    if prior:
        if prior.digest != digest:
            raise HTTPException(409, "This publish attempt already has different content.")
        if not live(prior, now):
            raise missing()
        return {"id": prior.id}
    if payload.audience == "campus" and not payload.confirm_broader:
        raise HTTPException(409, "Confirm that eligible campus students can see this Moment.")
    text, options, content = publication_content(payload)
    chosen = audience_selection(db, user, now, payload)
    active = db.scalar(select(func.count()).select_from(Moment).where(
        Moment.author_id == user.id, Moment.status == "active", Moment.expires_at > now,
    ))
    if active >= settings.MOMENT_ACTIVE_LIMIT:
        raise HTTPException(409, "You have reached your active Moment limit.")
    photo = db.get(MomentMedia, payload.photo_id) if payload.photo_id else None
    if payload.photo_id and (not photo or photo.owner_id != user.id or photo.moment_id or aware(photo.expires_at) <= now):
        raise HTTPException(422, "That photo is unavailable. Choose the photo again.")
    check_rate_limit(db, f"moment-publish:{user.id}", settings.MOMENT_PUBLISH_PER_HOUR, 3600, commit=False)
    row = Moment(id=uuid4().hex, author_id=user.id, campus_id=user.campus_id, client_id=client_id, digest=digest,
                 kind=payload.kind, audience=payload.audience, category=payload.category, text=text,
                 content=content, status="active", created_at=now, expires_at=now + timedelta(hours=settings.MOMENT_HOURS))
    db.add(row)
    db.flush()
    if photo:
        photo.moment_id, photo.expires_at = row.id, row.expires_at
    db.add_all(MomentOption(moment_id=row.id, position=position, label=label) for position, label in enumerate(options))
    put_grants(db, row, chosen)
    db.flush()
    targets = audience_targets(db, row, now)
    moment_id = row.id
    db.commit()
    await signals(targets)
    return {"id": moment_id}


@router.get("/{moment_id}")
def get_moment(moment_id: str, user: Verified, db: Db):
    read_snapshot(db)
    now = utcnow()
    row, peers, grant = require_view(db, moment_id, user, now)
    return details(db, row, user, peers, grant, now)


@router.put("/{moment_id}/audience", status_code=204)
async def change_audience(moment_id: str, payload: AudienceDraft, user: Verified, db: Db):
    chat_write(db)
    row = own_row(db, moment_id, user)
    now = utcnow()
    if not live(row, now):
        raise missing()
    previous = {r.user_id: (r.match_id, r.campus_request_id) for r in db.scalars(
        select(MomentAudience).where(MomentAudience.moment_id == row.id))}
    chosen = audience_selection(db, user, now, payload)
    if payload.audience == row.audience and chosen == previous:
        return
    if payload.audience == "selected":
        expands = (not set(chosen.items()) <= set(previous.items()) if row.audience == "selected"
                   else any(connection for _, connection in chosen.values()))
    else:
        expands = row.audience == "selected" or row.audience == "matches" and payload.audience == "campus"
    if expands and not payload.confirm_broader:
        raise HTTPException(409, "Confirm before sharing with a wider audience.")
    if expands:
        require_participation(db, user)
    targets = audience_targets(db, row, now)
    row.audience = payload.audience
    db.execute(delete(MomentAudience).where(MomentAudience.moment_id == row.id))
    put_grants(db, row, chosen)
    discard_notices(db, MomentNotice.moment_id == row.id)
    db.flush()
    targets |= audience_targets(db, row, now)
    db.commit()
    await signals(targets, revoke=True)


@router.delete("/{moment_id}", status_code=204)
async def remove_moment(moment_id: str, user: Verified, db: Db):
    chat_write(db)
    row = own_row(db, moment_id, user)
    now = utcnow()
    if row.status in ("deleted", "restricted"):
        return
    targets = audience_targets(db, row, now) if live(row, now) else {user.id}
    close_moment(db, row, now, "deleted")
    db.commit()
    await signals(targets, revoke=True)


@router.put("/{moment_id}/vote")
async def vote(moment_id: str, payload: Vote, user: Verified, db: Db):
    chat_write(db)
    now = utcnow()
    row, peers, grant = require_view(db, moment_id, user, now)
    if user.id == row.author_id or row.kind != "poll" or not db.get(MomentOption, (row.id, payload.position)):
        raise HTTPException(422, "Choose an available option in another student's poll.")
    prior = db.get(MomentVote, (row.id, user.id))
    changed = not prior or prior.position != payload.position
    if changed:
        check_rate_limit(db, f"moment-vote:{user.id}", 60, 60, commit=False)
        if prior:
            prior.position = payload.position
        else:
            db.add(MomentVote(moment_id=row.id, user_id=user.id, position=payload.position))
        db.flush()
    card = details(db, row, user, peers, grant, now)
    targets = {user.id}
    notice = None
    if changed and card["results"]:
        author = peers.people[row.author_id]
        preference = db.get(MomentPreference, author.id)
        if preference and preference.poll_updates and not row.poll_notified:
            notice = moment_notice(db, row, author, None, "poll", "Your Moment poll has results")
            row.poll_notified = notice is not None
        targets |= audience_targets(db, row, now, voters_only=True)
    db.commit()
    if changed:
        await signals(targets, notice=bool(notice))
    return card


@router.put("/{moment_id}/reaction")
async def react(moment_id: str, payload: ReactionDraft, user: Verified, db: Db):
    chat_write(db)
    now = utcnow()
    row, peers, grant = require_view(db, moment_id, user, now)
    relation = peers.relation(row, row.author_id, grant)
    if not relation:
        raise missing()
    existing = db.get(MomentReaction, (row.id, user.id))
    if payload.value == (existing.value if existing else None):
        return {"value": payload.value}
    check_rate_limit(db, f"moment-reaction:{user.id}", 30, 60, commit=False)
    if not existing:
        existing = MomentReaction(moment_id=row.id, user_id=user.id, notified=False)
        db.add(existing)
    existing.value = payload.value
    author = peers.people[row.author_id]
    notice = None
    if payload.value and not existing.notified:
        existing.notified = True
        if conversation_alert_allowed(db, author, user.id, relation["id"] if relation["kind"] == "match" else None):
            notice = moment_notice(db, row, author, user.id, "reaction", "A connection reacted to your Moment")
    targets = {user.id, row.author_id}
    db.commit()
    await signals(targets, revoke=payload.value is None, notice=bool(notice))
    return {"value": payload.value}


@router.patch("/{moment_id}/state", status_code=204)
async def change_state(moment_id: str, payload: State, user: Verified, db: Db):
    chat_write(db)
    row, _, _ = require_view(db, moment_id, user, utcnow())
    if row.author_id == user.id:
        raise missing()
    check_rate_limit(db, f"moment-state:{user.id}", 120, 60, commit=False)
    state = db.get(MomentViewerState, (user.id, row.id))
    if not state:
        state = MomentViewerState(user_id=user.id, moment_id=row.id)
        db.add(state)
    for key, value in payload.model_dump(exclude_none=True).items():
        setattr(state, key, value)
    if payload.hidden:
        state.saved = False
    uid = user.id
    db.commit()
    # Private seen and bookmark changes never invalidate the author's view.
    await signals({uid}, revoke=bool(payload.hidden))


@router.post("/{moment_id}/mute", status_code=204)
async def mute_author(moment_id: str, user: Verified, db: Db):
    chat_write(db)
    row, _, _ = require_view(db, moment_id, user, utcnow())
    if row.author_id == user.id:
        raise missing()
    count = db.scalar(select(func.count()).select_from(MomentMute).where(MomentMute.user_id == user.id))
    if count >= 100:
        raise HTTPException(409, "Unmute an author before muting another.")
    uid = user.id
    db.add(MomentMute(user_id=uid, author_id=row.author_id))
    db.commit()
    await signals({uid}, revoke=True)


@router.post("/{moment_id}/report", status_code=201)
async def report_moment(moment_id: str, payload: ReportDetails, user: Verified, db: Db):
    chat_write(db)
    now = utcnow()
    row, _, _ = require_view(db, moment_id, user, now)
    if row.author_id == user.id:
        raise missing()
    if len(payload.details.strip()) < 5:
        raise HTTPException(422, "Describe why you’re reporting this Moment.")
    check_rate_limit(db, f"moment-report:{user.id}", 10, 3600, commit=False)
    report = Report(reporter_id=user.id, reported_user_id=row.author_id, category=payload.category,
                    details=payload.details.strip(), status="pending")
    db.add(report)
    db.flush()
    snapshot = {"kind": row.kind, "text": row.text, "content": row.content,
                "options": list(db.scalars(select(MomentOption.label).where(MomentOption.moment_id == row.id)
                                           .order_by(MomentOption.position)))}
    media = db.scalar(select(MomentMedia).where(MomentMedia.moment_id == row.id, MomentMedia.expires_at > now))
    used = db.scalar(select(func.sum(MomentReport.byte_count)).join(Report, Report.id == MomentReport.report_id)
                     .where(Report.reported_user_id == row.author_id, MomentReport.expires_at > now)) or 0
    image = media.image if media and used + media.byte_count <= settings.MOMENT_PHOTO_QUOTA_BYTES else None
    db.add(MomentReport(report_id=report.id, moment_id=row.id, snapshot=snapshot, image=image,
                        byte_count=len(image) if image else 0,
                        expires_at=now + timedelta(days=settings.CHAT_REPORT_RETENTION_DAYS)))
    result = {"ok": True, "report_id": report.id, "message": "Report submitted to campus moderation."}
    targets = {user.id, row.author_id}
    db.commit()
    await signals(targets, revoke=True)
    return result
