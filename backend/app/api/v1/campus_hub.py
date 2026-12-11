from datetime import datetime, timedelta, timezone
import re
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, or_, select, union
from sqlalchemy.orm import Session, joinedload

from app.api.v1.activities import _validate_text as validate_hangout_text
from app.api.v1.matches import _chat_write
from app.core.database import get_db
from app.models import Notification, Report, User
from app.models.campus_hub import CampusEvent, CampusListing, CampusMessage, CampusRequest, EventInterest
from app.models.games import Game
from app.models.experiences import MusicShare
from app.models.moments import MomentReply
from app.schemas import ReportDetails
from app.schemas.campus_hub import (
    ActivityName, AvailabilityDraft, CampusMessageDraft, EventCategory, EventDraft, InterestDraft, Intention,
    ListingKind, RequestDraft, StudyDraft, Window,
)
from app.security.deps import get_current_verified_user
from app.security.rate_limit import check_rate_limit
from app.services.campus_hub import (
    ACTIVE_REQUESTS, accepted_request, active_listing, agrees, authorized_request, availability_window,
    close_connections, event_open, pair_allowed, pair_key, require_campus, shared_interests, state, utc, visible,
)
from app.services.notifications import add_notification, push_notification
from app.services.games import end_games, game_participant
from app.services.moment_lifecycle import conversation_alert_allowed, moment_notice, signals as moment_signals
from app.services.moments import read_snapshot, reply_contexts, require_reply
from app.services.music_shares import share_outputs, share_record, share_signature
from app.utils.profile_helpers import get_blocked_user_ids
from app.websocket.manager import ws_manager

from app.services.features import CAMPUS_KINDS, availability, feature_gate, require

router = APIRouter(prefix="/campus-hub", tags=["campus hub"])
PRIVATE_PLANS = re.compile(
    r"\b(?:gps|live location|my (?:class schedule|timetable)|hostel room|classroom)\b"
    r"|(?<!\d)[+-]?\d{1,3}\.\d{3,}\s*[,;]\s*[+-]?\d{1,3}\.\d{3,}(?!\d)",
    re.I,
)


def _validate_text(text: str) -> None:
    validate_hangout_text(text)
    if PRIVATE_PLANS.search(text):
        raise HTTPException(422, "Keep coordinates, private rooms and personal schedules out of Campus Hub.")


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def student(user: User = Depends(get_current_verified_user)) -> User:
    require_campus(user)
    return user


def require_visible(user: User) -> None:
    if not visible(user):
        raise HTTPException(403, "Resume your profile and leave Incognito to share a campus listing or connect.")


def write(db: Session, user: User) -> None:
    _chat_write(db)
    db.expire_all()
    require_campus(user)
    if not user.is_active or user.is_suspended or not user.is_verified:
        raise HTTPException(403, "Campus Hub is unavailable.")


def notice(db: Session, user_id: int, title: str, body: str, panel: str = "requests", *, kind: str | None = None) -> Notification | None:
    link = f"/campus?view={panel}" + (f"&kind={kind}" if kind else "")
    return add_notification(db, Notification(user_id=user_id, type="activity", title=title, body=body,
                                             link=link))


def listing_out(row: CampusListing, now: datetime) -> dict:
    return {"kind": row.kind, "details": row.details, "starts_at": utc(row.starts_at), "expires_at": utc(row.expires_at),
            "status": "expired" if utc(row.expires_at) <= now else "paused" if row.paused else "active"}


@router.get("/listings/me")
def my_listings(user: User = Depends(student), db: Session = Depends(get_db)):
    flags = availability(db, user.campus_id)
    kinds = [kind for kind in ("availability", "study") if flags[CAMPUS_KINDS[kind]]]
    require(flags, "free_after_class", "study_buddy", any_of=True)
    return {row.kind: listing_out(row, now_utc()) for row in db.query(CampusListing).filter(
        CampusListing.user_id == user.id, CampusListing.kind.in_(kinds))}


