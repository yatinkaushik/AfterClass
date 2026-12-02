from datetime import timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import case, delete, exists, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.matching.preferences import normalize
from app.models import User
from app.models.chat import ChatReportEvidence
from app.models.double_dates import (
    DoubleDateMediaReport, DoubleDateNotice, Group, GroupHide, GroupMember, GroupMessage, InterestApproval, Pair, PairApproval, PairBookmark,
    PairInterest, PairInvitation, PairPhoto, PairRevision, PairSeat,
)
from app.schemas import ReportDetails
from app.security.deps import get_current_verified_user
from app.security.rate_limit import check_rate_limit
from app.services.chat import aware, chat_write, utcnow
from app.services.double_dates import (
    INTEREST_LIFETIME, INVITE_CODE, OPAQUE, clean_text, clear_pair_interests, close_groups,
    close_invitation, conflict, delete_notices, discovery_pair, dissolve, eligible, friends_allowed, fresh_id,
    group_view, invite_digest, members, new_code, notice, own_pair, pair_card, pair_ready, pairs_allowed,
    require_pair, require_user, revision_out, room_out, roster, signals, unavailable,
)
from app.models import Report

router = APIRouter(prefix="/double-dates", tags=["Double Dates"])
Verified = Annotated[User, Depends(get_current_verified_user)]
Db = Annotated[Session, Depends(get_db)]

ACTIVITIES = ("Coffee", "Campus festival", "Badminton", "Movie", "Board games", "Picnic", "Live music",
              "Dessert", "Trivia night", "Bowling", "Campus walk", "Art workshop")
BUDGETS = ("Free", "Under ₹200", "₹200–500", "₹500–1,000", "Flexible")
WINDOWS = ("After classes", "Evenings", "Weekends", "Flexible")
PAIR_PROMPTS = {
    "ideal": "Our ideal double date is…", "chaotic": "The chaotic one of us is…",
    "talk": "We could spend hours talking about…", "friendship": "Our friendship in three words…",
    "weekend": "Our perfect weekend looks like…", "challenge": "Challenge us to a game of…",
}
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
Positive = Annotated[int, Field(strict=True, gt=0, le=2**31 - 1)]


