from datetime import datetime, timezone
import secrets
from fastapi import APIRouter, Body, Depends, HTTPException, Query, status
from sqlalchemy import and_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import (
    Activity,
    Notification,
    AdminAuditLog,
    BetaInvite,
    Campus,
    Match,
    PhotoVerificationRequest,
    Profile,
    Report,
    SecretCrush,
    User,
)
from app.models.models import ProfileVoice
from app.models.chat import ChatReportEvidence, ChatVoice
from app.models.double_dates import DoubleDateMediaReport, GroupMember, GroupMessage, GroupVoice, Pair, PairPhoto
from app.models.moments import Moment, MomentReport
from app.schemas import AdminStatsOut, CampusCreate, CampusOut, ReportOut, ReportResolveRequest
from app.security.deps import get_current_admin_user
from app.services.campus_hub import close_connections
from app.services.games import end_games, game_participant, game_peers
from app.services.experiences import match_peers, signal_experiences
from app.services.double_dates import account_exit, signals as double_date_signals
from app.services.chat import aware
from app.services.moment_lifecycle import audience_targets, author_targets, close_moment, moment_notice, signals as moment_signals
from app.services.moments import read_snapshot
from app.services.retention import run_retention_cleanup
from app.api.v1.matches import _chat_write
from app.api.v1.profile import remove_photo
from app.api.v1.double_date_media import revoke_pair_photo
from app.websocket.manager import ws_manager

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/stats", response_model=AdminStatsOut)
def get_admin_stats(
    _admin: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
) -> AdminStatsOut:
    return AdminStatsOut(
        total_users=db.query(User).count(),
        verified_users=db.query(User).filter(User.is_verified == True).count(),  # noqa: E712
        active_matches=db.query(Match).filter(Match.is_active == True).count(),  # noqa: E712
        secret_crushes=db.query(SecretCrush).count(),
        mutual_crushes=db.query(SecretCrush).filter(SecretCrush.is_revealed == True).count() // 2,  # noqa: E712
        open_activities=db.query(Activity).filter(Activity.status.in_(["open", "full"])).count(),
        pending_reports=db.query(Report).filter(Report.status == "pending").count(),
        campuses_count=db.query(Campus).count(),
    )


@router.get("/reports", response_model=list[ReportOut])
def list_reports(
    admin: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
    before_id: int | None = Query(default=None, gt=0, le=2**63 - 1),
    limit: int = Query(default=100, ge=1, le=100),
) -> list[ReportOut]:
    read_snapshot(db)
    now = datetime.now(timezone.utc)
    query = (
        db.query(Report, Profile.display_name, ChatReportEvidence.text, ChatReportEvidence.byte_count, DoubleDateMediaReport.photo_id,
                 MomentReport.snapshot, MomentReport.byte_count, Moment.status)
        .join(User, User.id == Report.reported_user_id)
        .outerjoin(Profile, Profile.user_id == Report.reported_user_id)
        .outerjoin(ChatReportEvidence, and_(ChatReportEvidence.report_id == Report.id,
                                          Report.status == "pending",
                                          ChatReportEvidence.expires_at > datetime.now(timezone.utc)))
        .outerjoin(DoubleDateMediaReport, and_(DoubleDateMediaReport.report_id == Report.id,
                                              ChatReportEvidence.report_id.is_not(None)))
        .outerjoin(MomentReport, and_(MomentReport.report_id == Report.id, Report.status == "pending",
                                      MomentReport.expires_at > now))
        .outerjoin(Moment, Moment.id == MomentReport.moment_id)
        .filter(User.campus_id == admin.campus_id)
    )
    if before_id is not None:
        query = query.filter(Report.id < before_id)
    reports = query.order_by(Report.id.desc()).limit(limit).all()
    out: list[ReportOut] = []
    for r, handle, excerpt, byte_count, pair_photo, moment_evidence, moment_bytes, moment_status in reports:
        out.append(
            ReportOut(
                id=r.id,
                voice_id=r.voice_id,
                chat_excerpt=excerpt,
                chat_audio=bool(byte_count),
                pair_photo=bool(pair_photo),
                moment_evidence=moment_evidence,
                moment_photo=bool(moment_bytes),
                can_remove_moment=moment_status in ("active", "expired"),
                reporter_id=r.reporter_id,
                reported_user_id=r.reported_user_id,
                reported_name=handle or f"user_{r.reported_user_id}",
                category=r.category,
                details=r.details,
                status=r.status,
                admin_notes=r.admin_notes,
                created_at=r.created_at,
                resolved_at=r.resolved_at,
            )
        )
    return out