def save_listing(db: Session, user: User, kind: str, details: dict, start: datetime, end: datetime, now: datetime):
    require_visible(user)
    row = db.get(CampusListing, (user.id, kind))
    if not row:
        row = CampusListing(user_id=user.id, kind=kind)
        db.add(row)
    elif row.details != details or utc(row.starts_at) != start or utc(row.expires_at) != end:
        close_connections(db, user.id, now=now, kind=kind, pending_only=True)
    row.details, row.starts_at, row.expires_at, row.paused = details, start, end, False
    db.commit()
    return listing_out(row, now)


@router.put("/listings/availability", dependencies=[feature_gate("free_after_class")])
def publish_availability(payload: AvailabilityDraft, user: User = Depends(student), db: Session = Depends(get_db)):
    write(db, user)
    now = now_utc()
    _validate_text(payload.description)
    start, end = availability_window(payload, now, user)
    details = payload.model_dump(exclude={"starts_at", "ends_at"})
    details["activities"] = list(dict.fromkeys(payload.activities))
    return save_listing(db, user, "availability", details, start, end, now)


@router.put("/listings/study", dependencies=[feature_gate("study_buddy")])
def publish_study(payload: StudyDraft, user: User = Depends(student), db: Session = Depends(get_db)):
    write(db, user)
    now = now_utc()
    for text in (payload.subjects, payload.skills, payload.goals):
        _validate_text(text)
    return save_listing(db, user, "study", payload.model_dump(), now,
                        now + timedelta(days=7 if payload.cadence == "once" else 28), now)


@router.patch("/listings/{kind}")
def pause_listing(kind: ListingKind, paused: bool, user: User = Depends(student), db: Session = Depends(get_db)):
    write(db, user)
    require(availability(db, user.campus_id), CAMPUS_KINDS[kind])
    now = now_utc()
    row = db.get(CampusListing, (user.id, kind))
    if not row or utc(row.expires_at) <= now:
        raise HTTPException(404, "No active listing found.")
    if not paused:
        require_visible(user)
    if paused and not row.paused:
        close_connections(db, user.id, now=now, kind=kind, pending_only=True)
    row.paused = paused
    db.commit()
    return listing_out(row, now)


@router.delete("/listings/{kind}", status_code=204)
def remove_listing(kind: ListingKind, user: User = Depends(student), db: Session = Depends(get_db)):
    write(db, user)
    row = db.get(CampusListing, (user.id, kind))
    if row:
        close_connections(db, user.id, now=now_utc(), kind=kind, pending_only=True)
        db.delete(row)
        db.commit()


def match_intentions(db: Session, viewer: User, peer: User, target: str, own: str = "either",
                     blocked: set[int] | None = None) -> list[str]:
    return [item for item in ("friendship", "dating") if agrees(target, item) and agrees(own, item)
            and pair_allowed(db, viewer, peer, item, blocked)]


def fit_availability(a: CampusListing, b: CampusListing, now: datetime) -> bool:
    return (max(utc(a.starts_at), utc(b.starts_at), now) < min(utc(a.expires_at), utc(b.expires_at))
            and bool(set(a.details["activities"]) & set(b.details["activities"])))


