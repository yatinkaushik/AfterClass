"""Authorization and lifecycle shared by every Double Dates surface."""
from dataclasses import dataclass
from datetime import datetime, timedelta
import re
from hashlib import sha256
from secrets import token_urlsafe
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import and_, delete, exists, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.matching.discovery import available_profile, mutual_preferences
from app.matching.preferences import public_attributes
from app.models import Block, Notification, Report, User
from app.models.double_dates import (
    DatePlan, DoubleDateNotice, Group, GroupHide, GroupMember, GroupMessage, GroupVibe, GroupVoice,
    Pair, PairApproval, PairInterest, PairInvitation, PairPhoto, PairRevision, PairSeat,
)
from app.moderation.guardrails import check_text_safety
from app.services.chat import aware, chat_enabled, utcnow
from app.services.notifications import add_notification, preferences
from app.websocket.manager import ws_manager

OPAQUE = re.compile(r"[a-f0-9]{32}")
INVITE_CODE = re.compile(r"[A-Za-z0-9_-]{43}")
PRIVATE_TEXT = re.compile(
    r"(?i)https?://|\b(?:gps|live location|hostel|dorm|classroom|class schedule|timetable|apartment|my address)\b"
    r"|\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b|(?:\+?\d[()\s-]*){10,}"
    r"|\b\d{1,6}\s+[\w'-]+(?:\s+[\w'-]+){0,4}\s+(?:street|road|lane|avenue|drive)\b"
    r"|(?<!\d)[+-]?\d{1,3}\.\d{3,}\s*[,;]\s*[+-]?\d{1,3}\.\d{3,}(?!\d)"
)
LIVE_GROUP = ("pending", "active")
INTEREST_LIFETIME = timedelta(days=14)


def unavailable() -> HTTPException:
    return HTTPException(404, "Double Date unavailable.")


def conflict(message: str = "This Double Date has changed. Refresh and try again.") -> HTTPException:
    return HTTPException(409, message)


def clean_text(value: str, *, public_plan: bool = False) -> str:
    text = value.strip()
    ok, reason = check_text_safety(text)
    if not ok:
        raise HTTPException(422, reason)
    if public_plan and PRIVATE_TEXT.search(text):
        raise HTTPException(422, "Use public places and general plans. Leave out contact details and private schedules.")
    return text


def eligible(user: User | None) -> bool:
    return chat_enabled(user) and not user.profile.is_incognito and not user.profile.is_paused


def require_user(user: User) -> None:
    if not eligible(user):
        raise HTTPException(403, "Double Dates needs an active, visible campus profile.")


def members(pair: Pair) -> tuple[int, int]:
    return pair.first_id, pair.second_id


def pair_has(user_id: int):
    return or_(Pair.first_id == user_id, Pair.second_id == user_id)


def bounded_id(value: int) -> bool:
    return 0 < value < 2**63


def pair_lookup(db: Session, pair_id: str) -> Pair | None:
    return db.get(Pair, pair_id) if OPAQUE.fullmatch(pair_id) else None


def own_pair(db: Session, user_id: int) -> Pair | None:
    seat = db.get(PairSeat, user_id)
    return db.get(Pair, seat.pair_id) if seat else None


@dataclass
class Roster:
    users: dict[int, User]
    blocks: set[tuple[int, int]]
    reports: set[tuple[int, int]]


def roster(db: Session, ids: set[int], *, include_reports: bool = False) -> Roster:
    if not ids:
        return Roster({}, set(), set())
    users = db.scalars(select(User).options(joinedload(User.profile), joinedload(User.campus)).where(User.id.in_(ids)))
    blocks = db.execute(select(Block.blocker_id, Block.blocked_id).where(
        Block.blocker_id.in_(ids), Block.blocked_id.in_(ids),
    ))
    reports = db.execute(select(Report.reporter_id, Report.reported_user_id).where(
        Report.reporter_id.in_(ids), Report.reported_user_id.in_(ids),
    )) if include_reports else ()
    return Roster({u.id: u for u in users}, {tuple(sorted(row)) for row in blocks}, {tuple(sorted(row)) for row in reports})