@router.post("/reports/{report_id}/resolve", response_model=ReportOut)
async def resolve_report(
    report_id: int,
    payload: ReportResolveRequest,
    admin: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
) -> ReportOut:
    _chat_write(db)
    report = (
        db.query(Report)
        .join(User, User.id == Report.reported_user_id)
        .filter(Report.id == report_id, User.campus_id == admin.campus_id)
        .first()
    )
    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found.")

    double_date_people = set()
    moment_people = set()
    experience_people = set()
    media_reference = db.get(DoubleDateMediaReport, report.id)
    if payload.remove_voice:
        if report.status != "pending" or payload.status != "action_taken":
            raise HTTPException(409, "Only a pending voice report can remove a recording.")
        if report.voice_id:
            removed = db.query(ProfileVoice).filter_by(user_id=report.reported_user_id, id=report.voice_id).delete()
        elif media_reference and media_reference.message_id:
            item = db.get(GroupMessage, media_reference.message_id)
            removed = db.query(GroupVoice).filter_by(uploader_id=report.reported_user_id, message_id=item.id).delete()
            double_date_people.update(row.user_id for row in db.query(GroupMember).filter_by(group_id=item.group_id))
        else:
            removed = db.query(ChatVoice).filter_by(
                sender_id=report.reported_user_id, message_id=report.chat_message_id,
            ).delete()
        if not removed:
            raise HTTPException(409, "The reported recording is no longer available.")
        db.add(AdminAuditLog(admin_id=admin.id, action="remove_reported_voice", target_type="report",
                             target_id=report.id, details="Removed recording referenced by report."))
    if payload.remove_pair_photo:
        photo = db.get(PairPhoto, media_reference.photo_id) if media_reference and media_reference.photo_id else None
        evidence = db.get(ChatReportEvidence, report.id)
        now = datetime.now(timezone.utc)
        if (report.status != "pending" or payload.status != "action_taken" or not photo
                or photo.uploader_id != report.reported_user_id or not evidence
                or evidence.expires_at.replace(tzinfo=timezone.utc) <= now):
            raise HTTPException(409, "The reported pair photo is no longer available for removal.")
        double_date_people |= revoke_pair_photo(db, db.get(Pair, photo.pair_id), photo)
        db.add(AdminAuditLog(admin_id=admin.id, action="remove_reported_pair_photo", target_type="report",
                             target_id=report.id, details="Removed photograph referenced by report."))
    if payload.moment_action:
        now = datetime.now(timezone.utc)
        evidence = db.get(MomentReport, report.id)
        moment = db.get(Moment, evidence.moment_id) if evidence and evidence.moment_id else None
        if (report.status != "pending" or payload.status != "action_taken" or not moment
                or moment.author_id != report.reported_user_id or moment.campus_id != admin.campus_id
                or moment.status not in ("active", "expired") or aware(evidence.expires_at) <= now):
            raise HTTPException(409, "The reported Moment is no longer available for moderation.")
        moment_people |= audience_targets(db, moment, now)
        close_moment(db, moment, now, "restricted" if payload.moment_action == "restrict" else "deleted")
        author = db.get(User, moment.author_id)
        moment_notice(db, moment, author, None, "moderation", "Campus moderation removed a Moment from view")
        db.add(AdminAuditLog(admin_id=admin.id, action=f"moment_{payload.moment_action}", target_type="report",
                             target_id=report.id, details="Revoked ordinary access to the Moment referenced by the report."))

    report.status = payload.status
    report.admin_notes = payload.admin_notes
    report.resolved_by_id = admin.id
    report.resolved_at = datetime.now(timezone.utc)

    suspended_user_id: int | None = None
    game_partners: list[int] = []
    if payload.suspend_user:
        target = db.query(User).filter(User.id == report.reported_user_id, User.campus_id == admin.campus_id).first()
        if target and not target.is_admin:
            now = datetime.now(timezone.utc)
            moment_people |= author_targets(db, target.id, now)
            experience_people |= match_peers(db, target.id)
            target.is_suspended = True
            game_partners = game_peers(db, target.id)
            close_connections(db, target.id, now=now)
            end_games(db, game_participant(target.id), now, active_only=True)
            double_date_people |= account_exit(db, target.id, now)
            target.session_version += 1
            target.suspension_reason = payload.admin_notes or f"Suspended following {report.category} report."
            suspended_user_id = target.id

    db.add(AdminAuditLog(admin_id=admin.id, action=f"report_{payload.status}", target_type="report", target_id=report.id, details=f"suspend={payload.suspend_user}"))
    db.commit()
    await double_date_signals(double_date_people, revoke=True)
    await moment_signals(moment_people, revoke=True)
    await signal_experiences(experience_people, revoke=True)
    if suspended_user_id is not None:
        await ws_manager.close_invalid(suspended_user_id)
        await ws_manager.revoke_game_views(game_partners)
    db.refresh(report)
    prof = db.query(Profile).filter(Profile.user_id == report.reported_user_id).first()
    return ReportOut(
        id=report.id,
        voice_id=report.voice_id,
        reporter_id=report.reporter_id,
        reported_user_id=report.reported_user_id,
        reported_name=prof.display_name if prof else f"user_{report.reported_user_id}",
        category=report.category,
        details=report.details,
        status=report.status,
        admin_notes=report.admin_notes,
        created_at=report.created_at,
        resolved_at=report.resolved_at,
    )


