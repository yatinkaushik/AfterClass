from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.v1.media import FILENAME, HEADERS, _file, _media_viewer
from app.core.database import get_db
from app.models import Report, User
from app.models.moments import MomentMedia, MomentReport
from app.security.deps import bearer_scheme
from app.services.chat import utcnow
from app.services.features import availability, require
from app.services.moments import missing, read_snapshot, require_view

media = APIRouter(prefix="/uploads/moments")
Db = Annotated[Session, Depends(get_db)]


def photo_response(row: MomentMedia | MomentReport, request: Request) -> Response:
    return Response(content=None if request.method == "HEAD" else row.image, media_type="image/webp",
                    headers={**HEADERS, "Content-Length": str(row.byte_count)})


@media.api_route("/{moment_id}/{asset}", methods=["GET", "HEAD"], include_in_schema=False)
def content(moment_id: str, asset: Literal["photo", "avatar"], request: Request, db: Db,
            credentials=Depends(bearer_scheme)):
    try:
        read_snapshot(db)
        viewer = _media_viewer(request, credentials, db)
        require(availability(db, viewer.campus_id), "campus_moments")
        now = utcnow()
        moment, peers, _ = require_view(db, moment_id, viewer, now)
        if asset == "avatar":
            author = viewer if moment.author_id == viewer.id else peers.people[moment.author_id]
            photos = author.profile.photos_json or []
            name = str(photos[0].get("thumb_url", "")).removeprefix("/uploads/") if photos else ""
            if FILENAME.fullmatch(name):
                return _file(name, evidence=False, head=request.method == "HEAD") or Response(status_code=404, headers=HEADERS)
        else:
            row = db.scalar(select(MomentMedia).where(MomentMedia.moment_id == moment.id, MomentMedia.expires_at > now))
            if row:
                return photo_response(row, request)
        raise missing()
    except HTTPException as exc:
        return Response(status_code=exc.status_code, headers=HEADERS)


@media.api_route("/reports/{report_id:int}/photo", methods=["GET", "HEAD"], include_in_schema=False)
def reported_photo(report_id: int, request: Request, db: Db, credentials=Depends(bearer_scheme)):
    try:
        read_snapshot(db)
        viewer = _media_viewer(request, credentials, db)
        if not viewer.is_admin or not 0 < report_id < 2**63:
            raise missing()
        row = db.scalar(select(MomentReport).join(Report, Report.id == MomentReport.report_id)
            .join(User, User.id == Report.reported_user_id).where(
                Report.id == report_id, Report.status == "pending", User.campus_id == viewer.campus_id,
                MomentReport.expires_at > utcnow(), MomentReport.byte_count > 0,
            ))
        if not row:
            raise missing()
        return photo_response(row, request)
    except HTTPException as exc:
        return Response(status_code=exc.status_code, headers=HEADERS)
