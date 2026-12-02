import re

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from app.api.v1.auth import MEDIA_COOKIE, MEDIA_PATH
from app.api.v1.discovery import _available_profile, _positive_swipe
from app.core.database import get_db
from app.models import PhotoVerificationRequest, Profile, Report, User
from app.models.chat import ChatReportEvidence, ChatVoice
from app.models.models import ProfileVoice
from app.security.deps import authenticate_access_token, bearer_scheme
from app.services.chat import get_user_match, utcnow, visible_message
from app.services.media import media_service
from app.utils.profile_helpers import calculate_age, get_blocked_user_ids

router = APIRouter()
FILENAME = re.compile(r"[A-Za-z0-9_-]{1,120}\.(?:webp|png|jpe?g)")
HEADERS = {
    "Cache-Control": "private, no-store",
    "Vary": "Cookie, Authorization",
    "Cross-Origin-Resource-Policy": "same-origin",
    "X-Content-Type-Options": "nosniff",
}
TYPES = {".webp": "image/webp", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}


def _file(filename: str, evidence: bool, head: bool) -> Response | None:
    directories = (media_service.upload_dir / "verification", media_service.upload_dir) if evidence else (media_service.upload_dir,)
    for directory in directories:
        path = directory / filename
        try:
            if path.resolve().parent != directory.absolute() or path.is_symlink() or not path.is_file():
                continue
            size = path.stat().st_size
            return Response(None if head else path.read_bytes(), media_type=TYPES[path.suffix],
                            headers={**HEADERS, "Content-Length": str(size)})
        except OSError:
            continue
    return None


def _media_viewer(request: Request, credentials, db: Session) -> User:
    if request.headers.get("sec-fetch-site") in {"cross-site", "same-site"}:
        raise HTTPException(404)
    token = credentials.credentials if credentials else request.cookies.get(MEDIA_COOKIE)
    if not token:
        raise HTTPException(401)
    viewer = authenticate_access_token(token, db)
    if not (viewer.is_verified and viewer.age_verified_18_plus and viewer.campus.is_active
            and calculate_age(viewer.birth_date) >= 18):
        raise HTTPException(404)
    return viewer


@router.api_route(MEDIA_PATH + "/review/{request_id}", methods=["GET", "HEAD"], include_in_schema=False)
def review_reference(request_id: int, request: Request, credentials=Depends(bearer_scheme),
                     db: Session = Depends(get_db)) -> Response:
    missing = Response(status_code=404, headers=HEADERS)
    try:
        viewer = _media_viewer(request, credentials, db)
    except HTTPException as error:
        return Response(status_code=error.status_code, headers=HEADERS)
    review = db.get(PhotoVerificationRequest, request_id) if viewer.is_admin else None
    owner = db.get(User, review.user_id) if review and review.status == "pending" else None
    if not owner or not owner.is_active or owner.campus_id != viewer.campus_id or not owner.profile:
        return missing
    photos = owner.profile.photos_json or []
    filename = photos[0]["url"].removeprefix(f"{MEDIA_PATH}/") if photos else ""
    if not FILENAME.fullmatch(filename):
        return missing
    return _file(filename, evidence=False, head=request.method == "HEAD") or missing


def _voice_file(db: Session, voice_id: str, request: Request) -> Response:
    audio = db.scalar(select(ProfileVoice.audio).where(ProfileVoice.id == voice_id))
    return _wav_response(audio, request)


def _wav_response(audio: bytes | None, request: Request) -> Response:
    if audio is None:
        return Response(status_code=404, headers=HEADERS)

    length = len(audio)
    headers = {**HEADERS, "Accept-Ranges": "bytes", "Content-Length": str(length)}
    if request.method == "HEAD":
        return Response(media_type="audio/wav", headers=headers)
    requested = request.headers.get("range")
    if requested:
        match = re.fullmatch(r"bytes=(\d{0,10})-(\d{0,10})", requested)
        start = stop = 0
        if match:
            first, last = match.groups()
            if first:
                start, stop = int(first), min(length, int(last) + 1) if last else length
            elif last:
                start, stop = max(0, length - int(last)), length
        if not 0 <= start < stop <= length:
            return Response(status_code=416, headers={**HEADERS, "Content-Range": f"bytes */{length}"})
        headers.update({"Content-Range": f"bytes {start}-{stop - 1}/{length}", "Content-Length": str(stop - start)})
        return Response(audio[start:stop], status_code=206, media_type="audio/wav", headers=headers)
    return Response(audio, media_type="audio/wav", headers=headers)


@router.api_route(MEDIA_PATH + "/chat-voice/{match_id:int}/{message_id:int}", methods=["GET", "HEAD"], include_in_schema=False)
def protected_chat_voice(match_id: int, message_id: int, request: Request, credentials=Depends(bearer_scheme),
                         db: Session = Depends(get_db)) -> Response:
    try:
        viewer = _media_viewer(request, credentials, db)
        get_user_match(db, match_id, viewer.id)
        message = visible_message(db, match_id, message_id, viewer.id)
        audio = db.scalar(select(ChatVoice.audio).where(
            ChatVoice.message_id == message.id, ChatVoice.expires_at > utcnow(),
        )) if message.message_type == "voice" and not message.withdrawn_at else None
        return _wav_response(audio, request)
    except HTTPException as error:
        return Response(status_code=error.status_code, headers=HEADERS)


