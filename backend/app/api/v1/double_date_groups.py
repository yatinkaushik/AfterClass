from datetime import timedelta
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import AliasChoices, Field
from sqlalchemy import delete, func, select

from app.api.v1.double_dates import Db, RequestBody, Verified, read_scope
from app.core.config import settings
from app.models import Report
from app.models.chat import ChatReportEvidence
from app.models.double_dates import DoubleDateMediaReport, DoubleDateNotice, GroupHide, GroupMessage, GroupReaction, GroupVoice
from app.schemas import ReportDetails
from app.schemas.chat import MessageEdit, ReactionUpdate
from app.security.rate_limit import check_rate_limit
from app.services.chat import aware, chat_write, send_digest, stored_voice_bytes, utcnow
from app.services.double_date_chat import hidden, message, message_outputs
from app.services.double_dates import (
    clean_text, conflict, delete_notices, group_view, notice, signals, unavailable,
)
from app.services.profile_voice import voice_duration_ms

router = APIRouter(prefix="/double-dates/groups/{gid}", tags=["Double Date conversations"])


class Send(RequestBody):
    content: str = Field(min_length=1, max_length=2000)
    client_id: UUID
    reply_to_id: int | None = Field(default=None, gt=0, le=2**63 - 1, strict=True)


class Read(RequestBody):
    id: int = Field(gt=0, le=2**63 - 1, strict=True)


class Preferences(RequestBody):
    muted: bool | None = Field(default=None, strict=True)
    archived: bool | None = Field(default=None, strict=True)


class GroupReport(ReportDetails):
    user_id: int = Field(gt=0, le=2**63 - 1, strict=True, validation_alias=AliasChoices("user_id", "reported_user_id"))
    message_id: int | None = Field(default=None, gt=0, le=2**63 - 1, strict=True)


async def read_upload(request: Request, maximum: int, *, content_types: set[str]) -> bytes:
    content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if content_type not in content_types:
        raise HTTPException(415, "Choose a supported media format.")
    length = request.headers.get("content-length", "")
    if length.isdecimal() and int(length) > maximum:
        raise HTTPException(413, "This upload is too large.")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > maximum:
            raise HTTPException(413, "This upload is too large.")
        data.extend(chunk)
    return bytes(data)


@router.get("/messages")
def history(gid: str, user: Verified, db: Db, before: int | None = Query(None, gt=0, le=2**63 - 1),
            q: str = Query("", max_length=80)):
    read_scope(db)
    now = utcnow()
    room = group_view(db, gid, user, now)
    query = select(GroupMessage).where(GroupMessage.group_id == gid, ~hidden(user.id))
    if before:
        query = query.where(GroupMessage.id < before)
    if q.strip():
        query = query.where(GroupMessage.kind == "text", GroupMessage.withdrawn_at.is_(None),
                            GroupMessage.content.icontains(q.strip(), autoescape=True))
    rows = db.scalars(query.order_by(GroupMessage.id.desc()).limit(41)).all()
    return {"messages": message_outputs(db, room, list(reversed(rows[:40])), user.id, now),
            "next": rows[39].id if len(rows) > 40 else None}


@router.get("/messages/{mid}")
def get_message(gid: str, mid: int, user: Verified, db: Db):
    read_scope(db)
    now = utcnow()
    room = group_view(db, gid, user, now)
    return message_outputs(db, room, [message(db, gid, mid, user.id)], user.id, now)[0]


