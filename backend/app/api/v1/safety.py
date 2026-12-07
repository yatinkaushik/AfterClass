from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.api.v1.discovery import _available_profile, _positive_swipe
from app.api.v1.matches import _chat_write
from app.core.database import get_db
from app.models import BlindMatchSession, Block, Match, Profile, Report, User
from app.models.games import Game
from app.models.models import ProfileVoice
from app.schemas import MatchUserPreview, ReportCreate
from app.security.deps import get_current_verified_user
from app.security.rate_limit import check_rate_limit
from app.services.campus_hub import close_connections
from app.services.games import end_games, game_participant
from app.services.experiences import close_match_experiences, signal_experiences
from app.services.double_dates import block_pair, signals as double_date_signals
from app.services.moment_lifecycle import signals as moment_signals
from app.utils.profile_helpers import get_blocked_user_ids, serialize_preview
from app.websocket.manager import ws_manager

router = APIRouter(prefix="/safety", tags=["safety"])


@router.post("/block/{target_user_id}", status_code=status.HTTP_201_CREATED)
async def block_user(
    target_user_id: int,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> dict:
    if target_user_id == current_user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot block yourself.")

    _chat_write(db)
    target = db.get(User, target_user_id)
    if not target or not target.is_active or target.campus_id != current_user.campus_id:
        raise HTTPException(status_code=404, detail="Student not found.")
    existing = (
        db.query(Block)
        .filter(Block.blocker_id == current_user.id, Block.blocked_id == target_user_id)
        .first()
    )
    if not existing:
        db.add(Block(blocker_id=current_user.id, blocked_id=target_user_id))

    now = datetime.now(timezone.utc)
    close_connections(db, current_user.id, peer_id=target.id, now=now)
    end_games(db, and_(game_participant(current_user.id), game_participant(target.id)), now)
    double_date_people = block_pair(db, current_user.id, target.id, now)
    u1, u2 = sorted([current_user.id, target_user_id])
    match = db.query(Match).filter(Match.user1_id == u1, Match.user2_id == u2).first()
    if match:
        match.is_active = False
        close_match_experiences(db, match.id, now)
    match_id = match.id if match else None

    ended = db.query(BlindMatchSession).filter(
        BlindMatchSession.status == "active",
        or_(
            (BlindMatchSession.user1_id == u1) & (BlindMatchSession.user2_id == u2),
            (BlindMatchSession.user1_id == u2) & (BlindMatchSession.user2_id == u1),
        ),
    ).update({BlindMatchSession.status: "left"})
    db.commit()
    if ended:
        await ws_manager.send_to_user(target_user_id, "blind_match_changed", {})
        await ws_manager.send_to_user(current_user.id, "blind_match_changed", {})
    if match_id:
        for user_id in (target_user_id, current_user.id):
            await ws_manager.send_to_user(user_id, "conversation_closed", {"match_id": match_id})
    else:
        await ws_manager.send_to_user(target_user_id, "conversations_changed", {})
    await ws_manager.revoke_game_views((current_user.id, target_user_id))
    await double_date_signals(double_date_people | {current_user.id, target_user_id}, revoke=True)
    await moment_signals({current_user.id, target_user_id}, revoke=True)
    await signal_experiences({current_user.id, target_user_id}, revoke=True)
    return {"ok": True, "blocked_user_id": target_user_id}


@router.delete("/block/{target_user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def unblock_user(
    target_user_id: int,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> None:
    block = (
        db.query(Block)
        .filter(Block.blocker_id == current_user.id, Block.blocked_id == target_user_id, Block.anonymous.is_(False))
        .first()
    )
    if block:
        db.delete(block)
        db.commit()
        await moment_signals({current_user.id, target_user_id}, revoke=True)


@router.get("/blocks", response_model=list[MatchUserPreview])
def list_blocked_users(
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> list[MatchUserPreview]:
    rows = (
        db.query(Block, Profile)
        .join(Profile, Profile.user_id == Block.blocked_id)
        .filter(Block.blocker_id == current_user.id, Block.anonymous.is_(False))
        .all()
    )
    return [serialize_preview(profile).model_copy(update={"photos": []}) for _, profile in rows]


@router.post("/report", status_code=status.HTTP_201_CREATED)
async def report_user(
    payload: ReportCreate,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> dict:
    if payload.reported_user_id == current_user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot report yourself.")

    _chat_write(db)
    target = db.query(User).filter(User.id == payload.reported_user_id).first()
    if not target or not target.is_active or target.campus_id != current_user.campus_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reported user not found.")

    if payload.voice_id:
        voice = db.get(ProfileVoice, target.id)
        reciprocal = _positive_swipe(db, target.id, current_user.id)
        if not voice or voice.id != payload.voice_id or not _available_profile(
            current_user, target, get_blocked_user_ids(db, current_user.id), bool(reciprocal),
        ):
            raise HTTPException(404, "Voice prompt unavailable.")
        check_rate_limit(db, f"profile-voice-report:{current_user.id}", max_requests=10,
                         window_seconds=3600, commit=False)

    report = Report(
        voice_id=payload.voice_id,
        reporter_id=current_user.id,
        reported_user_id=payload.reported_user_id,
        category=payload.category,
        details=payload.details.strip(),
        status="pending",
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    await moment_signals({current_user.id, target.id}, revoke=True)
    return {"ok": True, "report_id": report.id, "message": "Report submitted to campus moderation."}