@router.get("/browse/{kind}")
def browse_listings(
    kind: ListingKind, activity: ActivityName | None = None, window: Window | None = None, intention: Intention | None = None,
    interest: str | None = Query(None, max_length=80), after: int = Query(0, ge=0),
    user: User = Depends(student), db: Session = Depends(get_db),
):
    now = now_utc()
    require(availability(db, user.campus_id), CAMPUS_KINDS[kind])
    own = active_listing(db, user.id, kind, now)
    if not visible(user) or (kind == "study" and not own):
        return {"items": [], "next_after": None}
    blocked = get_blocked_user_ids(db, user.id)
    rows = db.query(CampusListing, User).join(User, User.id == CampusListing.user_id).options(joinedload(User.profile)).filter(
        User.campus_id == user.campus_id, User.id > after, User.is_active.is_(True), User.is_verified.is_(True),
        User.is_suspended.is_(False), CampusListing.kind == kind, CampusListing.user_id != user.id,
        CampusListing.paused.is_(False), CampusListing.expires_at > now,
    ).order_by(User.id).limit(41).all()
    result = []
    for row, peer in rows[:40]:
        if kind == "availability":
            if (activity and activity not in row.details["activities"] or window and window != row.details["window"]
                    or own and not fit_availability(own, row, now)):
                continue
        allowed = match_intentions(db, user, peer, row.details.get("intention", "friendship"),
                                   own.details.get("intention", "either") if own else "either", blocked)
        shared = shared_interests(user, peer) if allowed else []
        if not allowed or intention and intention != "either" and intention not in allowed:
            continue
        if interest and interest.strip().casefold() not in {value.casefold() for value in shared}:
            continue
        item = listing_out(row, now)
        if kind == "study" or row.details["window"] != "custom":
            item.pop("starts_at")
        if kind == "availability" and own:
            item["details"] = {
                **row.details, "activities": [value for value in row.details["activities"]
                                               if value in own.details["activities"]],
            }
        result.append({**item, "user_id": peer.id, "display_name": peer.profile.display_name,
                       "shared_interests": shared, "intentions": allowed, "overlap": bool(own and kind == "availability")})
    return {"items": result, "next_after": rows[39][1].id if len(rows) > 40 else None}


def event_row(db: Session, event_id: str, user: User, *, manage: bool = False) -> CampusEvent:
    event = db.get(CampusEvent, event_id)
    if not event or event.campus_id != user.campus_id or (
        event.status in ("draft", "rejected") and not (manage and user.is_admin or event.submitted_by == user.id)
    ):
        raise HTTPException(404, "Campus event not found.")
    return event


def event_out(event: CampusEvent, interest: EventInterest | None, now: datetime) -> dict:
    return {
        "id": event.id, "title": event.title, "description": event.description, "category": event.category,
        "venue": event.venue, "official_url": event.official_url, "starts_at": utc(event.starts_at),
        "ends_at": utc(event.ends_at), "fictional": event.fictional,
        "status": "expired" if event.status == "published" and not event_open(event, now) else event.status,
        "interest": ({"discoverable": interest.discoverable, "intention": interest.intention} if interest else None),
    }


@router.get("/events", dependencies=[feature_gate("campus_events")])
def events(category: EventCategory | None = None, before: str | None = Query(None, pattern=r"^[0-9a-f]{32}$"),
           user: User = Depends(student), db: Session = Depends(get_db)):
    now = now_utc()
    query = db.query(CampusEvent, EventInterest).outerjoin(
        EventInterest, (EventInterest.event_id == CampusEvent.id) & (EventInterest.user_id == user.id),
    ).filter(CampusEvent.campus_id == user.campus_id)
    if not user.is_admin:
        query = query.filter(or_(CampusEvent.status.not_in(("draft", "rejected")), CampusEvent.submitted_by == user.id))
    if category:
        query = query.filter(CampusEvent.category == category)
    if before:
        anchor = event_row(db, before, user, manage=True)
        query = query.filter(or_(CampusEvent.starts_at < anchor.starts_at,
                                  (CampusEvent.starts_at == anchor.starts_at) & (CampusEvent.id < before)))
    rows = query.order_by(CampusEvent.starts_at.desc(), CampusEvent.id.desc()).limit(31).all()
    return {"items": [event_out(event, interest, now) for event, interest in rows[:30]],
            "next_before": rows[29][0].id if len(rows) > 30 else None}


