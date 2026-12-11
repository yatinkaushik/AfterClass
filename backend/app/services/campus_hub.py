from datetime import datetime, time, timedelta, timezone

from fastapi import HTTPException
from app.services.features import CAMPUS_KINDS, availability, require
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.matching.discovery import available_profile, mutual_preferences, reported
from app.matching.preferences import public_attributes
from app.models import User
from app.models.campus_hub import CampusEvent, CampusListing, CampusMessage, CampusRequest, EventInterest
from app.schemas.campus_hub import AvailabilityDraft
from app.services.campus_engagement import campus_timezone
from app.utils.profile_helpers import calculate_age, get_blocked_user_ids

ACTIVE_REQUESTS = ("pending", "accepted")
REQUEST_RETENTION_DAYS = 30


def utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def require_campus(user: User) -> None:
    if not (user.campus.is_active and user.profile and user.profile.onboarding_completed
            and user.age_verified_18_plus and calculate_age(user.birth_date) >= 18):
        raise HTTPException(403, "Complete your campus profile to use Campus Hub.")


def visible(user: User) -> bool:
    return bool(user.profile and not (user.profile.is_paused or user.profile.is_incognito))


def pair_allowed(db: Session, viewer: User, peer: User | None, intention: str,
                 blocked: set[int] | None = None) -> bool:
    if not peer or not visible(viewer):
        return False
    if blocked is None:
        blocked = get_blocked_user_ids(db, viewer.id)
    if not available_profile(viewer, peer, blocked, False):
        return False
    if reported(db, viewer.id, peer.id) or reported(db, peer.id, viewer.id):
        return False
    if intention == "dating":
        for user in (viewer, peer):
            if user.profile.intent not in ("dating", "open_to_anything"):
                return False
        return mutual_preferences(viewer, peer)
    return True


def agrees(option: str, intention: str) -> bool:
    return option == "either" or option == intention


def availability_window(draft: AvailabilityDraft, now: datetime, user: User) -> tuple[datetime, datetime]:
    zone = campus_timezone(user.campus.timezone_name)
    local = now.astimezone(zone)
    today = local.date()
    if draft.window == "custom":
        if not draft.starts_at or not draft.ends_at or draft.starts_at.utcoffset() is None or draft.ends_at.utcoffset() is None:
            raise HTTPException(422, "Choose a start and end with a time zone.")
        start, end = utc(draft.starts_at), utc(draft.ends_at)
        if (start > now + timedelta(days=7) or start < now - timedelta(minutes=15)
                or not timedelta(minutes=15) <= end - start <= timedelta(days=2)
                or end <= now or any(t.minute % 15 or t.second or t.microsecond for t in
                                     (start.astimezone(zone), end.astimezone(zone)))):
            raise HTTPException(422, "Choose 15-minute increments within the next week, up to 48 hours.")
        return start, end
    if draft.window == "now":
        return now, now + timedelta(hours=2)
    hours = {"lunch": (12, 14), "after_class": (15, 18), "evening": (18, 22)}
    if draft.window in hours:
        first, last = hours[draft.window]
        start, end = (datetime.combine(today, time(hour), zone) for hour in (first, last))
        if end <= local:
            start, end = start + timedelta(days=1), end + timedelta(days=1)
    elif draft.window == "tomorrow":
        start = datetime.combine(today + timedelta(days=1), time.min, zone)
        end = start + timedelta(days=1)
    else:
        start = datetime.combine(today + timedelta(days=5 - today.weekday()), time.min, zone)
        end = start + timedelta(days=2)
    return utc(start), utc(end)


def active_listing(db: Session, user_id: int, kind: str, now: datetime) -> CampusListing | None:
    row = db.get(CampusListing, (user_id, kind))
    return row if row and not row.paused and utc(row.expires_at) > now else None


def event_open(event: CampusEvent, now: datetime) -> bool:
    return event.status == "published" and utc(event.ends_at) > now


def shared_interests(first: User, second: User) -> list[str]:
    mine = {value.casefold() for value in public_attributes(first.profile).get("hobbies", [])}
    return [value for value in public_attributes(second.profile).get("hobbies", []) if value.casefold() in mine][:3]


def state(row: CampusRequest, now: datetime) -> str:
    return "expired" if row.status in ACTIVE_REQUESTS and utc(row.expires_at) <= now else row.status


