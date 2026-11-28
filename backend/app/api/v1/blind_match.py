import random
from fastapi import APIRouter, Body, Depends, HTTPException, status
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.matching.engine import compute_compatibility
from app.models import BlindMatchMessage, BlindMatchSession, Match, Profile, User
from app.moderation.guardrails import check_text_safety
from app.security.deps import get_current_verified_user
from app.services.notifications import create_and_push_notification
from app.utils.profile_helpers import get_blocked_user_ids, serialize_preview

router = APIRouter(prefix="/blind-match", tags=["blind-match"])

ALIASES = [
    "Velvet Comet",
    "Midnight Espresso",
    "Amber Echo",
    "Indigo Drift",
    "Quiet Monsoon",
    "Solaris Fox",
    "Starlight Chai",
    "Electric Lotus",
]


def _serialize_session(db: Session, s: BlindMatchSession, me_id: int) -> dict:
    is_u1 = s.user1_id == me_id
    my_alias = s.alias1 if is_u1 else s.alias2
    other_alias = s.alias2 if is_u1 else s.alias1
    other_id = s.user2_id if is_u1 else s.user1_id
    my_consent = s.user1_reveal_consent if is_u1 else s.user2_reveal_consent
    other_consent = s.user2_reveal_consent if is_u1 else s.user1_reveal_consent

    my_prof = db.query(Profile).filter(Profile.user_id == me_id).first()
    other_prof = db.query(Profile).filter(Profile.user_id == other_id).first()
    _, reasons = compute_compatibility(my_prof, other_prof) if (my_prof and other_prof) else (75, [])

    # NEVER expose identity unless status == "revealed"
    revealed_user = serialize_preview(other_prof).model_dump() if (s.status == "revealed" and other_prof) else None

    return {
        "id": s.id,
        "status": s.status,
        "my_alias": my_alias,
        "other_alias": other_alias,
        "my_reveal_consent": my_consent,
        "other_reveal_consent": other_consent,
        "compatibility_reasons": reasons,
        "shared_interests": sorted(
            {i for i in (my_prof.interests_json or [])} & {i for i in (other_prof.interests_json or [])}
        )
        if (my_prof and other_prof)
        else [],
        "match_id": s.match_id if s.status == "revealed" else None,
        "revealed_user": revealed_user,
    }


