from fastapi import APIRouter, Body, Depends, HTTPException, Response
from sqlalchemy import exists, or_, and_
from sqlalchemy.orm import Session, aliased, joinedload
from app.models import Swipe
from app.matching.discovery import POSITIVE_ACTIONS, available_profile
from app.utils.profile_helpers import get_blocked_user_ids
from app.websocket.manager import ws_manager
from app.api.v1.secret_crush import list_secret_crushes

from app.core.database import get_db
from app.models import Match, Message, Notification, User
from app.models.chat import ConversationSettings
from app.schemas import NotificationOut
from app.security.deps import get_current_verified_user
from app.security.rate_limit import check_rate_limit
from app.services.notifications import CATEGORIES, PREFERENCES_KEY, preferences
from app.services.chat import chat_enabled, eligible_matches, is_hidden, utcnow
from app.services.games import allowed_game_notices
from app.services.experiences import allowed_experience_notices
from app.services.double_dates import allowed_notices as allowed_double_date_notices
from app.services.moment_lifecycle import allowed_notices as allowed_moment_notices
from app.services.moments import read_snapshot
from app.services.features import CAMPUS_KINDS, availability
from app.utils.profile_helpers import calculate_age

router = APIRouter(prefix="/notifications", tags=["notifications"])


def available_category(flags: dict[str, bool], category: str) -> bool:
    keys = {
        "activity": ("hangouts", *CAMPUS_KINDS.values()),
        "game": ("games", "pass_the_aux", "date_planning"),
        "double_date": ("double_dates",),
        "moment": ("campus_moments",),
        "experience": ("playlists", "date_bucket_list", "date_reflections"),
    }
    return category not in keys or any(flags[key] for key in keys[category])


@router.get("", response_model=list[NotificationOut])
def list_notifications(
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> list[Notification]:
    read_snapshot(db)
    flags = availability(db, current_user.campus_id)
    hidden = [category for category in CATEGORIES if not available_category(flags, category)]
    rows = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id, Notification.type.not_in(hidden))
        .order_by(Notification.created_at.desc())
        .limit(40)
        .all()
    )
    result = []
    chat_links = {row.link for row in rows if row.type == "conversation_reminder"}
    allowed_reminders = set()
    allowed_messages = set()
    message_ids = [row.chat_message_id for row in rows if row.chat_message_id is not None]
    ready = chat_enabled(current_user)
    if ready and message_ids:
        eligible = eligible_matches(db, current_user).with_entities(Match.id)
        allowed_messages = {row.id for row in db.query(Message.id).filter(
            Message.id.in_(message_ids), Message.match_id.in_(eligible), Message.withdrawn_at.is_(None),
            ~is_hidden(current_user.id),
        )}
    if chat_links and ready and preferences(current_user.profile)["conversation_reminder"]:
        ids = [int(link.rsplit("/", 1)[1]) for link in chat_links if link and link.startswith("/chat/")
               and link.rsplit("/", 1)[1].isdigit() and len(link.rsplit("/", 1)[1]) < 19]
        eligible = eligible_matches(db, current_user).with_entities(Match.id).filter(Match.id.in_(ids))
        allowed_reminders = {f"/chat/{row.match_id}" for row in db.query(ConversationSettings).filter(
            ConversationSettings.user_id == current_user.id, ConversationSettings.match_id.in_(eligible),
            ConversationSettings.muted.is_(False), ConversationSettings.archived.is_(False),
            ConversationSettings.reminder_hours.is_not(None),
        )}
    game_notices = allowed_game_notices(db, current_user, [row.id for row in rows if row.type == "game"], utcnow())
    double_date_notices = allowed_double_date_notices(
        db, current_user, [row.id for row in rows if row.type == "double_date"], utcnow(),
    )
    moment_notices = allowed_moment_notices(db, current_user, [row.id for row in rows if row.type == "moment"], utcnow())
    experience_notices = allowed_experience_notices(
        db, current_user, [row.id for row in rows if row.type == "experience"], utcnow(),
    )
    reveals = reveal_links(db, current_user) if any(row.type == "secret_crush" for row in rows) else []
    for row in rows:
        if row.type == "secret_crush" and row.link not in reveals:
            continue
        link = row.link or ""
        kind = link.split("&kind=", 1)[-1] if "&kind=" in link else None
        if ((link.startswith("/activities") and not flags["hangouts"])
                or (link.startswith("/blind-match") and not flags["blind_match"])
                or (link.startswith("/weekly-pick") and not flags["weekly_pick"])
                or (link.startswith("/daily-question") and not flags["daily_question"])
                or (link.startswith("/campus?view=events") and not flags["campus_events"])
                or (link.startswith("/campus?view=requests") and not (
                    flags[CAMPUS_KINDS[kind]] if kind in CAMPUS_KINDS else all(flags[key] for key in CAMPUS_KINDS.values())
                ))):
            continue
        if row.type == "game" and row.id not in game_notices:
            continue
        if row.type == "double_date" and row.id not in double_date_notices:
            continue
        if row.type == "moment" and row.id not in moment_notices:
            continue
        if row.type == "experience" and row.id not in experience_notices:
            continue
        if row.chat_message_id is not None and row.chat_message_id not in allowed_messages:
            continue
        if row.type == "conversation_reminder" and row.link not in allowed_reminders:
            continue
        message = row.type == "message" or row.title.casefold().startswith("new message from ")
        result.append(NotificationOut(
            id=row.id, type="message" if message else row.type,
            title="New AfterClass message" if message else row.title,
            body="Open Chats to read it." if message else row.body,
            link=row.link, is_read=row.is_read, created_at=row.created_at, expires_at=moment_notices.get(row.id),
        ))
    return result


