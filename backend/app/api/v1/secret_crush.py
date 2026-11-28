from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.matching.engine import compute_compatibility
from app.models import Match, Profile, SecretCrush, User
from app.schemas import SecretCrushCreate, SecretCrushOut
from app.security.deps import get_current_verified_user
from app.services.notifications import create_and_push_notification
from app.utils.profile_helpers import get_blocked_user_ids, serialize_preview
from app.websocket.manager import ws_manager

router = APIRouter(prefix="/secret-crush", tags=["secret-crush"])
MAX_CRUSHES = 5


@router.get("", response_model=list[SecretCrushOut])
def list_secret_crushes(
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> list[SecretCrushOut]:
    crushes = (
        db.query(SecretCrush)
        .filter(SecretCrush.user_id == current_user.id)
        .order_by(SecretCrush.created_at.desc())
        .all()
    )
    out: list[SecretCrushOut] = []
    for c in crushes:
        matched_user = None
        if c.is_revealed and c.target_user_id:
            target_profile = db.query(Profile).filter(Profile.user_id == c.target_user_id).first()
            if target_profile:
                matched_user = serialize_preview(target_profile)
        out.append(
            SecretCrushOut(
                id=c.id,
                target_handle=c.target_handle,
                is_revealed=c.is_revealed,
                revealed_at=c.revealed_at,
                created_at=c.created_at,
                matched_user=matched_user,
            )
        )
    return out


@router.post("", response_model=SecretCrushOut, status_code=status.HTTP_201_CREATED)
async def add_secret_crush(
    payload: SecretCrushCreate,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> SecretCrushOut:
    my_profile = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    if not my_profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found.")

    if payload.target_handle == my_profile.handle:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="You cannot add yourself as a Secret Crush.")

    active_count = db.query(SecretCrush).filter(SecretCrush.user_id == current_user.id).count()
    if active_count >= MAX_CRUSHES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"You can have up to {MAX_CRUSHES} Secret Crushes at a time.",
        )

    existing = (
        db.query(SecretCrush)
        .filter(SecretCrush.user_id == current_user.id, SecretCrush.target_handle == payload.target_handle)
        .first()
    )
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="You already added this campus handle.")

    target_profile = db.query(Profile).filter(Profile.handle == payload.target_handle).first()
    target_user_id = target_profile.user_id if target_profile else None

    if target_user_id:
        blocked = get_blocked_user_ids(db, current_user.id)
        if target_user_id in blocked:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cannot add this user.")

    crush = SecretCrush(
        user_id=current_user.id,
        target_handle=payload.target_handle,
        target_user_id=target_user_id,
    )
    db.add(crush)
    db.commit()
    db.refresh(crush)

    # Check if mutual!
    matched_user_preview = None
    if target_user_id and target_profile:
        reciprocal = (
            db.query(SecretCrush)
            .filter(
                SecretCrush.user_id == target_user_id,
                SecretCrush.target_handle == my_profile.handle,
            )
            .first()
        )
        if reciprocal:
            now = datetime.now(timezone.utc)
            crush.is_revealed = True
            crush.revealed_at = now
            reciprocal.is_revealed = True
            reciprocal.revealed_at = now
            reciprocal.target_user_id = current_user.id

            u1, u2 = sorted([current_user.id, target_user_id])
            match = db.query(Match).filter(Match.user1_id == u1, Match.user2_id == u2).first()
            score, _ = compute_compatibility(my_profile, target_profile)
            if not match:
                match = Match(
                    user1_id=u1,
                    user2_id=u2,
                    origin="secret_crush",
                    compatibility_score=score,
                    is_active=True,
                )
                db.add(match)
            db.commit()
            db.refresh(match)

            matched_user_preview = serialize_preview(target_profile)

            await create_and_push_notification(
                db,
                target_user_id,
                "secret_crush",
                "Secret Crush Mutual Reveal!",
                f"You and @{my_profile.handle} ({my_profile.display_name}) both added each other as Secret Crushes!",
                f"/chat/{match.id}",
            )
            await ws_manager.send_to_user(
                target_user_id,
                "secret_crush_reveal",
                {
                    "handle": my_profile.handle,
                    "display_name": my_profile.display_name,
                    "match_id": match.id,
                },
            )

    return SecretCrushOut(
        id=crush.id,
        target_handle=crush.target_handle,
        is_revealed=crush.is_revealed,
        revealed_at=crush.revealed_at,
        created_at=crush.created_at,
        matched_user=matched_user_preview,
    )


@router.delete("/{crush_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_secret_crush(
    crush_id: int,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> None:
    crush = (
        db.query(SecretCrush)
        .filter(SecretCrush.id == crush_id, SecretCrush.user_id == current_user.id)
        .first()
    )
    if not crush:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Secret Crush entry not found.")
    db.delete(crush)
    db.commit()