def friends_allowed(people: Roster, first: int, second: int, *, reports: bool = True) -> bool:
    a, b = people.users.get(first), people.users.get(second)
    link = tuple(sorted((first, second)))
    return bool(first != second and eligible(a) and eligible(b) and a.campus_id == b.campus_id
                and link not in people.blocks and (not reports or link not in people.reports))


def pair_ready(people: Roster, pair: Pair, *, visible: bool = False) -> bool:
    if pair.closed_at or visible and (pair.paused or not pair.published):
        return False
    return friends_allowed(people, *members(pair), reports=visible) and all(
        people.users[value].campus_id == pair.campus_id for value in members(pair)
    )


def pairs_allowed(people: Roster, first: Pair, second: Pair, *, discovery: bool = True) -> bool:
    if first.campus_id != second.campus_id or len(set(members(first) + members(second))) != 4:
        return False
    if not pair_ready(people, first, visible=discovery) or not pair_ready(people, second, visible=discovery):
        return False
    for a in members(first):
        for b in members(second):
            if not friends_allowed(people, a, b, reports=discovery):
                return False
            if discovery:
                x, y = people.users[a], people.users[b]
                # Group discovery honors all four cross-pair preference checks.
                if not available_profile(x, y, set(), False) or not mutual_preferences(x, y):
                    return False
    return True


def require_pair(db: Session, user: User) -> Pair:
    require_user(user)
    pair = own_pair(db, user.id)
    if pair and user.id in members(pair) and pair_ready(roster(db, set(members(pair))), pair):
        return pair
    raise unavailable()


def discovery_pair(db: Session, first: Pair, target: str) -> tuple[Pair, Roster]:
    other = pair_lookup(db, target)
    if other:
        people = roster(db, set(members(first) + members(other)), include_reports=True)
        if pairs_allowed(people, first, other):
            return other, people
    raise unavailable()


@dataclass
class Room:
    group: Group
    pairs: tuple[Pair, Pair]
    seats: dict[int, GroupMember]
    people: Roster


def group_view(db: Session, group_id: str, user: User, now: datetime, *, active: bool = True) -> Room:
    if not OPAQUE.fullmatch(group_id) or not eligible(user) or not db.get(GroupMember, (group_id, user.id)):
        raise unavailable()
    group = db.get(Group, group_id)
    pending = group.status == "pending" if group else False
    if not group or group.status not in LIVE_GROUP or active and pending or pending and aware(group.expires_at) <= now:
        raise unavailable()
    first, second = db.get(Pair, group.first_pair), db.get(Pair, group.second_pair)
    if not first or not second:
        raise unavailable()
    if pending and (first.published, second.published) != (group.first_version, group.second_version):
        raise unavailable()
    seats = {row.user_id: row for row in db.scalars(select(GroupMember).where(GroupMember.group_id == group.id))}
    if len(seats) != 4 or set(seats) != set(members(first) + members(second)):
        raise unavailable()
    people = roster(db, set(seats), include_reports=pending)
    if not pairs_allowed(people, first, second, discovery=pending):
        raise unavailable()
    return Room(group, (first, second), seats, people)


def revision_out(row: PairRevision | None) -> dict | None:
    if not row:
        return None
    return {"version": row.version, **row.content, "photo_id": row.photo_id}


def pair_card(pair: Pair, row: PairRevision, people: Roster) -> dict:
    return {
        "id": pair.id, **revision_out(row),
        "members": [{
            "id": uid, "name": people.users[uid].profile.display_name,
            "avatar": bool(people.users[uid].profile.photos_json),
            "interests": public_attributes(people.users[uid].profile).get("hobbies", [])[:6],
        } for uid in members(pair)],
    }


def room_out(db: Session, room: Room, viewer: int) -> dict:
    group = room.group
    seat = room.seats[viewer]
    result = {
        "id": group.id, "status": group.status, "confirmed": seat.confirmed,
        "muted": seat.muted, "archived": seat.archived, "read_through": seat.read_through,
        "participants": [{
            "id": uid, "name": room.people.users[uid].profile.display_name,
            "pair_id": pair.id, "avatar": bool(room.people.users[uid].profile.photos_json),
        } for pair in room.pairs for uid in members(pair)],
    }
    if group.status == "pending":
        result["revision"] = f"{group.first_version}:{group.second_version}"
        result["expires_at"] = aware(group.expires_at)
        result["pairs"] = [
            pair_card(pair, db.get(PairRevision, (pair.id, version)), room.people)
            for pair, version in zip(room.pairs, (group.first_version, group.second_version))
        ]
    return result