@router.get("/campuses", response_model=list[CampusOut])
def admin_list_campuses(
    _admin: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
) -> list[Campus]:
    return db.query(Campus).order_by(Campus.id.asc()).all()


@router.post("/campuses", response_model=CampusOut, status_code=status.HTTP_201_CREATED)
def admin_create_campus(
    payload: CampusCreate,
    _admin: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
) -> Campus:
    if db.query(Campus).filter(Campus.slug == payload.slug).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Campus slug already exists.")
    campus = Campus(
        slug=payload.slug.strip().lower(),
        name=payload.name.strip(),
        short_name=payload.short_name.strip(),
        email_domain=payload.email_domain.strip().lower(),
        city=payload.city.strip(),
        country=payload.country.strip(),
        timezone_name=payload.timezone_name,
        spots_json=payload.spots_json,
        is_active=True,
    )
    db.add(campus)
    db.commit()
    db.refresh(campus)
    return campus


@router.patch("/campuses/{campus_id}/toggle", response_model=CampusOut)
def toggle_campus(
    campus_id: int,
    _admin: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
) -> Campus:
    campus = db.query(Campus).filter(Campus.id == campus_id).first()
    if not campus:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Campus not found.")
    campus.is_active = not campus.is_active
    db.add(AdminAuditLog(admin_id=_admin.id, action="toggle_campus", target_type="campus", target_id=campus.id, details=f"is_active={campus.is_active}"))
    db.commit()
    db.refresh(campus)
    return campus