def unread_likes(db: Session, viewer: User, flags: dict[str, bool]) -> int:
    mine = aliased(Swipe)
    pairs = exists().where(or_(
        and_(Match.user1_id == viewer.id, Match.user2_id == User.id),
        and_(Match.user2_id == viewer.id, Match.user1_id == User.id),
    ))
    incoming = db.query(User).join(Swipe, Swipe.from_user_id == User.id).options(joinedload(User.profile)).filter(
        Swipe.to_user_id == viewer.id, Swipe.seen_at.is_(None), Swipe.action.in_(POSITIVE_ACTIONS),
        User.campus_id == viewer.campus_id, ~pairs,
        ~exists().where(and_(mine.from_user_id == viewer.id, mine.to_user_id == User.id)),
    )
    for kind, flag in (("moment", "campus_moments"), ("daily_answer", "daily_question")):
        if not flags[flag]:
            incoming = incoming.filter(or_(Swipe.liked_item_type.is_(None), Swipe.liked_item_type != kind))
    blocked = get_blocked_user_ids(db, viewer.id)
    count = 0
    for user in incoming.yield_per(64):
        if available_profile(viewer, user, blocked, True):
            count += 1
            if count >= 100:
                break
    return count


def reveal_links(db: Session, user: User) -> list[str]:
    return [f"/chat/{entry.match_id}" for entry in list_secret_crushes(Response(), user, db) if entry.is_revealed]


@router.get("/indicators")
def indicators(current_user: User = Depends(get_current_verified_user), db: Session = Depends(get_db)):
    read_snapshot(db)
    viewer = current_user
    flags = availability(db, viewer.campus_id)
    prefs = preferences(viewer.profile)
    chats = 0
    if chat_enabled(viewer) and prefs["message"]:
        excluded = db.query(ConversationSettings.match_id).filter(
            ConversationSettings.user_id == viewer.id,
            or_(ConversationSettings.muted.is_(True), ConversationSettings.archived.is_(True)),
        )
        chats = db.query(Message.id).filter(
            Message.match_id.in_(eligible_matches(db, viewer).with_entities(Match.id)),
            Message.match_id.not_in(excluded), Message.sender_id != viewer.id,
            Message.is_read.is_(False), Message.withdrawn_at.is_(None), ~is_hidden(viewer.id),
        ).limit(100).count()
    unread = db.query(Notification.id).filter_by(user_id=viewer.id, is_read=False)
    crushes = unread.filter(Notification.type == "secret_crush")
    return {
        "likes": unread_likes(db, viewer, flags) if prefs["match"] else 0,
        "chat": chats,
        "secret-crush": bool(prefs["secret_crush"] and crushes.first() and
                             crushes.filter(Notification.link.in_(reveal_links(db, viewer))).first()),
        "discover": bool(unread.filter(Notification.type == "discovery", Notification.link == "/discover").first()),
        "profile": bool(unread.filter(Notification.type.in_(("account", "safety", "verification", "profile"))).first()),
    }