def authorized_request(db: Session, request_id: str, viewer: User) -> tuple[CampusRequest, User]:
    row = db.query(CampusRequest).filter(
        CampusRequest.id == request_id,
        or_(CampusRequest.sender_id == viewer.id, CampusRequest.recipient_id == viewer.id),
    ).first()
    peer = db.get(User, row.recipient_id if viewer.id == row.sender_id else row.sender_id) if row else None
    if not row or not pair_allowed(db, viewer, peer, row.intention):
        raise HTTPException(404, "Campus invitation not found.")
    return row, peer


def accepted_request(db: Session, request_id: str, viewer: User) -> tuple[CampusRequest, User]:
    row, peer = authorized_request(db, request_id, viewer)
    require(availability(db, viewer.campus_id), CAMPUS_KINDS[row.kind])
    now = datetime.now(timezone.utc)
    event = db.get(CampusEvent, row.event_id) if row.event_id else None
    if state(row, now) != "accepted" or row.event_id and (not event or not event_open(event, now)):
        raise HTTPException(404, "Campus conversation not found.")
    return row, peer


def close_connections(db: Session, user_id: int, *, now: datetime, peer_id: int | None = None,
                      kind: str | None = None, event_id: str | None = None, pending_only: bool = False) -> None:
    query = db.query(CampusRequest).filter(
        or_(CampusRequest.sender_id == user_id, CampusRequest.recipient_id == user_id),
        CampusRequest.status.in_(("pending",) if pending_only else ACTIVE_REQUESTS),
    )
    if peer_id is not None:
        query = query.filter(CampusRequest.pair_key == pair_key(user_id, peer_id))
    if kind is not None:
        query = query.filter(CampusRequest.kind == kind)
    if event_id is not None:
        query = query.filter(CampusRequest.event_id == event_id)
    query.update({CampusRequest.status: "ended", CampusRequest.updated_at: now}, synchronize_session=False)


def pair_key(first: int, second: int) -> str:
    low, high = sorted((first, second))
    return f"{low}:{high}"


def cleanup_campus_hub(db: Session, now: datetime) -> dict[str, int]:
    old = now - timedelta(days=REQUEST_RETENTION_DAYS)
    listings = db.query(CampusListing).filter(CampusListing.expires_at <= now).delete(synchronize_session=False)
    expired = db.query(CampusRequest).filter(
        CampusRequest.status.in_(ACTIVE_REQUESTS), CampusRequest.expires_at <= now,
    ).update({CampusRequest.status: "expired", CampusRequest.updated_at: CampusRequest.expires_at}, synchronize_session=False)
    requests = db.query(CampusRequest).filter(
        CampusRequest.status.not_in(ACTIVE_REQUESTS), CampusRequest.updated_at < old,
    ).delete(synchronize_session=False)
    events = db.query(CampusEvent.id).filter(CampusEvent.ends_at < old).statement
    interests = db.query(EventInterest).filter(EventInterest.event_id.in_(events)).delete(synchronize_session=False)
    return {"campus_listings": listings, "campus_requests_expired": expired,
            "campus_requests_purged": requests, "campus_event_interests": interests}


def export_campus_data(db: Session, user_id: int) -> dict:
    now = datetime.now(timezone.utc)
    return {
        "listings": [{"kind": row.kind, "details": row.details, "starts_at": utc(row.starts_at),
                      "expires_at": utc(row.expires_at), "paused": row.paused}
                     for row in db.query(CampusListing).filter_by(user_id=user_id)],
        "event_interests": [{"event_id": row.event_id, "discoverable": row.discoverable, "intention": row.intention}
                            for row in db.query(EventInterest).filter_by(user_id=user_id)],
        "event_submissions": [{"id": row.id, "title": row.title, "description": row.description, "status": row.status}
                              for row in db.query(CampusEvent).filter_by(submitted_by=user_id)],
        "sent_requests": [{"id": row.id, "kind": row.kind, "topic": row.topic, "intro": row.intro,
                           "intention": row.intention, "status": state(row, now), "created_at": utc(row.created_at)}
                          for row in db.query(CampusRequest).filter_by(sender_id=user_id)],
        "sent_messages": [{"request_id": row.request_id, "content": row.content, "created_at": utc(row.created_at)}
                          for row in db.query(CampusMessage).filter_by(sender_id=user_id)],
    }