async def record_message(db: Db, user: Verified, gid: str, key: UUID, content: str, reply: int | None,
                         *, audio: bytes | None = None, duration: int | None = None):
    now = utcnow()
    room = group_view(db, gid, user, now)
    kind = "voice" if audio is not None else "text"
    digest = send_digest(audio if audio is not None else content, kind, reply)
    row = db.scalar(select(GroupMessage).where(
        GroupMessage.group_id == gid, GroupMessage.sender_id == user.id, GroupMessage.client_id == str(key),
    ))
    if row:
        if row.digest != digest:
            raise conflict("That send has already been used.")
        return message_outputs(db, room, [message(db, gid, row.id, user.id)], user.id, now)[0]
    if reply and message(db, gid, reply, user.id).withdrawn_at:
        raise unavailable()
    if audio is not None:
        total = stored_voice_bytes(db, user.id, now)
        if total + len(audio) > settings.CHAT_VOICE_TOTAL_BYTES:
            raise HTTPException(413, "Your stored voice messages have reached their limit.")
        check_rate_limit(db, f"chat-voice:{user.id}", settings.CHAT_VOICE_UPLOADS_PER_HOUR, 3600, commit=False)
    check_rate_limit(db, f"dd-message:{user.id}", 30, 60, commit=False)
    row = GroupMessage(group_id=gid, sender_id=user.id, content=content, kind=kind, client_id=str(key),
                       digest=digest, reply_to_id=reply, created_at=now)
    db.add(row)
    db.flush()
    if audio is not None:
        db.add(GroupVoice(message_id=row.id, uploader_id=user.id, audio=audio, byte_count=len(audio),
                          duration_ms=duration, expires_at=now + timedelta(days=settings.CHAT_VOICE_RETENTION_DAYS)))
        db.flush()
    for uid, seat in room.seats.items():
        if uid == user.id:
            continue
        # One unread conversation alert per recipient. New messages still refresh the room immediately.
        prior = db.scalar(select(DoubleDateNotice.notification_id).where(
            DoubleDateNotice.group_id == gid, DoubleDateNotice.user_id == uid,
            DoubleDateNotice.message_id > seat.read_through,
        ).limit(1))
        if prior is None:
            notice(db, uid, "New Double Date message", f"message:{row.id}", group=gid, message=row.id)
    result = message_outputs(db, room, [row], user.id, now)[0]
    db.commit()
    await signals(room.seats)
    return result


@router.post("/messages", status_code=201)
async def send(gid: str, payload: Send, user: Verified, db: Db):
    content = clean_text(payload.content)
    if not content:
        raise HTTPException(422, "Write a message.")
    chat_write(db)
    return await record_message(db, user, gid, payload.client_id, content, payload.reply_to_id)


@router.post("/voice", status_code=201)
async def send_voice(gid: str, request: Request, client_id: UUID, user: Verified, db: Db,
                     reply_to_id: int | None = Query(None, gt=0, le=2**63 - 1)):
    group_view(db, gid, user, utcnow())
    db.rollback()
    audio = await read_upload(request, settings.CHAT_VOICE_MAX_BYTES, content_types={"audio/wav"})
    duration = voice_duration_ms(audio, settings.CHAT_VOICE_MAX_BYTES, seconds=60)
    chat_write(db)
    return await record_message(db, user, gid, client_id, "", reply_to_id, audio=audio, duration=duration)


@router.patch("/messages/{mid}")
async def edit(gid: str, mid: int, payload: MessageEdit, user: Verified, db: Db):
    chat_write(db)
    now = utcnow()
    room = group_view(db, gid, user, now)
    row = message(db, gid, mid, user.id)
    if row.sender_id != user.id or row.withdrawn_at or row.kind != "text":
        raise unavailable()
    if now >= aware(row.created_at) + timedelta(minutes=settings.CHAT_EDIT_MINUTES):
        raise conflict("The edit window has closed.")
    text = clean_text(payload.content)
    if not text:
        raise HTTPException(422, "Write a message.")
    check_rate_limit(db, f"dd-edit:{user.id}", 30, commit=False)
    row.content, row.edited_at = text, now
    result = message_outputs(db, room, [row], user.id, now)[0]
    db.commit()
    await signals(room.seats, revoke=True)
    return result


@router.put("/messages/{mid}/reaction")
async def react(gid: str, mid: int, payload: ReactionUpdate, user: Verified, db: Db):
    chat_write(db)
    now = utcnow()
    room = group_view(db, gid, user, now)
    row = message(db, gid, mid, user.id)
    if row.withdrawn_at:
        raise unavailable()
    prior = db.get(GroupReaction, (row.id, user.id))
    check_rate_limit(db, f"dd-react:{user.id}", 60, commit=False)
    if payload.emoji:
        db.merge(GroupReaction(message_id=row.id, user_id=user.id, emoji=payload.emoji))
    elif prior:
        db.delete(prior)
    db.flush()
    result = message_outputs(db, room, [row], user.id, now)[0]
    db.commit()
    await signals(room.seats)
    return result