@router.api_route(MEDIA_PATH + "/chat-report/{report_id:int}", methods=["GET", "HEAD"], include_in_schema=False)
def protected_chat_report(report_id: int, request: Request, credentials=Depends(bearer_scheme),
                          db: Session = Depends(get_db)) -> Response:
    try:
        viewer = _media_viewer(request, credentials, db)
    except HTTPException as error:
        return Response(status_code=error.status_code, headers=HEADERS)
    audio = None
    if viewer.is_admin and 0 < report_id < 2**63:
        audio = db.scalar(select(ChatReportEvidence.audio).join(Report, Report.id == ChatReportEvidence.report_id)
                          .join(User, User.id == Report.reported_user_id)
                          .where(Report.id == report_id, Report.status == "pending", User.campus_id == viewer.campus_id,
                                 ChatReportEvidence.expires_at > utcnow()))
    return _wav_response(audio, request)


@router.api_route(MEDIA_PATH + "/voice/{voice_id}", methods=["GET", "HEAD"], include_in_schema=False)
@router.api_route(MEDIA_PATH + "/voice-review/{report_id:int}", methods=["GET", "HEAD"], include_in_schema=False)
def protected_voice(request: Request, credentials=Depends(bearer_scheme), db: Session = Depends(get_db)) -> Response:
    voice_id = request.path_params.get("voice_id")
    report_id = request.path_params.get("report_id")
    missing = Response(status_code=404, headers=HEADERS)
    try:
        viewer = _media_viewer(request, credentials, db)
    except HTTPException as error:
        return Response(status_code=error.status_code, headers=HEADERS)

    if report_id is not None:
        report = db.get(Report, report_id) if viewer.is_admin else None
        if not report or report.status != "pending" or not report.voice_id:
            return missing
        owner = db.get(User, report.reported_user_id)
        if not owner or not owner.is_active or owner.is_suspended or owner.campus_id != viewer.campus_id:
            return missing
        voice_id = report.voice_id

    if not voice_id or not re.fullmatch(r"[a-f0-9]{32}", voice_id):
        return missing
    if report_id is None:
        owner = db.scalar(select(User).join(ProfileVoice, ProfileVoice.user_id == User.id)
                          .where(ProfileVoice.id == voice_id))
        if not owner or (owner.id != viewer.id and not (
            owner.age_verified_18_plus and _available_profile(
                viewer, owner, get_blocked_user_ids(db, viewer.id),
                bool(owner.profile and owner.profile.is_incognito and _positive_swipe(db, owner.id, viewer.id)),
            )
        )):
            return missing
    return _voice_file(db, voice_id, request)


@router.api_route(MEDIA_PATH + "/{filename}", methods=["GET", "HEAD"], include_in_schema=False)
def protected_media(filename: str, request: Request, credentials=Depends(bearer_scheme),
                    db: Session = Depends(get_db)) -> Response:
    missing = Response(status_code=404, headers=HEADERS)
    if not FILENAME.fullmatch(filename):
        return missing
    try:
        viewer = _media_viewer(request, credentials, db)
    except HTTPException as error:
        return Response(status_code=error.status_code, headers=HEADERS)

    url = f"{MEDIA_PATH}/{filename}"
    evidence_id = filename.rsplit(".", 1)[0].removesuffix("_thumb")
    evidence = db.query(PhotoVerificationRequest).filter_by(image_id=evidence_id).first()
    if evidence:
        owner = db.get(User, evidence.user_id)
        if (evidence.status == "pending" and evidence.image_url == url and owner and owner.is_active
                and owner.campus_id == viewer.campus_id
                and (owner.id == viewer.id or viewer.is_admin)):
            return _file(filename, evidence=True, head=request.method == "HEAD") or missing
        return missing

    photos = func.json_each(Profile.photos_json).table_valued("value")
    references_url = exists(select(1).select_from(photos).where(
        (func.json_extract(photos.c.value, "$.url") == url)
        | (func.json_extract(photos.c.value, "$.thumb_url") == url)
    )).correlate(Profile)
    owners = db.scalars(select(User).join(Profile).where(references_url).limit(2)).all()
    if len(owners) != 1:
        return missing
    owner = owners[0]
    if owner.id != viewer.id and not (
        owner.age_verified_18_plus and _available_profile(
            viewer, owner, get_blocked_user_ids(db, viewer.id),
            owner.profile.is_incognito and bool(_positive_swipe(db, owner.id, viewer.id)),
        )
    ):
        return missing
    return _file(filename, evidence=False, head=request.method == "HEAD") or missing