@router.get("/verifications")
def list_photo_verifications(
    _admin: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    reqs = db.query(PhotoVerificationRequest, Profile).join(
        User, User.id == PhotoVerificationRequest.user_id,
    ).join(Profile, Profile.user_id == User.id).filter(
        User.campus_id == _admin.campus_id, User.is_active.is_(True),
    ).order_by(PhotoVerificationRequest.created_at.desc()).all()
    out: list[dict] = []
    for r, prof in reqs:
        out.append({
            "id": r.id,
            "display_name": prof.display_name,
            "pose_prompt": r.pose_prompt,
            "image_url": r.image_url if r.status == "pending" else None,
            "reference_url": f"/uploads/review/{r.id}" if r.status == "pending" and prof.photos_json else None,
            "status": r.status,
            "created_at": r.created_at.isoformat(),
        })
    return out


@router.post("/verifications/{req_id}/review")
async def review_photo_verification(
    req_id: int,
    decision: str = Body(..., embed=True),
    notes: str = Body("", embed=True, max_length=400),
    admin: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
) -> dict:
    if decision not in ("approved", "rejected"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Decision must be approved or rejected.")
    notes = notes.strip()
    if decision == "rejected" and not notes:
        raise HTTPException(status_code=422, detail="Add a reason so the student can resubmit.")
    _chat_write(db)
    req = db.query(PhotoVerificationRequest).join(User, User.id == PhotoVerificationRequest.user_id).filter(
        PhotoVerificationRequest.id == req_id, User.campus_id == admin.campus_id, User.is_active.is_(True),
    ).first()
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Verification request not found.")

    if req.status != "pending":
        raise HTTPException(status_code=409, detail="This request was already reviewed.")
    prof = db.query(Profile).filter(Profile.user_id == req.user_id).first()
    if decision == "approved" and not (prof and prof.photos_json):
        raise HTTPException(status_code=409, detail="The student needs a current profile photo.")
    req.status = decision
    req.reviewer_notes = notes
    req.reviewed_at = datetime.now(timezone.utc)
    if decision == "approved":
        prof.photo_verified = True
    db.add(Notification(user_id=req.user_id, type="verification", title="Photo review complete",
                        body="Open your profile to see the verification result.", link="/profile"))

    # Delete stored verification evidence image once reviewed
    db.add(AdminAuditLog(admin_id=admin.id, action=f"photo_verification_{decision}", target_type="user", target_id=req.user_id, details=notes))
    db.commit()
    remove_photo(req.image_id, evidence=True)
    await ws_manager.send_to_user(req.user_id, "notification", {})
    return {"ok": True, "status": req.status}


@router.get("/users")
def admin_list_users(
    admin: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    rows = (
        db.query(User, Profile)
        .outerjoin(Profile, Profile.user_id == User.id)
        .filter(User.campus_id == admin.campus_id)
        .order_by(User.id.asc())
        .limit(100)
        .all()
    )
    return [
        {
            "id": u.id,
            "email": u.email,
            "display_name": p.display_name if p else None,
            "is_verified": u.is_verified,
            "is_suspended": u.is_suspended,
            "is_admin": u.is_admin,
            "photo_verified": p.photo_verified if p else False,
        }
        for u, p in rows
    ]


@router.post("/users/{user_id}/toggle-suspend")
async def admin_toggle_suspend(
    user_id: int,
    admin: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
) -> dict:
    _chat_write(db)
    target = db.query(User).filter(User.id == user_id, User.campus_id == admin.campus_id).first()
    if not target or target.is_admin:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot suspend this account.")
    now = datetime.now(timezone.utc)
    moment_people = author_targets(db, target.id, now)
    experience_people = match_peers(db, target.id)
    target.is_suspended = not target.is_suspended
    game_partners = []
    double_date_people = set()
    if target.is_suspended:
        now = datetime.now(timezone.utc)
        game_partners = game_peers(db, target.id)
        close_connections(db, target.id, now=now)
        end_games(db, game_participant(target.id), now, active_only=True)
        double_date_people = account_exit(db, target.id, now)
    target.session_version += 1
    target.suspension_reason = "Suspended by campus moderation." if target.is_suspended else None
    db.add(AdminAuditLog(admin_id=admin.id, action="toggle_suspend", target_type="user", target_id=target.id, details=f"suspended={target.is_suspended}"))
    db.flush()
    if not target.is_suspended:
        moment_people |= author_targets(db, target.id, now)
        db.add(Notification(user_id=target.id, type="discovery", title="Discovery access restored",
                            body="You can return to Discover when you are ready.", link="/discover"))
    db.commit()
    await moment_signals(moment_people, revoke=True)
    await signal_experiences(experience_people, revoke=True)
    if target.is_suspended:
        await ws_manager.close_invalid(target.id)
        await ws_manager.revoke_game_views(game_partners)
        await double_date_signals(double_date_people, revoke=True)
    return {"id": target.id, "is_suspended": target.is_suspended}


@router.post("/retention/cleanup")
def admin_retention_cleanup(
    admin: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
) -> dict:
    counts = run_retention_cleanup(db)
    db.add(AdminAuditLog(admin_id=admin.id, action="retention_cleanup", target_type="system", target_id=admin.campus_id, details=str(counts)))
    db.commit()
    return counts


@router.get("/beta-invites")
def list_beta_invites(
    _admin: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    invites = db.query(BetaInvite).order_by(BetaInvite.id.desc()).limit(100).all()
    return [
        {
            "id": inv.id,
            "code": inv.code,
            "max_uses": inv.max_uses,
            "used_count": inv.used_count,
            "is_active": inv.is_active,
            "created_at": inv.created_at.isoformat(),
        }
        for inv in invites
    ]


@router.post("/beta-invites", status_code=status.HTTP_201_CREATED)
def create_beta_invite(
    max_uses: int = Body(1, embed=True, ge=1, le=500),
    admin: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
) -> dict:
    code = f"AC-{secrets.token_urlsafe(9).upper()}"
    invite = BetaInvite(code=code, max_uses=max_uses, used_count=0, is_active=True)
    db.add(invite)
    db.flush()
    db.add(AdminAuditLog(admin_id=admin.id, action="create_beta_invite", target_type="beta_invite", target_id=invite.id, details=f"max_uses={max_uses}"))
    db.commit()
    return {"id": invite.id, "code": invite.code, "max_uses": invite.max_uses, "used_count": 0}


@router.get("/audit-logs")
def list_audit_logs(
    _admin: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    logs = db.query(AdminAuditLog).order_by(AdminAuditLog.created_at.desc()).limit(50).all()
    return [
        {
            "id": l.id,
            "admin_id": l.admin_id,
            "action": l.action,
            "target_type": l.target_type,
            "target_id": l.target_id,
            "details": l.details,
            "created_at": l.created_at.isoformat(),
        }
        for l in logs
    ]