def event_fields(payload: EventDraft, user: User, now: datetime) -> dict:
    for value in (payload.title, payload.description, payload.venue):
        _validate_text(value)
    venue = next((name for name in user.campus.spots_json or [] if name.casefold() == payload.venue.strip().casefold()), None)
    if venue is None:
        raise HTTPException(422, "Choose a listed public campus venue.")
    if (payload.starts_at.utcoffset() is None or payload.ends_at.utcoffset() is None
            or not now < utc(payload.ends_at) or not utc(payload.starts_at) < utc(payload.ends_at)
            or utc(payload.starts_at) > now + timedelta(days=180)
            or utc(payload.ends_at) - utc(payload.starts_at) > timedelta(days=7)):
        raise HTTPException(422, "Choose a dated campus event of up to seven days, ending in the future.")
    if payload.official_url and (payload.official_url.scheme != "https" or payload.official_url.username is not None
                                 or payload.official_url.password is not None or len(str(payload.official_url)) > 500):
        raise HTTPException(422, "Enter an HTTPS official event link without credentials.")
    title, description = payload.title.strip(), payload.description.strip()
    if len(title) < 4 or len(description) < 8:
        raise HTTPException(422, "Add an event title and description.")
    return {**payload.model_dump(exclude={"official_url", "starts_at", "ends_at", "venue", "title", "description"}),
            "title": title, "description": description, "venue": venue,
            "official_url": str(payload.official_url) if payload.official_url else None,
            "starts_at": utc(payload.starts_at), "ends_at": utc(payload.ends_at)}


@router.post("/events", status_code=201, dependencies=[feature_gate("campus_events")])
def suggest_event(payload: EventDraft, user: User = Depends(student), db: Session = Depends(get_db)):
    write(db, user)
    now = now_utc()
    fields = event_fields(payload, user, now)
    check_rate_limit(db, f"campus-event-suggest:{user.id}", max_requests=5, window_seconds=3600, commit=False)
    event = CampusEvent(id=uuid4().hex, campus_id=user.campus_id, submitted_by=user.id, status="draft", **fields)
    db.add(event)
    db.commit()
    return event_out(event, None, now)


def manage_event(db: Session, event_id: str, user: User) -> CampusEvent:
    write(db, user)
    if not user.is_admin:
        raise HTTPException(403, "Campus moderator access required.")
    return event_row(db, event_id, user, manage=True)


def interest_notices(db: Session, event: CampusEvent, title: str, body: str):
    return [created for attendee in db.query(EventInterest.user_id).filter_by(event_id=event.id)
            if (created := notice(db, attendee.user_id, title, body, "events"))]


@router.put("/events/{event_id}", dependencies=[feature_gate("campus_events")])
async def edit_event(event_id: str, payload: EventDraft, user: User = Depends(student), db: Session = Depends(get_db)):
    event = manage_event(db, event_id, user)
    now = now_utc()
    if event.status in ("cancelled", "rejected") or utc(event.ends_at) <= now:
        raise HTTPException(409, "This event can no longer be edited.")
    fields = event_fields(payload, user, now)
    changed = (event.venue != fields["venue"] or utc(event.starts_at) != fields["starts_at"]
               or utc(event.ends_at) != fields["ends_at"])
    alerts = []
    if event.status == "published" and changed:
        check_rate_limit(db, f"campus-event-update:{event.id}", max_requests=3, window_seconds=3600, commit=False)
        alerts = interest_notices(db, event, "Campus event details changed", "Open Campus Events for the updated time or venue.")
        db.query(CampusRequest).filter(
            CampusRequest.event_id == event.id, CampusRequest.status.in_(ACTIVE_REQUESTS),
        ).update({CampusRequest.status: "ended", CampusRequest.updated_at: now}, synchronize_session=False)
    for key, value in fields.items():
        setattr(event, key, value)
    db.commit()
    for item in alerts:
        await push_notification(item)
    return event_out(event, None, now)


@router.post("/events/{event_id}/publish", dependencies=[feature_gate("campus_events")])
def publish_event(event_id: str, user: User = Depends(student), db: Session = Depends(get_db)):
    event = manage_event(db, event_id, user)
    now = now_utc()
    if event.status in ("cancelled", "rejected") or utc(event.ends_at) <= now:
        raise HTTPException(409, "This event can no longer be published.")
    event.status = "published"
    db.commit()
    return event_out(event, None, now)


