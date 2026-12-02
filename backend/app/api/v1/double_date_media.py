from datetime import timedelta
from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from PIL import Image
from sqlalchemy import func, select
from starlette.concurrency import run_in_threadpool

from app.api.v1.double_date_groups import read_upload
from app.api.v1.double_dates import Db, Verified, read_scope, save_revision
from app.api.v1.media import FILENAME, HEADERS, _file, _media_viewer, _wav_response
from app.core.config import settings
from app.models import Report, User
from app.models.chat import ChatReportEvidence
from app.models.double_dates import DoubleDateMediaReport, Group, GroupVoice, PairPhoto, PairRevision
from app.security.deps import bearer_scheme
from app.security.rate_limit import check_rate_limit
from app.services.chat import aware, chat_write, utcnow
from app.services.double_date_chat import message
from app.services.double_dates import (
    OPAQUE, bounded_id, clear_pair_interests, close_groups, discovery_pair, fresh_id, group_view,
    members, require_pair, roster, signals, unavailable,
)
from app.services.media import MAX_UPLOAD_BYTES, decode_photo

router = APIRouter()
media = APIRouter(prefix="/uploads/double-dates")


def encode_pair_photo(raw: bytes) -> bytes:
    image = decode_photo(raw)
    image.thumbnail((1200, 1200), Image.Resampling.LANCZOS)
    image.info.clear()
    with BytesIO() as buffer:
        image.save(buffer, "WEBP", quality=84, method=4)
        data = buffer.getvalue()
    if len(data) > 750_000:
        raise HTTPException(413, "Choose a smaller group photograph.")
    return data


@router.post("/double-dates/pair/photos", status_code=201)
async def upload_photo(request: Request, user: Verified, db: Db):
    chat_write(db)
    expected = require_pair(db, user).id
    check_rate_limit(db, f"dd-photos:{user.id}", 5, 3600)
    raw = await read_upload(request, MAX_UPLOAD_BYTES, content_types={"image/jpeg", "image/png", "image/webp"})
    photo = await run_in_threadpool(encode_pair_photo, raw)
    chat_write(db)
    pair = require_pair(db, user)
    if pair.id != expected:
        raise unavailable()
    used = db.scalar(select(func.sum(PairPhoto.byte_count)).where(PairPhoto.pair_id == pair.id)) or 0
    if used + len(photo) > settings.DOUBLE_DATE_PHOTO_QUOTA_BYTES:
        raise HTTPException(413, "Remove a previous upload before adding another photo.")
    row = PairPhoto(id=fresh_id(), pair_id=pair.id, uploader_id=user.id, photo=photo,
                    byte_count=len(photo), created_at=utcnow())
    db.add(row)
    db.commit()
    return {"id": row.id}


def revoke_pair_photo(db: Db, pair, row: PairPhoto) -> set[int]:
    change = set(members(pair))
    current = db.get(PairRevision, (pair.id, pair.published)) if pair.published else None
    draft = db.get(PairRevision, (pair.id, pair.draft)) if pair.draft else None
    losing_public = current and current.photo_id == row.id
    if losing_public:
        pair.published = None
        change |= close_groups(db, (Group.first_pair == pair.id) | (Group.second_pair == pair.id), utcnow(), pending_only=True)
        clear_pair_interests(db, pair.id)
    if draft and draft.photo_id == row.id or losing_public and not draft:
        save_revision(db, pair, (draft or current).content, None)
    db.delete(row)
    return change


@router.delete("/double-dates/pair/photos/{photo_id}", status_code=204)
async def remove_photo(photo_id: str, user: Verified, db: Db):
    chat_write(db)
    pair = require_pair(db, user)
    row = db.get(PairPhoto, photo_id) if OPAQUE.fullmatch(photo_id) else None
    if not row or row.pair_id != pair.id:
        raise unavailable()
    change = revoke_pair_photo(db, pair, row)
    db.commit()
    await signals(change, revoke=True)


def photo_scope(db: Db, viewer: User, pair_id: str, group_id: str | None):
    if group_id:
        room = group_view(db, group_id, viewer, utcnow(), active=False)
        pair = next((row for row in room.pairs if row.id == pair_id), None)
        if not pair:
            raise unavailable()
        return pair, room.people, False
    own = require_pair(db, viewer)
    if own.id == pair_id:
        return own, roster(db, set(members(own))), True
    pair, people = discovery_pair(db, own, pair_id)
    return pair, people, False