@router.post("/seen/{section}", status_code=204)
async def seen_section(section: str, current_user: User = Depends(get_current_verified_user),
                       db: Session = Depends(get_db)):
    rows = db.query(Notification).filter_by(user_id=current_user.id, is_read=False)
    if section == "secret-crush":
        rows = rows.filter(Notification.type == "secret_crush", Notification.link.in_(reveal_links(db, current_user)))
    elif section == "discover":
        rows = rows.filter(Notification.type == "discovery", Notification.link == "/discover")
    else:
        raise HTTPException(404, "Unknown section.")
    changed = rows.update({"is_read": True}, synchronize_session=False)
    db.commit()
    if changed:
        await ws_manager.send_to_user(current_user.id, "notification", {})


@router.get("/preferences")
def get_preferences(current_user: User = Depends(get_current_verified_user), db: Session = Depends(get_db)) -> dict[str, bool]:
    flags = availability(db, current_user.campus_id)
    return {key: value for key, value in preferences(_settings_profile(current_user)).items()
            if available_category(flags, key)}


def _settings_profile(user: User):
    if not (user.profile and user.profile.onboarding_completed and user.campus.is_active
            and user.age_verified_18_plus and calculate_age(user.birth_date) >= 18):
        raise HTTPException(status_code=403, detail="Complete your verified campus profile first.")
    return user.profile


@router.put("/preferences")
async def update_preferences(
    changes: dict[str, bool] = Body(...),
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    if not changes or set(changes) - set(CATEGORIES):
        raise HTTPException(status_code=422, detail="Choose a supported in-app notification category.")
    flags = availability(db, current_user.campus_id)
    if any(not available_category(flags, category) for category in changes):
        raise HTTPException(404, "This notification category is unavailable.")
    if db.get_bind().dialect.name == "sqlite":
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
    profile = _settings_profile(current_user)
    check_rate_limit(db, f"notification-preferences:{current_user.id}", max_requests=30, commit=False)
    updated = {**preferences(profile), **changes}
    profile.personality_json = {**(profile.personality_json or {}), PREFERENCES_KEY: updated}
    if changes.get("conversation_reminder") is False:
        db.query(Notification).filter_by(user_id=current_user.id, type="conversation_reminder").delete()
    if changes.get("game") is False:
        db.query(Notification).filter_by(user_id=current_user.id, type="game").delete()
    if changes.get("double_date") is False:
        db.query(Notification).filter_by(user_id=current_user.id, type="double_date").delete()
    if changes.get("moment") is False:
        db.query(Notification).filter_by(user_id=current_user.id, type="moment").delete()
    if changes.get("experience") is False:
        db.query(Notification).filter_by(user_id=current_user.id, type="experience").delete()
    db.commit()
    await ws_manager.send_to_user(current_user.id, "notification", {})
    return {key: value for key, value in updated.items() if available_category(flags, key)}


@router.delete("/{notif_id}/reminder", status_code=204)
def dismiss_reminder(notif_id: int, current_user: User = Depends(get_current_verified_user),
                     db: Session = Depends(get_db)) -> None:
    if 0 < notif_id < 2**63:
        db.query(Notification).filter_by(id=notif_id, user_id=current_user.id,
                                         type="conversation_reminder").delete()
        db.commit()


@router.post("/read-all")
async def mark_all_read(
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> dict:
    db.query(Notification).filter(
        Notification.user_id == current_user.id,
        Notification.is_read == False,  # noqa: E712
    ).update({"is_read": True})
    db.commit()
    await ws_manager.send_to_user(current_user.id, "notification", {})
    return {"ok": True}


@router.post("/{notif_id}/read")
async def mark_read(
    notif_id: int,
    current_user: User = Depends(get_current_verified_user),
    db: Session = Depends(get_db),
) -> dict:
    notif = (
        db.query(Notification)
        .filter(Notification.id == notif_id, Notification.user_id == current_user.id)
        .first()
    )
    if not notif:
        raise HTTPException(status_code=404, detail="Notification unavailable.")
    notif.is_read = True
    db.commit()
    await ws_manager.send_to_user(current_user.id, "notification", {})
    return {"ok": True}