@router.post("/events/{event_id}/cancel", dependencies=[feature_gate("campus_events")])
async def cancel_event(event_id: str, user: User = Depends(student), db: Session = Depends(get_db)):
    event = manage_event(db, event_id, user)
    now = now_utc()
    alerts = []
    game_players = []
    moment_people = set()
    if event.status not in ("cancelled", "rejected"):
        alerts = interest_notices(db, event, "Campus event cancelled", "Open Campus Events to review the cancellation.")
        event.status = "rejected" if event.status == "draft" else "cancelled"
        event_games = Game.campus_request_id.in_(select(CampusRequest.id).where(CampusRequest.event_id == event.id))
        game_players = list(db.scalars(union(
            select(Game.inviter_id).where(event_games), select(Game.invitee_id).where(event_games),
        )))
        end_games(db, event_games, now)
        requests = select(CampusRequest).where(CampusRequest.event_id == event.id, CampusRequest.status == "accepted")
        moment_people = set(db.scalars(union(requests.with_only_columns(CampusRequest.sender_id),
                                           requests.with_only_columns(CampusRequest.recipient_id))))
        db.query(CampusRequest).filter(
            CampusRequest.event_id == event.id, CampusRequest.status.in_(ACTIVE_REQUESTS),
        ).update({CampusRequest.status: "ended", CampusRequest.updated_at: now}, synchronize_session=False)
        db.commit()
    for item in alerts:
        await push_notification(item)
    await ws_manager.revoke_game_views(game_players)
    await moment_signals(moment_people, revoke=True)
    return event_out(event, None, now)


@router.put("/events/{event_id}/interest", dependencies=[feature_gate("campus_events")])
def set_interest(event_id: str, payload: InterestDraft, user: User = Depends(student), db: Session = Depends(get_db)):
    write(db, user)
    event = event_row(db, event_id, user)
    now = now_utc()
    if not event_open(event, now):
        raise HTTPException(409, "Partner discovery has ended for this event.")
    if payload.discoverable:
        require_visible(user)
    row = db.get(EventInterest, (event.id, user.id))
    if row is None:
        row = EventInterest(event_id=event.id, user_id=user.id)
        db.add(row)
    elif (row.discoverable and not payload.discoverable) or row.intention != payload.intention:
        close_connections(db, user.id, now=now, event_id=event.id, pending_only=True)
    row.discoverable, row.intention = payload.discoverable, payload.intention
    db.commit()
    return event_out(event, row, now)


@router.delete("/events/{event_id}/interest", status_code=204)
def withdraw_interest(event_id: str, user: User = Depends(student), db: Session = Depends(get_db)):
    write(db, user)
    event = event_row(db, event_id, user)
    row = db.get(EventInterest, (event.id, user.id))
    if row:
        db.delete(row)
        close_connections(db, user.id, now=now_utc(), event_id=event.id, pending_only=True)
        db.commit()


@router.get("/events/{event_id}/partners", dependencies=[feature_gate("campus_events")])
def event_partners(event_id: str, after: int = Query(0, ge=0), user: User = Depends(student), db: Session = Depends(get_db)):
    event = event_row(db, event_id, user)
    own = db.get(EventInterest, (event.id, user.id))
    if not (own and own.discoverable and visible(user) and event_open(event, now_utc())):
        return {"items": [], "next_after": None}
    blocked = get_blocked_user_ids(db, user.id)
    rows = db.query(EventInterest, User).join(User, User.id == EventInterest.user_id).options(joinedload(User.profile)).filter(
        EventInterest.event_id == event.id, EventInterest.user_id != user.id, EventInterest.discoverable.is_(True),
        User.campus_id == user.campus_id, User.id > after,
    ).order_by(User.id).limit(41).all()
    result = []
    for row, peer in rows[:40]:
        allowed = match_intentions(db, user, peer, row.intention, own.intention, blocked)
        if allowed:
            result.append({"user_id": peer.id, "display_name": peer.profile.display_name, "intentions": allowed,
                           "shared_interests": shared_interests(user, peer)})
    return {"items": result, "next_after": rows[39][1].id if len(rows) > 40 else None}