def fresh_id() -> str:
    return uuid4().hex


def new_code() -> str:
    return token_urlsafe(32)


def invite_digest(code: str) -> str:
    return sha256(code.encode()).hexdigest()


def close_invitation(row: PairInvitation, status: str) -> None:
    row.status = status
    row.open_sender = None
    row.digest = None


def delete_notices(db: Session, scope) -> None:
    ids = select(DoubleDateNotice.notification_id).where(scope)
    db.execute(delete(Notification).where(Notification.id.in_(ids)).execution_options(synchronize_session=False))


def close_groups(db: Session, scope, now: datetime, *, pending_only: bool = False) -> set[int]:
    states = ("pending",) if pending_only else LIVE_GROUP
    items = db.scalars(select(Group).where(Group.status.in_(states), scope)).all()
    changed = set()
    for group in items:
        seats = list(db.scalars(select(GroupMember).where(GroupMember.group_id == group.id)))
        changed.update(seat.user_id for seat in seats)
        group.status, group.live_key, group.closed_at = "closed", None, now
        delete_notices(db, DoubleDateNotice.group_id == group.id)
        # Closing a room clears ordinary content. The separate reporting snapshot keeps its own clock.
        for model in (GroupMessage, GroupVibe, DatePlan):
            db.execute(delete(model).where(model.group_id == group.id).execution_options(synchronize_session=False))
        for seat in seats:
            seat.confirmed = False
        group_id = group.id
        for seat in seats:
            if eligible(db.get(User, seat.user_id)) and not (seat.muted or seat.archived):
                notice(db, seat.user_id, "Double Date closed", f"closed:{group_id}", group=group_id)
    return changed


def clear_pair_interests(db: Session, pair_id: str) -> None:
    db.execute(delete(PairInterest).where(or_(PairInterest.sender_pair == pair_id, PairInterest.target_pair == pair_id))
               .execution_options(synchronize_session=False))
    delete_notices(db, or_(
        DoubleDateNotice.pair_id == pair_id,
        DoubleDateNotice.dedupe.like(f"incoming:{pair_id}:%"),
        DoubleDateNotice.dedupe.like(f"interest:%:{pair_id}"),
    ))


def dissolve(db: Session, pair: Pair, now: datetime) -> set[int]:
    pair.closed_at = now
    pair.paused = True
    changed = close_groups(db, or_(Group.first_pair == pair.id, Group.second_pair == pair.id), now)
    clear_pair_interests(db, pair.id)
    db.execute(delete(PairSeat).where(PairSeat.pair_id == pair.id))
    # Removing revisions and photo bytes also revokes previously distributed media paths.
    db.execute(delete(PairRevision).where(PairRevision.pair_id == pair.id))
    db.execute(delete(PairPhoto).where(PairPhoto.pair_id == pair.id))
    return changed | set(members(pair))