@router.get("/status")
def get_blind_match_status(
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> dict | None:
    session = (
        db.query(BlindMatchSession)
        .filter(
            BlindMatchSession.status.in_(["active", "revealed"]),
            or_(BlindMatchSession.user1_id == current_user.id, BlindMatchSession.user2_id == current_user.id),
        )
        .order_by(BlindMatchSession.id.desc())
        .first()
    )
    if not session:
        return None
    return _serialize_session(db, session, current_user.id)


@router.post("/join", status_code=status.HTTP_201_CREATED)
def join_blind_match(
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> dict:
    my_prof = db.query(Profile).filter(Profile.user_id == current_user.id).first()
    if not my_prof or not my_prof.onboarding_completed or not my_prof.blind_match_opt_in:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Enable Blind Match in Privacy settings first.")

    existing = (
        db.query(BlindMatchSession)
        .filter(
            BlindMatchSession.status == "active",
            or_(BlindMatchSession.user1_id == current_user.id, BlindMatchSession.user2_id == current_user.id),
        )
        .first()
    )
    if existing:
        return _serialize_session(db, existing, current_user.id)

    blocked = get_blocked_user_ids(db, current_user.id)
    my_prefs = set(my_prof.interested_in_json or ["all"])

    candidates = (
        db.query(User, Profile)
        .join(Profile, Profile.user_id == User.id)
        .filter(
            User.campus_id == current_user.campus_id,
            User.id != current_user.id,
            User.is_verified == True,  # noqa: E712
            User.is_active == True,  # noqa: E712
            User.is_suspended == False,  # noqa: E712
            Profile.blind_match_opt_in == True,  # noqa: E712
            Profile.onboarding_completed == True,  # noqa: E712
            Profile.is_paused == False,  # noqa: E712
        )
        .all()
    )

    best_candidate = None
    best_score = -1
    for u, p in candidates:
        if u.id in blocked:
            continue
        if "all" not in my_prefs and p.gender not in my_prefs and p.gender != "prefer_not_to_say":
            continue
        other_prefs = set(p.interested_in_json or ["all"])
        if "all" not in other_prefs and my_prof.gender not in other_prefs and my_prof.gender != "prefer_not_to_say":
            continue
        score, _ = compute_compatibility(my_prof, p)
        if score > best_score:
            best_score = score
            best_candidate = u

    if not best_candidate:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No eligible Blind Match partner available right now. Check back soon!",
        )

    a1, a2 = random.sample(ALIASES, 2)
    session = BlindMatchSession(
        user1_id=current_user.id,
        user2_id=best_candidate.id,
        alias1=a1,
        alias2=a2,
        status="active",
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return _serialize_session(db, session, current_user.id)


@router.get("/{session_id}/messages")
def get_blind_messages(
    session_id: int,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    s = (
        db.query(BlindMatchSession)
        .filter(
            BlindMatchSession.id == session_id,
            or_(BlindMatchSession.user1_id == current_user.id, BlindMatchSession.user2_id == current_user.id),
        )
        .first()
    )
    if not s:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Blind Match session not found.")

    msgs = (
        db.query(BlindMatchMessage)
        .filter(BlindMatchMessage.session_id == session_id)
        .order_by(BlindMatchMessage.created_at.asc())
        .all()
    )
    return [
        {
            "id": m.id,
            "is_mine": m.sender_id == current_user.id,
            "sender_alias": (s.alias1 if m.sender_id == s.user1_id else s.alias2),
            "content": m.content,
            "created_at": m.created_at.isoformat(),
        }
        for m in msgs
    ]


@router.post("/{session_id}/messages", status_code=status.HTTP_201_CREATED)
def send_blind_message(
    session_id: int,
    content: str = Body(..., embed=True, min_length=1, max_length=1000),
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> dict:
    s = (
        db.query(BlindMatchSession)
        .filter(
            BlindMatchSession.id == session_id,
            BlindMatchSession.status == "active",
            or_(BlindMatchSession.user1_id == current_user.id, BlindMatchSession.user2_id == current_user.id),
        )
        .first()
    )
    if not s:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Active Blind Match session not found.")

    ok, err = check_text_safety(content)
    if not ok:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=err)

    msg = BlindMatchMessage(session_id=session_id, sender_id=current_user.id, content=content.strip())
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return {
        "id": msg.id,
        "is_mine": True,
        "sender_alias": s.alias1 if current_user.id == s.user1_id else s.alias2,
        "content": msg.content,
        "created_at": msg.created_at.isoformat(),
    }


@router.post("/{session_id}/reveal")
async def consent_reveal(
    session_id: int,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> dict:
    s = (
        db.query(BlindMatchSession)
        .filter(
            BlindMatchSession.id == session_id,
            BlindMatchSession.status.in_(["active", "revealed"]),
            or_(BlindMatchSession.user1_id == current_user.id, BlindMatchSession.user2_id == current_user.id),
        )
        .first()
    )
    if not s:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Blind Match session not found.")

    if s.user1_id == current_user.id:
        s.user1_reveal_consent = True
    else:
        s.user2_reveal_consent = True

    if s.user1_reveal_consent and s.user2_reveal_consent and s.status != "revealed":
        s.status = "revealed"
        u1, u2 = sorted([s.user1_id, s.user2_id])
        match = db.query(Match).filter(Match.user1_id == u1, Match.user2_id == u2).first()
        if not match:
            p1 = db.query(Profile).filter(Profile.user_id == u1).first()
            p2 = db.query(Profile).filter(Profile.user_id == u2).first()
            score, _ = compute_compatibility(p1, p2) if (p1 and p2) else (80, [])
            match = Match(user1_id=u1, user2_id=u2, origin="blind_match", compatibility_score=score, is_active=True)
            db.add(match)
            try:
                db.commit()
                db.refresh(match)
            except IntegrityError:
                db.rollback()
                match = db.query(Match).filter(Match.user1_id == u1, Match.user2_id == u2).first()
        s.match_id = match.id
        other_id = s.user2_id if s.user1_id == current_user.id else s.user1_id
        await create_and_push_notification(
            db,
            other_id,
            "match",
            "Blind Match Revealed!",
            "You both consented to reveal identities. Say hello!",
            f"/chat/{match.id}",
        )

    db.commit()
    db.refresh(s)
    return _serialize_session(db, s, current_user.id)


@router.post("/{session_id}/leave")
def leave_blind_match(
    session_id: int,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> dict:
    s = (
        db.query(BlindMatchSession)
        .filter(
            BlindMatchSession.id == session_id,
            or_(BlindMatchSession.user1_id == current_user.id, BlindMatchSession.user2_id == current_user.id),
        )
        .first()
    )
    if s:
        s.status = "left"
        db.commit()
    return {"ok": True}