def scope(db: Session, sender: User, target: User, kind: str, intention: str, activity: str | None,
          event_id: str | None, now: datetime) -> tuple[str, datetime]:
    if kind == "event":
        event = event_row(db, event_id, sender)
        if not event_open(event, now):
            raise HTTPException(404, "This invitation is unavailable.")
        for person in (sender, target):
            interest = db.get(EventInterest, (event.id, person.id))
            if not interest or not interest.discoverable or not agrees(interest.intention, intention):
                raise HTTPException(404, "This invitation is unavailable.")
        return event.title, utc(event.ends_at)
    own = active_listing(db, sender.id, kind, now)
    theirs = active_listing(db, target.id, kind, now)
    if kind == "study":
        if (intention != "friendship" or not own or not theirs or
                (activity is not None and activity != theirs.details["topic"])):
            raise HTTPException(404, "This invitation is unavailable.")
        return theirs.details["topic"], min(utc(own.expires_at), utc(theirs.expires_at))
    if (not theirs or activity not in theirs.details["activities"] or not agrees(theirs.details["intention"], intention)
            or own and (not fit_availability(own, theirs, now) or activity not in own.details["activities"]
                        or not agrees(own.details["intention"], intention))):
        raise HTTPException(404, "This invitation is unavailable.")
    end = min(utc(own.expires_at), utc(theirs.expires_at)) if own else utc(theirs.expires_at)
    return activity, end


def request_out(row: CampusRequest, viewer: User, peer: User, now: datetime) -> dict:
    return {"id": row.id, "kind": row.kind, "topic": row.topic, "intention": row.intention,
            "status": state(row, now), "is_sender": viewer.id == row.sender_id, "intro": row.intro,
            "peer_id": peer.id, "peer_name": peer.profile.display_name, "expires_at": utc(row.expires_at)}


@router.post("/requests", status_code=201)
async def send_request(payload: RequestDraft, user: User = Depends(student), db: Session = Depends(get_db)):
    write(db, user)
    require(availability(db, user.campus_id), CAMPUS_KINDS[payload.kind])
    now = now_utc()
    peer = db.get(User, payload.target_user_id)
    if not pair_allowed(db, user, peer, payload.intention):
        raise HTTPException(404, "This invitation is unavailable.")
    if ((payload.kind == "event") != bool(payload.event_id) or
            (payload.kind == "availability") != bool(payload.activity)):
        raise HTTPException(422, "Choose an invitation with a valid activity or event.")
    topic, end = scope(db, user, peer, payload.kind, payload.intention, payload.activity, payload.event_id, now)
    _validate_text(payload.intro)
    pair = pair_key(user.id, peer.id)
    if db.query(CampusRequest.id).filter(
        CampusRequest.pair_key == pair, or_(
            CampusRequest.created_at > now - timedelta(days=7),
            CampusRequest.status.in_(ACTIVE_REQUESTS) & (CampusRequest.expires_at > now),
        ),
    ).first():
        raise HTTPException(409, "An invitation to this student was already sent recently.")
    check_rate_limit(db, f"campus-invite:{user.id}", max_requests=5, window_seconds=3600, commit=False)
    if db.query(CampusRequest.id).filter_by(sender_id=user.id, status="pending").filter(
        CampusRequest.expires_at > now,
    ).limit(8).count() >= 8:
        raise HTTPException(429, "You have too many pending invitations.")
    row = CampusRequest(
        id=uuid4().hex, sender_id=user.id, recipient_id=peer.id, pair_key=pair,
        kind=payload.kind, event_id=payload.event_id, topic=topic, intention=payload.intention,
        intro=payload.intro.strip(), status="pending", created_at=now, updated_at=now,
        expires_at=min(end, now + timedelta(days=2)),
    )
    db.add(row)
    alert = notice(db, peer.id, "New campus invitation", "Open Campus Hub to decide if you want to connect.", kind=row.kind)
    db.commit()
    if alert:
        await push_notification(alert)
    return request_out(row, user, peer, now)