def account_exit(db: Session, user_id: int, now: datetime, *, deleting: bool = False) -> set[int]:
    pair = own_pair(db, user_id)
    closure_recipients = set()
    if deleting and pair:
        closure_recipients = set(db.scalars(select(GroupMember.user_id).join(Group, Group.id == GroupMember.group_id)
            .where(or_(Group.first_pair == pair.id, Group.second_pair == pair.id), Group.status.in_(LIVE_GROUP),
                   GroupMember.user_id != user_id, GroupMember.muted.is_(False), GroupMember.archived.is_(False))))
    affected = dissolve(db, pair, now) if pair else set()
    invitations = list(db.scalars(select(PairInvitation).where(
        or_(PairInvitation.sender_id == user_id, PairInvitation.recipient_id == user_id),
        PairInvitation.status == "pending",
    )))
    for row in invitations:
        close_invitation(row, "closed")
        delete_notices(db, DoubleDateNotice.invitation_id == row.id)
        affected |= {row.sender_id, row.recipient_id} - {None}
    if deleting:
        # Remove notices before account cascades erase the reference rows.
        group_ids = select(GroupMember.group_id).where(GroupMember.user_id == user_id)
        pair_ids = select(Pair.id).where(pair_has(user_id))
        invite_ids = select(PairInvitation.id).where(or_(
            PairInvitation.sender_id == user_id, PairInvitation.recipient_id == user_id,
        ))
        delete_notices(db, or_(DoubleDateNotice.group_id.in_(group_ids), DoubleDateNotice.pair_id.in_(pair_ids),
                               DoubleDateNotice.invitation_id.in_(invite_ids)))
        # The group rows cascade away with the account. Retain only a generic closure signal.
        for uid in closure_recipients:
            if eligible(db.get(User, uid)):
                notice(db, uid, "A Double Date connection closed", f"closed-account:{fresh_id()}")
    return affected


def hide_account(db: Session, user_id: int, now: datetime) -> set[int]:
    pair = own_pair(db, user_id)
    if not pair:
        return set()
    pair.paused = True
    clear_pair_interests(db, pair.id)
    return close_groups(db, or_(Group.first_pair == pair.id, Group.second_pair == pair.id), now) | set(members(pair))


def invalidate_pair_reviews(db: Session, user_id: int, now: datetime) -> set[int]:
    pair = own_pair(db, user_id)
    if not pair:
        return set()
    clear_pair_interests(db, pair.id)
    return close_groups(db, or_(Group.first_pair == pair.id, Group.second_pair == pair.id), now,
                        pending_only=True) | set(members(pair))


def block_pair(db: Session, first: int, second: int, now: datetime) -> set[int]:
    pair = own_pair(db, first)
    if pair and second in members(pair):
        return dissolve(db, pair, now)
    first_groups = select(GroupMember.group_id).where(GroupMember.user_id == first)
    second_groups = select(GroupMember.group_id).where(GroupMember.user_id == second)
    return close_groups(db, and_(Group.id.in_(first_groups), Group.id.in_(second_groups)), now)


def notice(db: Session, user_id: int, title: str, dedupe: str, *, group: str | None = None,
           pair: str | None = None, invitation: str | None = None, message: int | None = None) -> bool:
    if group:
        seat = db.get(GroupMember, (group, user_id))
        if not seat or seat.muted or seat.archived:
            return False
    if db.scalar(select(exists().where(DoubleDateNotice.user_id == user_id, DoubleDateNotice.dedupe == dedupe))):
        return False
    link = f"/double-dates?tab=groups&room={group}" if group and not dedupe.startswith("closed:") else "/double-dates"
    row = add_notification(db, Notification(
        user_id=user_id, type="double_date", title=title,
        body="Open Double Dates to see the update.", link=link,
    ))
    if not row:
        return False
    db.flush()
    db.add(DoubleDateNotice(
        notification_id=row.id, user_id=user_id, group_id=group, pair_id=pair, invitation_id=invitation,
        message_id=message, dedupe=dedupe,
    ))
    db.flush()
    return True


async def signals(users, *, revoke: bool = False) -> None:
    for uid in set(users) - {None}:
        await ws_manager.send_to_user(uid, "double_dates_access_changed" if revoke else "double_dates_changed", {})
        await ws_manager.send_to_user(uid, "notification", {})