@media.api_route("/pairs/{pair_id}/photo/{photo_id}", methods=["GET", "HEAD"], include_in_schema=False)
def pair_photo(pair_id: str, photo_id: str, request: Request, db: Db, credentials=Depends(bearer_scheme),
               group: str | None = None):
    try:
        read_scope(db)
        viewer = _media_viewer(request, credentials, db)
        pair, _, is_own = photo_scope(db, viewer, pair_id, group)
        row = db.get(PairPhoto, photo_id) if OPAQUE.fullmatch(photo_id) else None
        if not row or row.pair_id != pair_id:
            raise unavailable()
        published = db.get(PairRevision, (pair_id, pair.published)) if pair.published else None
        draft = db.get(PairRevision, (pair_id, pair.draft)) if is_own and pair.draft else None
        if not (published and published.photo_id == row.id or draft and draft.photo_id == row.id
                or is_own and not group and row.uploader_id == viewer.id and
                utcnow() < aware(row.created_at) + timedelta(hours=1)):
            raise unavailable()
        return Response(content=None if request.method == "HEAD" else row.photo, media_type="image/webp",
                        headers={**HEADERS, "Content-Length": str(row.byte_count)})
    except HTTPException as exc:
        return Response(status_code=exc.status_code, headers=HEADERS)


@media.api_route("/pairs/{pair_id}/avatar/{uid:int}", methods=["GET", "HEAD"], include_in_schema=False)
def avatar(pair_id: str, uid: int, request: Request, db: Db, credentials=Depends(bearer_scheme),
           group: str | None = None):
    try:
        read_scope(db)
        viewer = _media_viewer(request, credentials, db)
        pair, people, _ = photo_scope(db, viewer, pair_id, group)
        if uid not in members(pair):
            raise unavailable()
        photos = people.users[uid].profile.photos_json or []
        name = str(photos[0].get("thumb_url", "")).removeprefix("/uploads/") if photos else ""
        if FILENAME.fullmatch(name):
            return _file(name, evidence=False, head=request.method == "HEAD") or Response(status_code=404, headers=HEADERS)
        raise unavailable()
    except HTTPException as exc:
        return Response(status_code=exc.status_code, headers=HEADERS)


@media.api_route("/voice/{gid}/{mid:int}", methods=["GET", "HEAD"], include_in_schema=False)
def voice(gid: str, mid: int, request: Request, db: Db, credentials=Depends(bearer_scheme)):
    try:
        read_scope(db)
        viewer = _media_viewer(request, credentials, db)
        now = utcnow()
        group_view(db, gid, viewer, now)
        item = message(db, gid, mid, viewer.id)
        audio = db.scalar(select(GroupVoice.audio).where(
            GroupVoice.message_id == item.id, GroupVoice.expires_at > now,
        )) if item.kind == "voice" and not item.withdrawn_at else None
        return _wav_response(audio, request)
    except HTTPException as exc:
        return Response(status_code=exc.status_code, headers=HEADERS)


@media.api_route("/reported-photo/{report_id:int}", methods=["GET", "HEAD"], include_in_schema=False)
def reported_photo(report_id: int, request: Request, db: Db, credentials=Depends(bearer_scheme)):
    try:
        read_scope(db)
        viewer = _media_viewer(request, credentials, db)
        if not viewer.is_admin or not bounded_id(report_id):
            raise unavailable()
        row = db.scalar(select(PairPhoto).join(DoubleDateMediaReport, DoubleDateMediaReport.photo_id == PairPhoto.id)
            .join(Report, Report.id == DoubleDateMediaReport.report_id)
            .join(User, User.id == Report.reported_user_id)
            .join(ChatReportEvidence, ChatReportEvidence.report_id == Report.id)
            .where(Report.id == report_id, Report.status == "pending", ChatReportEvidence.expires_at > utcnow(),
                   User.campus_id == viewer.campus_id))
        if not row:
            raise unavailable()
        return Response(content=None if request.method == "HEAD" else row.photo, media_type="image/webp",
                        headers={**HEADERS, "Content-Length": str(row.byte_count)})
    except HTTPException as exc:
        return Response(status_code=exc.status_code, headers=HEADERS)