class RequestBody(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Claim(RequestBody):
    code: str = Field(max_length=80)


class PairDraft(RequestBody):
    name: str = Field(min_length=2, max_length=60)
    intro: str = Field(min_length=5, max_length=320)
    interests: list[Short] = Field(default_factory=list, max_length=8)
    activities: list[Short] = Field(default_factory=list, max_length=5)
    budget: str = Field(default="Flexible", max_length=32)
    availability: list[Short] = Field(default_factory=list, max_length=4)
    date_preference: str = Field(default="", max_length=100)
    prompts: dict[str, Annotated[str, StringConstraints(max_length=160)]] = Field(default_factory=dict, max_length=3)
    photo_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    base_version: Positive | None = None


class Visibility(RequestBody):
    paused: bool = Field(strict=True)


class Version(RequestBody):
    version: Positive


class Interest(RequestBody):
    action: Literal["propose", "approve", "decline", "withdraw"]
    own_version: Positive
    target_version: Positive


class Bookmark(RequestBody):
    action: Literal["save", "pass", "clear"]


class Consent(RequestBody):
    action: Literal["confirm", "withdraw", "decline"]
    revision: str = Field(pattern=r"^[0-9]{1,10}:[0-9]{1,10}$")


def read_scope(db: Session) -> None:
    if db.get_bind().dialect.name == "sqlite":
        db.connection().exec_driver_sql("BEGIN")
        db.expire_all()


def invite_active(row: PairInvitation, now) -> bool:
    return row.status == "pending" and aware(row.expires_at) > now


def invite_out(row: PairInvitation, recipient: int) -> dict:
    return {"id": row.id, "incoming": row.recipient_id == recipient,
            "claimed": row.recipient_id is not None, "expires_at": aware(row.expires_at)}


def own_pair_out(db: Session, pair: Pair, user: User) -> dict:
    people = roster(db, set(members(pair)))
    published = db.get(PairRevision, (pair.id, pair.published)) if pair.published else None
    draft = db.get(PairRevision, (pair.id, pair.draft)) if pair.draft else None
    return {
        "id": pair.id, "paused": pair.paused, "published": revision_out(published), "draft": revision_out(draft),
        "members": [{"id": uid, "name": people.users[uid].profile.display_name,
                     "avatar": bool(people.users[uid].profile.photos_json)} for uid in members(pair)],
        "approved_by_you": bool(draft and db.get(PairApproval, (pair.id, draft.version, user.id))),
    }


def available_group_cards(db: Session, user: User, now) -> list:
    groups = db.scalars(select(Group).join(GroupMember, GroupMember.group_id == Group.id).where(
        GroupMember.user_id == user.id,
    ).order_by(case((Group.status == "pending", 0), (Group.status == "active", 1), else_=2),
               Group.expires_at.desc()).limit(24)).all()
    result = []
    for group in groups:
        if group.status == "closed":
            result.append({"id": group.id, "status": "closed"})
            continue
        try:
            room = group_view(db, group.id, user, now, active=False)
        except HTTPException:
            continue
        current = room_out(db, room, user.id)
        if group.status == "active":
            current["unread"] = bool(db.scalar(select(GroupMessage.id).where(
                GroupMessage.group_id == group.id, GroupMessage.sender_id != user.id,
                GroupMessage.id > room.seats[user.id].read_through, GroupMessage.withdrawn_at.is_(None),
                ~exists().where(GroupHide.message_id == GroupMessage.id, GroupHide.user_id == user.id),
            ).limit(1)))
        result.append(current)
    return result


def current_interest(row: PairInterest | None, first: Pair, second: Pair, now) -> bool:
    return bool(row and row.sender_version == first.published and row.target_version == second.published
                and aware(row.expires_at) > now)


def visible_interests(db: Session, user: User, pair: Pair, now) -> list[dict]:
    rows = db.scalars(select(PairInterest).where(
        or_(PairInterest.sender_pair == pair.id,
            (PairInterest.target_pair == pair.id) & (PairInterest.status == "complete")),
        PairInterest.expires_at > now, PairInterest.status.in_(("proposed", "complete")),
    ).order_by(PairInterest.expires_at.desc()).limit(24)).all()
    other_ids = {row.target_pair if row.sender_pair == pair.id else row.sender_pair for row in rows}
    pairs = {row.id: row for row in db.scalars(select(Pair).where(Pair.id.in_(other_ids)))}
    people = roster(db, set(members(pair)).union(*(members(p) for p in pairs.values())), include_reports=True)
    approved = {(a.sender_pair, a.target_pair) for a in db.scalars(select(InterestApproval).where(
        InterestApproval.user_id == user.id, InterestApproval.sender_pair == pair.id,
    ).limit(64))}
    published = {(r.pair_id, r.version): r for r in db.scalars(select(PairRevision).join(
        Pair, (Pair.id == PairRevision.pair_id) & (Pair.published == PairRevision.version),
    ).where(Pair.id.in_(other_ids)))}
    items = []
    for row in rows:
        outgoing = row.sender_pair == pair.id
        other = pairs.get(row.target_pair if outgoing else row.sender_pair)
        if not other or not pairs_allowed(people, pair, other):
            continue
        first, second = (pair, other) if outgoing else (other, pair)
        revision = published.get((other.id, other.published))
        if revision and current_interest(row, first, second, now):
            items.append({"pair": pair_card(other, revision, people), "outgoing": outgoing, "status": row.status,
                          "approved_by_you": outgoing and (row.sender_pair, row.target_pair) in approved})
    return items


@router.get("")
def hub(user: Verified, db: Db):
    read_scope(db)
    pair = own_pair(db, user.id)
    options = {"activities": ACTIVITIES, "budgets": BUDGETS, "windows": WINDOWS, "prompts": PAIR_PROMPTS}
    if not eligible(user):
        return {"me": user.id, "pair": None, "invitations": [], "interests": [], "groups": [], "options": options,
                "restricted": True, "can_dissolve": pair is not None}
    now = utcnow()
    can_dissolve = pair is not None
    if pair and not pair_ready(roster(db, set(members(pair))), pair):
        pair = None
    invitations = db.scalars(select(PairInvitation).where(
        or_(PairInvitation.sender_id == user.id, PairInvitation.recipient_id == user.id),
        PairInvitation.status == "pending", PairInvitation.expires_at > now,
    ).order_by(PairInvitation.expires_at.desc()).limit(15)).all()
    peer_ids = {uid for row in invitations for uid in (row.sender_id, row.recipient_id) if uid is not None}
    people = roster(db, peer_ids, include_reports=True)
    return {
        "me": user.id, "pair": own_pair_out(db, pair, user) if pair else None,
        "restricted": can_dissolve and pair is None, "can_dissolve": can_dissolve,
        "invitations": [invite_out(row, user.id) for row in invitations if not pair and
                        (row.recipient_id is None or friends_allowed(people, row.sender_id, row.recipient_id))],
        "interests": visible_interests(db, user, pair, now) if pair and pair.published and not pair.paused else [],
        "groups": available_group_cards(db, user, now),
        "options": options,
    }


@router.post("/invitations", status_code=201)
def create_invitation(user: Verified, db: Db):
    chat_write(db)
    require_user(user)
    now = utcnow()
    if own_pair(db, user.id):
        raise conflict("You already have an active pair.")
    current = db.scalar(select(PairInvitation).where(PairInvitation.open_sender == user.id))
    if current and invite_active(current, now):
        raise conflict("Withdraw the current invitation before creating another.")
    if current:
        close_invitation(current, "expired")
        db.flush()
    check_rate_limit(db, f"dd-invite:{user.id}", settings.DOUBLE_DATE_INVITES_PER_HOUR, 3600, commit=False)
    code = new_code()
    row = PairInvitation(id=fresh_id(), sender_id=user.id, open_sender=user.id, status="pending",
                         digest=invite_digest(code), expires_at=now + timedelta(hours=settings.DOUBLE_DATE_INVITE_HOURS))
    db.add(row)
    db.commit()
    return {**invite_out(row, user.id), "code": code}


@router.post("/invitations/claim")
async def claim(payload: Claim, user: Verified, db: Db):
    chat_write(db)
    require_user(user)
    check_rate_limit(db, f"dd-code:{user.id}", 12, 600)
    # Charge invalid lookups too. Reacquire the write reservation before reading the code.
    chat_write(db)
    code = payload.code.strip()
    row = db.scalar(select(PairInvitation).where(PairInvitation.digest == invite_digest(code))) if INVITE_CODE.fullmatch(code) else None
    if not row or not invite_active(row, utcnow()) or row.recipient_id not in (None, user.id):
        raise unavailable()
    people = roster(db, {user.id, row.sender_id}, include_reports=True)
    if not friends_allowed(people, user.id, row.sender_id) or own_pair(db, user.id) or own_pair(db, row.sender_id):
        raise unavailable()
    if row.recipient_id is None:
        row.recipient_id = user.id
        notice(db, user.id, "Double Date pair invitation", f"invite:{row.id}", invitation=row.id)
        db.commit()
        await signals((row.sender_id, user.id))
    return invite_out(row, user.id)


@router.post("/invitations/{invitation_id}/{action}")
async def respond(invitation_id: str, action: Literal["accept", "decline", "withdraw"], user: Verified, db: Db):
    chat_write(db)
    require_user(user)
    row = db.get(PairInvitation, invitation_id) if OPAQUE.fullmatch(invitation_id) else None
    if not row or not invite_active(row, utcnow()):
        raise unavailable()
    if (action == "withdraw" and row.sender_id != user.id
            or action != "withdraw" and row.recipient_id != user.id):
        raise unavailable()
    counterpart = row.sender_id if user.id == row.recipient_id else row.recipient_id
    result = {"status": action}
    if action == "accept":
        people = roster(db, {user.id, row.sender_id}, include_reports=True)
        if not friends_allowed(people, user.id, row.sender_id) or own_pair(db, user.id) or own_pair(db, row.sender_id):
            raise unavailable()
        first, second = sorted((user.id, row.sender_id))
        pair = Pair(id=fresh_id(), campus_id=user.campus_id, first_id=first, second_id=second)
        db.add(pair)
        db.flush()
        db.add_all([PairSeat(user_id=uid, pair_id=pair.id) for uid in (first, second)])
        notice(db, row.sender_id, "Your friend accepted the pair invitation", f"paired:{pair.id}", pair=pair.id)
        result = {"status": "accepted", "pair_id": pair.id}
    close_invitation(row, {"accept": "accepted", "decline": "declined", "withdraw": "withdrawn"}[action])
    delete_notices(db, DoubleDateNotice.invitation_id == row.id)
    db.commit()
    await signals((user.id, counterpart), revoke=action != "accept")
    return result


def save_revision(db: Session, pair: Pair, content: dict, photo_id: str | None) -> PairRevision:
    number = (db.scalar(select(func.max(PairRevision.version)).where(PairRevision.pair_id == pair.id)) or 0) + 1
    row = PairRevision(pair_id=pair.id, version=number, content=content, photo_id=photo_id, created_at=utcnow())
    db.add(row)
    pair.draft = number
    return row


@router.put("/pair/profile")
async def edit_profile(payload: PairDraft, user: Verified, db: Db):
    chat_write(db)
    pair = require_pair(db, user)
    if payload.base_version != (pair.draft or pair.published):
        raise conflict()
    check_rate_limit(db, f"dd-revisions:{user.id}", 12, 3600, commit=False)
    if (set(payload.activities) - set(ACTIVITIES) or payload.budget not in BUDGETS
            or set(payload.availability) - set(WINDOWS) or set(payload.prompts) - set(PAIR_PROMPTS)):
        raise HTTPException(422, "Choose supported activities, prompts, budgets and availability.")
    photo = db.get(PairPhoto, payload.photo_id) if payload.photo_id else None
    if payload.photo_id and (not photo or photo.pair_id != pair.id):
        raise unavailable()
    content = payload.model_dump(exclude={"photo_id", "base_version"})
    for key in ("name", "intro", "date_preference"):
        content[key] = clean_text(content[key], public_plan=True)
    if len(content["name"]) < 2 or len(content["intro"]) < 5:
        raise HTTPException(422, "Add a name and a short introduction.")
    content["interests"] = list(dict.fromkeys(clean_text(value, public_plan=True) for value in payload.interests))
    content["prompts"] = {key: clean_text(value, public_plan=True) for key, value in payload.prompts.items() if value.strip()}
    for key in ("activities", "availability"):
        content[key] = list(dict.fromkeys(content[key]))
    previous = db.get(PairRevision, (pair.id, pair.draft or pair.published)) if pair.draft or pair.published else None
    if previous and previous.content == content and previous.photo_id == payload.photo_id:
        raise conflict("This revision already has those details.")
    row = save_revision(db, pair, content, payload.photo_id)
    delete_notices(db, (DoubleDateNotice.pair_id == pair.id) & DoubleDateNotice.dedupe.like("profile:%"))
    for uid in members(pair):
        if uid != user.id:
            notice(db, uid, "Review your shared pair profile", f"profile:{pair.id}:{row.version}", pair=pair.id)
    db.commit()
    await signals(members(pair), revoke=True)
    return {"version": row.version}


@router.post("/pair/profile/approve")
async def approve_profile(payload: Version, user: Verified, db: Db):
    chat_write(db)
    pair = require_pair(db, user)
    if pair.draft != payload.version:
        if pair.draft is None and pair.published == payload.version:
            return {"published": True}
        raise conflict()
    db.merge(PairApproval(pair_id=pair.id, version=payload.version, user_id=user.id))
    db.flush()
    approvals = set(db.scalars(select(PairApproval.user_id).where(
        PairApproval.pair_id == pair.id, PairApproval.version == payload.version,
    )))
    published = approvals == set(members(pair))
    changed = set(members(pair))
    if published:
        pair.published, pair.draft = payload.version, None
        changed |= close_groups(db, or_(Group.first_pair == pair.id, Group.second_pair == pair.id), utcnow(), pending_only=True)
        clear_pair_interests(db, pair.id)
    db.commit()
    await signals(changed, revoke=published)
    return {"published": published}


@router.patch("/pair/visibility")
async def visibility(payload: Visibility, user: Verified, db: Db):
    chat_write(db)
    pair = require_pair(db, user)
    pair.paused = payload.paused
    changed = set(members(pair))
    if payload.paused:
        now = utcnow()
        changed |= close_groups(db, or_(Group.first_pair == pair.id, Group.second_pair == pair.id), now, pending_only=True)
        clear_pair_interests(db, pair.id)
    db.commit()
    await signals(changed, revoke=True)
    return {"paused": payload.paused}


@router.delete("/pair", status_code=204)
async def leave_pair(user: Verified, db: Db):
    chat_write(db)
    pair = own_pair(db, user.id)
    if not pair or pair.closed_at or user.id not in members(pair):
        raise unavailable()
    changed = dissolve(db, pair, utcnow())
    db.commit()
    await signals(changed, revoke=True)


@router.get("/discover")
def discover(user: Verified, db: Db, after: str | None = Query(None, pattern=r"^[a-f0-9]{32}$"),
             saved: bool = False):
    read_scope(db)
    pair = require_pair(db, user)
    if pair.paused or not pair.published:
        raise conflict("Publish and resume your pair to discover other pairs.")
    bookmark = select(PairBookmark.pair_id).where(PairBookmark.user_id == user.id)
    live = or_(Group.status == "active", (Group.status == "pending") & (Group.expires_at > utcnow()))
    existing = select(Group.second_pair).where(Group.first_pair == pair.id, live).union(
        select(Group.first_pair).where(Group.second_pair == pair.id, live),
    )
    query = select(Pair, PairRevision).join(PairRevision,
        (PairRevision.pair_id == Pair.id) & (PairRevision.version == Pair.published)
    ).where(Pair.campus_id == pair.campus_id, Pair.id != pair.id, Pair.paused.is_(False), Pair.closed_at.is_(None))
    if saved:
        query = query.where(Pair.id.in_(bookmark.where(PairBookmark.action == "save")))
    else:
        query = query.where(Pair.id.not_in(bookmark.where(PairBookmark.action == "pass")), Pair.id.not_in(existing))
    if after:
        query = query.where(Pair.id > after)
    rows = db.execute(query.order_by(Pair.id).limit(25)).all()
    roster_ids = set(members(pair)).union(*(members(candidate) for candidate, _ in rows))
    people = roster(db, roster_ids, include_reports=True)
    own = db.get(PairRevision, (pair.id, pair.published))
    entries = []
    saved_ids = set(db.scalars(bookmark.where(PairBookmark.action == "save", PairBookmark.pair_id.in_([row[0].id for row in rows]))))
    for candidate, revision in rows[:24]:
        if not pairs_allowed(people, pair, candidate):
            continue
        card = pair_card(candidate, revision, people)
        interests = normalize(own.content["interests"])
        shared = [value for value in card["interests"] if value.casefold() in interests]
        overlap = normalize(own.content["activities"]) & normalize(card["activities"])
        entries.append((len(shared) * 2 + len(overlap), {**card, "shared": shared, "saved": candidate.id in saved_ids}))
    entries.sort(key=lambda row: (-row[0], row[1]["id"]))
    return {"items": [item for _, item in entries], "next": rows[23][0].id if len(rows) > 24 else None}


@router.get("/pairs/{target}")
def view_pair(target: str, user: Verified, db: Db):
    read_scope(db)
    first = require_pair(db, user)
    pair, people = discovery_pair(db, first, target)
    return pair_card(pair, db.get(PairRevision, (pair.id, pair.published)), people)


@router.put("/pairs/{target}/bookmark", status_code=204)
def bookmark(target: str, payload: Bookmark, user: Verified, db: Db):
    chat_write(db)
    first = require_pair(db, user)
    pair, _ = discovery_pair(db, first, target)
    check_rate_limit(db, f"dd-bookmark:{user.id}", 60, commit=False)
    row = db.get(PairBookmark, (user.id, pair.id))
    if payload.action == "clear":
        if row:
            db.delete(row)
    else:
        if not row and db.query(PairBookmark).filter_by(user_id=user.id).limit(300).count() >= 300:
            raise conflict("Remove an existing save or pass before adding another.")
        db.merge(PairBookmark(user_id=user.id, pair_id=pair.id, action=payload.action))
    db.commit()


def reciprocal_group(db: Session, first: Pair, second: Pair, now) -> Group:
    if second.id < first.id:
        first, second = second, first
    key = first.id + ":" + second.id
    prior = db.scalar(select(Group).where(Group.live_key == key))
    if prior and prior.status == "pending" and aware(prior.expires_at) <= now:
        close_groups(db, Group.id == prior.id, now, pending_only=True)
        db.flush()
        prior = None
    if prior:
        return prior
    for pair in (first, second):
        live = db.query(Group).filter(
            or_(Group.first_pair == pair.id, Group.second_pair == pair.id),
            or_(Group.status == "active", (Group.status == "pending") & (Group.expires_at > now)),
        ).limit(settings.DOUBLE_DATE_MAX_GROUPS).count()
        if live >= settings.DOUBLE_DATE_MAX_GROUPS:
            raise conflict("One pair has reached its group limit. Try again after a group closes.")
    group = Group(id=fresh_id(), live_key=key, first_pair=first.id, second_pair=second.id,
                  first_version=first.published, second_version=second.published, status="pending",
                  expires_at=now + timedelta(hours=settings.DOUBLE_DATE_CONFIRM_HOURS))
    db.add(group)
    db.flush()
    db.add_all(GroupMember(group_id=group.id, user_id=uid) for uid in members(first) + members(second))
    db.flush()
    for uid in members(first) + members(second):
        notice(db, uid, "Mutual pair interest. Review the Double Date", f"review:{group.id}", group=group.id)
    return group


@router.post("/pairs/{target}/interest")
async def interest(target: str, payload: Interest, user: Verified, db: Db):
    chat_write(db)
    own = require_pair(db, user)
    other, _ = discovery_pair(db, own, target)
    if (own.published, other.published) != (payload.own_version, payload.target_version):
        raise conflict()
    now = utcnow()
    row = db.get(PairInterest, (own.id, other.id))
    if row and not current_interest(row, own, other, now):
        db.delete(row)
        db.flush()
        row = None
    group_key = ":".join(sorted((own.id, other.id)))
    live = db.scalar(select(Group).where(Group.live_key == group_key))
    if live and (live.status == "active" or aware(live.expires_at) > now):
        # Just like the group screen, this response is scoped to the caller’s live membership.
        return {"status": "group", "group_id": group_view(db, live.id, user, now, active=False).group.id}
    if not row and payload.action != "propose":
        raise conflict("There is no current pair interest to review.")
    if row and row.status == "closed":
        raise conflict("This interest has closed.")
    neutral = set(members(own))
    changed = set(neutral)
    check_rate_limit(db, f"dd-interest:{user.id}", 20, 3600, commit=False)
    if payload.action in ("withdraw", "decline"):
        if payload.action == "withdraw" and not db.get(InterestApproval, (own.id, other.id, user.id)):
            raise conflict("You have no approval to withdraw.")
        shared_interest = row.status == "complete"
        row.status = "closed"
        row.expires_at = now + timedelta(hours=24)
        db.execute(delete(InterestApproval).where(InterestApproval.sender_pair == own.id, InterestApproval.target_pair == other.id))
        delete_notices(db, DoubleDateNotice.dedupe.in_([f"interest:{own.id}:{other.id}", f"incoming:{own.id}:{other.id}"]))
        db.commit()
        # Refresh an authorized incoming card without revealing the actor or decision.
        await signals(changed | (set(members(other)) if shared_interest else set()), revoke=True)
        return {"status": "closed"}
    if row is None:
        row = PairInterest(sender_pair=own.id, target_pair=other.id, sender_version=own.published,
                           target_version=other.published, status="proposed", expires_at=now + INTEREST_LIFETIME)
        db.add(row)
        db.flush()
    was_complete = row.status == "complete"
    db.merge(InterestApproval(sender_pair=own.id, target_pair=other.id, user_id=user.id))
    db.flush()
    votes = set(db.scalars(select(InterestApproval.user_id).where(
        InterestApproval.sender_pair == own.id, InterestApproval.target_pair == other.id,
    )))
    result = {"status": row.status}
    if votes == neutral:
        row.status = "complete"
        result = {"status": "complete"}
        inbound = db.get(PairInterest, (other.id, own.id))
        if inbound and inbound.status == "complete" and current_interest(inbound, other, own, now):
            group = reciprocal_group(db, own, other, now)
            result = {"status": "group", "group_id": group.id}
            for related in (row, inbound):
                delete_notices(db, DoubleDateNotice.dedupe.in_([
                    f"interest:{related.sender_pair}:{related.target_pair}", f"incoming:{related.sender_pair}:{related.target_pair}",
                ]))
                db.delete(related)
        elif not was_complete:
            for uid in members(other):
                notice(db, uid, "A pair has expressed interest", f"incoming:{own.id}:{other.id}", pair=other.id)
        changed.update(members(other))
    else:
        for uid in neutral - votes:
            notice(db, uid, "Review a pair interest", f"interest:{own.id}:{other.id}", pair=own.id)
    db.commit()
    await signals(changed)
    return result


@router.get("/groups/{group_id}")
def group_detail(group_id: str, user: Verified, db: Db):
    read_scope(db)
    return room_out(db, group_view(db, group_id, user, utcnow(), active=False), user.id)


@router.post("/groups/{group_id}/consent")
async def confirm(group_id: str, payload: Consent, user: Verified, db: Db):
    chat_write(db)
    now = utcnow()
    room = group_view(db, group_id, user, now, active=False)
    group = room.group
    if payload.revision != f"{group.first_version}:{group.second_version}":
        raise conflict()
    if group.status != "pending":
        if payload.action == "confirm":
            return {"status": "active"}
        raise conflict("This group has already formed. You can leave it at any time.")
    if payload.action == "decline":
        changed = close_groups(db, Group.id == group.id, now)
        db.commit()
        await signals(changed, revoke=True)
        return {"status": "closed"}
    seat = room.seats[user.id]
    seat.confirmed = payload.action == "confirm"
    if all(seat.confirmed for seat in room.seats.values()):
        group.status = "active"
        delete_notices(db, DoubleDateNotice.group_id == group.id)
        for uid in room.seats:
            notice(db, uid, "Your Double Date is confirmed", f"matched:{group.id}", group=group.id)
        changed = set(room.seats)
    else:
        changed = {user.id}
    db.commit()
    await signals(changed)
    return {"status": group.status}


@router.delete("/groups/{group_id}", status_code=204)
async def leave_group(group_id: str, user: Verified, db: Db):
    chat_write(db)
    room = group_view(db, group_id, user, utcnow())
    changed = close_groups(db, Group.id == room.group.id, utcnow())
    db.commit()
    await signals(changed, revoke=True)


@router.post("/pairs/{target}/report", status_code=204)
def report_pair(target: str, payload: ReportDetails, user: Verified, db: Db):
    submit_pair_report(target, None, payload, user, db)


@router.post("/pairs/{target}/people/{uid}/report", status_code=204)
def report_pair_member(target: str, uid: int, payload: ReportDetails, user: Verified, db: Db):
    submit_pair_report(target, uid, payload, user, db)


def submit_pair_report(target: str, uid: int | None, payload: ReportDetails, user: Verified, db: Db):
    chat_write(db)
    own = require_pair(db, user)
    other, _ = discovery_pair(db, own, target)
    if uid is not None and uid not in members(other):
        raise unavailable()
    if len(payload.details.strip()) < 5:
        raise HTTPException(422, "Describe what happened.")
    check_rate_limit(db, f"dd-report:{user.id}", 5, 3600, commit=False)
    revision = db.get(PairRevision, (other.id, other.published))
    photo = db.get(PairPhoto, revision.photo_id) if revision.photo_id else None
    for actor in (members(other) if uid is None else (uid,)):
        row = Report(reporter_id=user.id, reported_user_id=actor, category=payload.category,
                     details=f"Shared Double Date profile: {payload.details.strip()}")
        db.add(row)
        db.flush()
        db.add(ChatReportEvidence(report_id=row.id, reporter_id=user.id, text=revision.content["intro"],
                                  expires_at=utcnow() + timedelta(days=settings.CHAT_REPORT_RETENTION_DAYS)))
        if photo and photo.uploader_id == actor:
            db.add(DoubleDateMediaReport(report_id=row.id, photo_id=photo.id))
    db.commit()