def allowed_notices(db: Session, user: User, ids: list[int], now: datetime) -> set[int]:
    from app.services.features import availability
    if not eligible(user) or not ids or not preferences(user.profile)["double_date"]:
        return set()
    rows = list(db.scalars(select(DoubleDateNotice).where(
        DoubleDateNotice.user_id == user.id, DoubleDateNotice.notification_id.in_(ids),
    )))
    rooms = {}
    pairs = {}
    interests = {}
    allowed = set()
    flags = availability(db, user.campus_id)
    for row in rows:
        if (row.dedupe.startswith("vibe:") and not flags["games"]
                or row.dedupe.startswith("plan:") and not flags["date_planning"]):
            continue
        if row.message_id and db.get(GroupHide, (row.message_id, user.id)):
            continue
        if row.group_id:
            if row.group_id not in rooms:
                group = db.get(Group, row.group_id)
                seat = db.get(GroupMember, (row.group_id, user.id))
                ok = bool(group and seat and not seat.muted and not seat.archived)
                if ok and group.status != "closed":
                    try:
                        group_view(db, group.id, user, now, active=False)
                    except HTTPException:
                        ok = False
                rooms[row.group_id] = ok
            if not rooms[row.group_id]:
                continue
        elif row.pair_id:
            if row.pair_id not in pairs:
                pair = db.get(Pair, row.pair_id)
                pairs[row.pair_id] = bool(pair and user.id in members(pair)
                    and pair_ready(roster(db, set(members(pair))), pair))
            if not pairs[row.pair_id]:
                continue
            if row.dedupe.startswith(("incoming:", "interest:")):
                label, source, target = row.dedupe.split(":")
                key = (source, target, label)
                if key not in interests:
                    decision = db.get(PairInterest, (source, target))
                    a, b = db.get(Pair, source), db.get(Pair, target)
                    interests[key] = bool(decision and decision.status == ("complete" if label == "incoming" else "proposed")
                        and aware(decision.expires_at) > now and a and b
                        and (a.published, b.published) == (decision.sender_version, decision.target_version)
                        and pairs_allowed(roster(db, set(members(a) + members(b)), include_reports=True), a, b))
                if not interests[key]:
                    continue
        elif row.invitation_id:
            invite = db.get(PairInvitation, row.invitation_id)
            if not invite or invite.status != "pending" or now >= aware(invite.expires_at):
                continue
            if invite.recipient_id is None or not friends_allowed(
                    roster(db, {invite.sender_id, invite.recipient_id}, include_reports=True), invite.sender_id, invite.recipient_id):
                continue
        elif not row.dedupe.startswith("closed-account:"):
            continue
        allowed.add(row.notification_id)
    return allowed


def purge_double_dates(db: Session, now: datetime) -> tuple[dict, set[int]]:
    cutoff = now - timedelta(days=settings.DOUBLE_DATE_RETENTION_DAYS)
    invitations = select(PairInvitation.id).where(PairInvitation.expires_at <= now)
    delete_notices(db, DoubleDateNotice.invitation_id.in_(invitations))
    expired_invites = db.execute(delete(PairInvitation).where(PairInvitation.expires_at <= now)).rowcount
    changed = close_groups(db, Group.expires_at <= now, now, pending_only=True)
    groups = select(Group.id).where(Group.closed_at < cutoff)
    delete_notices(db, DoubleDateNotice.group_id.in_(groups))
    old_notices = select(Notification.id).where(Notification.type == "double_date", Notification.created_at < cutoff)
    db.execute(delete(Notification).where(Notification.id.in_(old_notices)))
    expired_groups = db.execute(delete(Group).where(Group.closed_at < cutoff)).rowcount
    expired_pairs = db.execute(delete(Pair).where(Pair.closed_at < cutoff)).rowcount
    expired_interest = db.execute(delete(PairInterest).where(PairInterest.expires_at <= now)).rowcount
    expired_voice = db.execute(delete(GroupVoice).where(GroupVoice.expires_at <= now)).rowcount
    expired_vibes = list(db.scalars(select(GroupVibe).where(GroupVibe.expires_at <= now, GroupVibe.status == "open")))
    for vibe in expired_vibes:
        changed.update(db.scalars(select(GroupMember.user_id).where(GroupMember.group_id == vibe.group_id)))
        db.delete(vibe)
    old_messages = select(GroupMessage.id).where(GroupMessage.created_at < cutoff)
    delete_notices(db, DoubleDateNotice.message_id.in_(old_messages))
    messages = db.execute(delete(GroupMessage).where(GroupMessage.created_at < cutoff)).rowcount
    db.execute(delete(GroupVibe).where(GroupVibe.created_at < cutoff))
    db.execute(delete(DatePlan).where(DatePlan.created_at < cutoff))
    revisions = or_(
        exists().where(Pair.id == PairRevision.pair_id, Pair.published == PairRevision.version),
        exists().where(Pair.id == PairRevision.pair_id, Pair.draft == PairRevision.version),
    )
    db.execute(delete(PairRevision).where(PairRevision.created_at < cutoff, ~revisions))
    db.execute(delete(PairPhoto).where(PairPhoto.created_at < now - timedelta(days=1), ~exists().where(
        PairRevision.photo_id == PairPhoto.id,
    )))
    return {
        "dd_invitations": expired_invites, "dd_groups": expired_groups, "dd_pairs": expired_pairs,
        "dd_interests": expired_interest, "dd_messages": messages, "dd_voice": expired_voice,
    }, changed