def participants(user_id: int):
    return or_(CampusRequest.sender_id == user_id, CampusRequest.recipient_id == user_id)


@router.get("/requests")
def requests(user: User = Depends(student), db: Session = Depends(get_db)):
    flags = availability(db, user.campus_id)
    require(flags, *CAMPUS_KINDS.values(), any_of=True)
    kinds = [kind for kind, flag in CAMPUS_KINDS.items() if flags[flag]]
    now = now_utc()
    blocked = get_blocked_user_ids(db, user.id)
    result = []
    for row in db.query(CampusRequest).filter(participants(user.id), CampusRequest.kind.in_(kinds)).order_by(CampusRequest.created_at.desc()).limit(60):
        peer = db.get(User, row.recipient_id if user.id == row.sender_id else row.sender_id)
        if pair_allowed(db, user, peer, row.intention, blocked):
            result.append(request_out(row, user, peer, now))
    return result


@router.post("/requests/{request_id}/{action}")
async def respond(request_id: str, action: str, user: User = Depends(student), db: Session = Depends(get_db)):
    write(db, user)
    now = now_utc()
    row, peer = authorized_request(db, request_id, user)
    enabled = availability(db, user.campus_id)[CAMPUS_KINDS[row.kind]]
    if not enabled and action not in {"decline", "withdraw", "end"}:
        raise HTTPException(404, "Campus invitation not found.")
    current = state(row, now)
    sender = row.sender_id == user.id
    alerts = []
    if action == "accept" and not sender and current in ("pending", "accepted"):
        if current == "accepted":
            return request_out(row, user, peer, now)
        _, end = scope(db, peer, user, row.kind, row.intention,
                       row.topic if row.kind != "event" else None, row.event_id, now)
        row.status = "accepted"
        row.expires_at = min(end, now + timedelta(days=14)) if row.event_id else now + timedelta(days=14)
        alerts.append(notice(db, peer.id, "Campus invitation accepted", "Your activity conversation is ready in Campus Hub.", kind=row.kind))
    elif action == "decline" and not sender and current == "pending":
        row.status = "declined"
    elif action == "withdraw" and sender and current == "pending":
        row.status = "withdrawn"
    elif action == "end" and current == "accepted":
        row.status = "ended"
        end_games(db, Game.campus_request_id == row.id, now)
    else:
        raise HTTPException(409, "This invitation can no longer take that action.")
    row.updated_at = now
    db.commit()
    for alert in alerts:
        if alert:
            await push_notification(alert)
    if action in ("end", "accept"):
        await moment_signals({user.id, peer.id}, revoke=True)
    if action == "end":
        await ws_manager.revoke_game_views((user.id, peer.id))
    return request_out(row, user, peer, now) if enabled else {"id": row.id, "status": row.status}


@router.post("/reports/{request_id}", status_code=204)
async def report_connection(request_id: str, payload: ReportDetails, user: User = Depends(student),
                            db: Session = Depends(get_db)):
    write(db, user)
    _, peer = authorized_request(db, request_id, user)
    if len(payload.details.strip()) < 5:
        raise HTTPException(422, "Describe what happened.")
    check_rate_limit(db, f"campus-reports:{user.id}", max_requests=5, commit=False)
    db.add(Report(reporter_id=user.id, reported_user_id=peer.id, category=payload.category,
                  details=f"Campus invitation {request_id}: {payload.details.strip()}"))
    now = now_utc()
    close_connections(db, user.id, now=now, peer_id=peer.id)
    end_games(db, and_(Game.campus_request_id.is_not(None), game_participant(user.id), game_participant(peer.id)), now)
    db.commit()
    await ws_manager.revoke_game_views((user.id, peer.id))
    await moment_signals({user.id, peer.id}, revoke=True)