@router.delete("/messages/{mid}", status_code=204)
async def remove(gid: str, mid: int, user: Verified, db: Db, everyone: bool = False):
    chat_write(db)
    now = utcnow()
    room = group_view(db, gid, user, now)
    row = message(db, gid, mid, user.id)
    check_rate_limit(db, f"dd-delete:{user.id}", 30, commit=False)
    if everyone:
        if row.sender_id != user.id:
            raise unavailable()
        if row.withdrawn_at:
            return
        if now >= aware(row.created_at) + timedelta(hours=settings.CHAT_WITHDRAW_HOURS):
            raise conflict("The withdrawal window has closed.")
        row.content, row.withdrawn_at = "", now
        row.reply_to_id, row.edited_at = None, None
        db.execute(delete(GroupReaction).where(GroupReaction.message_id == row.id))
        db.execute(delete(GroupVoice).where(GroupVoice.message_id == row.id))
        delete_notices(db, DoubleDateNotice.message_id == row.id)
    else:
        db.add(GroupHide(message_id=row.id, user_id=user.id))
        delete_notices(db, (DoubleDateNotice.message_id == row.id) & (DoubleDateNotice.user_id == user.id))
    db.commit()
    await signals(room.seats if everyone else (user.id,), revoke=True)


@router.post("/read", status_code=204)
async def mark_read(gid: str, payload: Read, user: Verified, db: Db):
    chat_write(db)
    room = group_view(db, gid, user, utcnow())
    item = message(db, gid, payload.id, user.id)
    seat = room.seats[user.id]
    if item.id > seat.read_through:
        seat.read_through = item.id
        delete_notices(db, (DoubleDateNotice.group_id == gid) & (DoubleDateNotice.user_id == user.id)
                       & (DoubleDateNotice.message_id <= item.id))
        db.commit()
        await signals((user.id,))


@router.patch("/preferences", status_code=204)
async def group_preferences(gid: str, payload: Preferences, user: Verified, db: Db):
    chat_write(db)
    seat = group_view(db, gid, user, utcnow()).seats[user.id]
    check_rate_limit(db, f"dd-preferences:{user.id}", 30, commit=False)
    for attr, value in payload.model_dump(exclude_none=True).items():
        setattr(seat, attr, value)
    if seat.muted or seat.archived:
        delete_notices(db, (DoubleDateNotice.group_id == gid) & (DoubleDateNotice.user_id == user.id))
    db.commit()
    await signals((user.id,))


@router.post("/report", status_code=204)
def report(gid: str, payload: GroupReport, user: Verified, db: Db):
    chat_write(db)
    submit_report(gid, payload, user, db)


@router.post("/messages/{mid}/report", status_code=204)
def report_message(gid: str, mid: int, payload: ReportDetails, user: Verified, db: Db):
    chat_write(db)
    group_view(db, gid, user, utcnow())
    item = message(db, gid, mid, user.id)
    submit_report(gid, GroupReport(**payload.model_dump(), user_id=item.sender_id, message_id=mid), user, db)


def submit_report(gid: str, payload: GroupReport, user: Verified, db: Db):
    now = utcnow()
    room = group_view(db, gid, user, now, active=False)
    if payload.user_id == user.id or payload.user_id not in room.seats:
        raise unavailable()
    entry = None
    if payload.message_id:
        if room.group.status != "active":
            raise unavailable()
        entry = message(db, gid, payload.message_id, user.id)
        if entry.sender_id != payload.user_id or entry.withdrawn_at:
            raise unavailable()
    details = payload.details.strip()
    if len(details) < 5:
        raise HTTPException(422, "Describe what happened.")
    check_rate_limit(db, f"dd-report:{user.id}", 5, 3600, commit=False)
    row = Report(reporter_id=user.id, reported_user_id=payload.user_id, category=payload.category,
                 details=f"Double Date conversation: {details}")
    db.add(row)
    db.flush()
    if entry:
        audio = None
        if entry.kind == "voice":
            voice = db.get(GroupVoice, entry.id)
            total = db.scalar(select(func.sum(ChatReportEvidence.byte_count)).where(
                ChatReportEvidence.reporter_id == user.id, ChatReportEvidence.expires_at > now,
            )) or 0
            if voice and aware(voice.expires_at) > now and total + voice.byte_count <= settings.CHAT_VOICE_TOTAL_BYTES:
                audio = voice.audio
            if voice:
                db.add(DoubleDateMediaReport(report_id=row.id, message_id=entry.id))
        db.add(ChatReportEvidence(report_id=row.id, reporter_id=user.id, text=entry.content or "Group voice message",
                                  audio=audio, byte_count=len(audio or b""),
                                  expires_at=now + timedelta(days=settings.CHAT_REPORT_RETENTION_DAYS)))
    db.commit()