def export_double_dates(db: Session, user_id: int) -> dict:
    pair = own_pair(db, user_id)
    own_pair_data = None
    if pair and pair_ready(roster(db, set(members(pair))), pair):
        own_pair_data = {"published": revision_out(db.get(PairRevision, (pair.id, pair.published))) if pair.published else None,
                         "draft": revision_out(db.get(PairRevision, (pair.id, pair.draft))) if pair.draft else None}
    own_confirmations = list(db.scalars(select(GroupMember.group_id).where(
        GroupMember.user_id == user_id, GroupMember.confirmed.is_(True),
    ).limit(50)))
    messages = list(db.scalars(select(GroupMessage).where(
        GroupMessage.sender_id == user_id, GroupMessage.withdrawn_at.is_(None),
        ~exists().where(GroupHide.user_id == user_id, GroupHide.message_id == GroupMessage.id),
    ).order_by(GroupMessage.id.desc()).limit(100)))
    # The export is owner-scoped even while a round or a plan is sealed.
    from app.models.double_dates import InterestApproval, PairBookmark, PlanApproval, PlanPreference, VibeAnswer
    invites = db.scalars(select(PairInvitation).where(
        or_(PairInvitation.sender_id == user_id, PairInvitation.recipient_id == user_id),
    ).order_by(PairInvitation.expires_at.desc()).limit(50))
    seats = db.execute(select(GroupMember, Group.status).join(Group, Group.id == GroupMember.group_id).where(
        GroupMember.user_id == user_id,
    ).order_by(Group.expires_at.desc()).limit(50))
    voices = {row.message_id: row.duration_ms for row in db.scalars(select(GroupVoice).where(
        GroupVoice.message_id.in_([row.id for row in messages if row.kind == "voice"]),
        GroupVoice.expires_at > utcnow(),
    ))}
    return {"pair": own_pair_data, "own_confirmations": own_confirmations,
            "invitations": [{"id": row.id, "sent_by_me": row.sender_id == user_id,
                             "status": row.status, "expires_at": aware(row.expires_at)} for row in invites],
            "group_settings": [{"group": row.group_id, "status": status, "muted": row.muted, "archived": row.archived}
                               for row, status in seats],
            "bookmarks": [{"pair": row.pair_id, "action": row.action} for row in db.scalars(
                select(PairBookmark).where(PairBookmark.user_id == user_id).limit(300))],
            "sent": [{"group": row.group_id, "kind": row.kind, "content": row.content,
                      "created_at": aware(row.created_at), "duration_ms": voices.get(row.id),
                      "voice_download": f"/uploads/double-dates/voice/{row.group_id}/{row.id}"
                      if row.id in voices else None} for row in messages],
            "interest_approvals": [r.target_pair for r in db.scalars(select(InterestApproval).where(
                InterestApproval.user_id == user_id).limit(100))],
            "vibe_answers": [{"round": r.vibe_id, "choices": r.choices} for r in db.scalars(
                select(VibeAnswer).where(VibeAnswer.user_id == user_id).limit(50))],
            "plan_preferences": [{"plan": r.plan_id, "choices": r.choices} for r in db.scalars(
                select(PlanPreference).where(PlanPreference.user_id == user_id).limit(50))],
            "plan_approvals": [{"plan": r.plan_id, "revision": r.version} for r in db.scalars(
                select(PlanApproval).where(PlanApproval.user_id == user_id).limit(50))]}