def message_out(row: CampusMessage, user: User, contexts: dict, music: dict) -> dict:
    return {"id": row.id, "mine": row.sender_id == user.id, "content": row.content, "created_at": utc(row.created_at),
            "moment_context": contexts.get(row.id), "music": music.get(row.id)}


@router.get("/conversations/{request_id}/messages")
def messages(request_id: str, before: int | None = Query(None, gt=0), user: User = Depends(student),
             db: Session = Depends(get_db)):
    read_snapshot(db)
    accepted_request(db, request_id, user)
    query = db.query(CampusMessage).filter_by(request_id=request_id)
    if before:
        query = query.filter(CampusMessage.id < before)
    rows = query.order_by(CampusMessage.id.desc()).limit(51).all()
    ids = [row.id for row in rows[:50]]
    now = now_utc()
    contexts = reply_contexts(db, user, ids, now, campus=True)
    music = share_outputs(db, ids, user.id, now, campus=True)
    return {"items": [message_out(row, user, contexts, music) for row in reversed(rows[:50])],
            "next_before": rows[49].id if len(rows) > 50 else None}


@router.post("/conversations/{request_id}/messages", status_code=201)
async def send_message(request_id: str, payload: CampusMessageDraft, user: User = Depends(student),
                       db: Session = Depends(get_db)):
    write(db, user)
    connection, peer = accepted_request(db, request_id, user)
    if payload.music or payload.moment_id:
        flags = availability(db, user.campus_id)
        require(flags, "music_chemistry" if payload.music else "campus_moments")
    now = now_utc()
    content = payload.content.strip()
    if not content:
        raise HTTPException(422, "Write a message.")
    if payload.music and payload.moment_id:
        raise HTTPException(422, "Send a track as its own message.")
    existing = db.query(CampusMessage).filter_by(request_id=request_id, sender_id=user.id, client_id=payload.client_id).first()
    if existing:
        reference = db.scalar(select(MomentReply).where(MomentReply.campus_message_id == existing.id))
        stored_music = db.scalar(select(MusicShare).where(MusicShare.campus_message_id == existing.id))
        if (existing.content != content or (reference.moment_id if reference else None) != payload.moment_id
                or (stored_music.digest if stored_music else None) != (share_signature(payload.music) if payload.music else None)):
            raise HTTPException(409, "This message was already sent.")
        return message_out(existing, user, reply_contexts(db, user, [existing.id], now, campus=True),
                           share_outputs(db, [existing.id], user.id, now, campus=True))
    _validate_text(content)
    check_rate_limit(db, f"campus-chat:{user.id}", max_requests=20, commit=False)
    first = not db.query(CampusMessage.id).filter_by(request_id=request_id, sender_id=user.id).first()
    row = CampusMessage(request_id=request_id, sender_id=user.id, client_id=payload.client_id, content=content)
    db.add(row)
    alert = None
    if payload.moment_id:
        moment = require_reply(db, payload.moment_id, user, peer.id, "campus", connection.id, now)
        db.flush()
        db.add(MomentReply(campus_message_id=row.id, moment_id=moment.id))
        db.flush()
        if conversation_alert_allowed(db, peer, user.id):
            alert = moment_notice(db, moment, peer, user.id, "reply", "A connection replied to your Moment",
                                  link="/campus?view=requests")
    elif first:
        alert = notice(db, peer.id, "New campus conversation message", "Open Campus Hub to read your message.", kind=connection.kind)
    db.flush()
    if payload.music:
        music = share_record(db, payload.music, user.id, now)
        music.campus_message_id = row.id
        db.add(music)
        db.flush()
    result = message_out(row, user, reply_contexts(db, user, [row.id], now, campus=True),
                         share_outputs(db, [row.id], user.id, now, campus=True))
    db.commit()
    if alert:
        await push_notification(alert)
    if payload.moment_id or payload.music:
        await moment_signals({user.id, peer.id})
    return result
