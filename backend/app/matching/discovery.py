from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.orm import Session, aliased, contains_eager

from app.matching.engine import RecommendationSignals, music_categories, recommendation_signals, rotation_value, weight
from app.matching.preferences import allows_dealbreakers, public_attributes
from app.models import Block, Match, Profile, Report, Swipe, User
from app.models.models import ProfileVoice
from app.schemas.music import music_key
from app.utils.profile_helpers import calculate_age, discovery_age_range

POSITIVE_ACTIONS = ("like", "super_note")
PAGE_SIZE = 36
NEW_FACES_DAYS = 30


def available_profile(viewer: User, target: User | None, blocked: set[int], liked_viewer: bool) -> bool:
    if not target or target.id == viewer.id or target.id in blocked:
        return False
    profile, me = target.profile, viewer.profile
    if not (
        viewer.is_active and viewer.is_verified and not viewer.is_suspended and viewer.age_verified_18_plus
        and viewer.campus.is_active and me and me.onboarding_completed and calculate_age(viewer.birth_date) >= 18
        and target.campus_id == viewer.campus_id and target.is_active and target.is_verified
        and not target.is_suspended and target.age_verified_18_plus and calculate_age(target.birth_date) >= 18
        and profile and profile.onboarding_completed and not profile.is_paused
        and (not profile.is_incognito or liked_viewer)
    ):
        return False
    return not (
        (me.exclude_same_department or profile.exclude_same_department)
        and me.department.casefold() == profile.department.casefold()
        or (me.exclude_same_year or profile.exclude_same_year)
        and me.graduation_year == profile.graduation_year
    )


def mutual_preferences(viewer: User, target: User, intent: str | None = None) -> bool:
    me, other = viewer.profile, target.profile
    for owner, candidate in ((me, target), (other, viewer)):
        minimum, maximum = discovery_age_range(owner)
        if not minimum <= calculate_age(candidate.birth_date) <= maximum:
            return False
        # Explicit friendship and activity searches reuse the existing social search behavior.
        genders = owner.interested_in_json or ["all"]
        if intent not in ("friends", "activity_partner") and "all" not in genders:
            if candidate.profile.gender not in genders and candidate.profile.gender != "prefer_not_to_say":
                return False
    return allows_dealbreakers(me, other)


def reported(db: Session, viewer_id: int, target_id: int) -> bool:
    return bool(db.scalar(select(exists().where(Report.reporter_id == viewer_id, Report.reported_user_id == target_id))))


@dataclass
class BrowseFilters:
    intent: str | None = None
    department: str | None = None
    graduation_year: int | None = None
    interest: str | None = None
    music: str | None = None
    gender: str | None = None
    min_age: int | None = None
    max_age: int | None = None

    def includes(self, candidate: User) -> bool:
        p = candidate.profile
        public = public_attributes(p)
        age = calculate_age(candidate.birth_date)
        return (
            (not self.intent or bool({self.intent, "open_to_anything"} & set(public.get("intent", []))))
            and (not self.department or p.show_department and self.department.casefold() in p.department.casefold())
            and (not self.graduation_year or not p.hide_graduation_year and p.graduation_year == self.graduation_year)
            and (not self.interest or self.interest.casefold() in {v.casefold() for v in public.get("hobbies", [])})
            and (not self.music or any(music_key(self.music) in music_key(value)
                                       for entries in music_categories(p).values() for value in entries.values()))
            and (not self.gender or p.gender == self.gender)
            and (self.min_age is None or age >= self.min_age)
            and (self.max_age is None or age <= self.max_age)
        )


@dataclass
class Candidate:
    user: User
    incoming: Swipe | None
    voice_id: str | None
    voice_duration_ms: int | None
    signals: RecommendationSignals


def candidate_page(
    db: Session, viewer: User, day: date, refresh: datetime, collection: str,
    filters: BrowseFilters, *, cursor: str | None = None, size: int = PAGE_SIZE,
    only: int | None = None, excluded: set[int] | None = None, include_music: bool = False,
) -> tuple[list[Candidate], str | None]:
    if not viewer.profile or viewer.profile.is_paused or not viewer.profile.onboarding_completed or not viewer.campus.is_active:
        return [], None

    outgoing = exists().where(Swipe.from_user_id == viewer.id, Swipe.to_user_id == User.id)
    blocked = exists().where(or_(and_(Block.blocker_id == viewer.id, Block.blocked_id == User.id),
                                 and_(Block.blocked_id == viewer.id, Block.blocker_id == User.id)))
    seen_report = exists().where(Report.reporter_id == viewer.id, Report.reported_user_id == User.id)
    existing_match = exists().where(or_(and_(Match.user1_id == viewer.id, Match.user2_id == User.id),
                                        and_(Match.user2_id == viewer.id, Match.user1_id == User.id)))
    incoming = aliased(Swipe)
    query = (
        select(User, incoming, ProfileVoice.id, ProfileVoice.duration_ms)
        .join(User.profile).options(contains_eager(User.profile))
        .outerjoin(incoming, and_(incoming.from_user_id == User.id, incoming.to_user_id == viewer.id,
                                 incoming.action.in_(POSITIVE_ACTIONS)))
        .outerjoin(ProfileVoice, ProfileVoice.user_id == User.id)
        .where(User.campus_id == viewer.campus_id, User.id != viewer.id, User.is_active.is_(True),
               User.is_verified.is_(True), User.is_suspended.is_(False), User.age_verified_18_plus.is_(True),
               Profile.onboarding_completed.is_(True), Profile.is_paused.is_(False),
               or_(Profile.is_incognito.is_(False), incoming.id.is_not(None)),
               ~blocked, ~seen_report, ~existing_match)
        .order_by(User.id)
    )
    if collection == "second-chance":
        query = query.where(outgoing.where(Swipe.action == "pass", Swipe.second_chance_dismissed.is_(False)))
    else:
        query = query.where(~outgoing)
    recent_cutoff = (refresh - timedelta(days=NEW_FACES_DAYS)).astimezone(timezone.utc)
    if collection == "new-faces":
        query = query.where(Profile.completed_at >= recent_cutoff)
    if excluded:
        query = query.where(User.id.not_in(excluded))
    if only is not None:
        rows = db.execute(query.where(User.id == only).limit(1)).all()
        more = None
    else:
        if cursor:
            pivot, after = (int(part) for part in cursor.split(":"))
        else:
            maximum = db.scalar(select(func.max(User.id))) or 1
            pivot, after = rotation_value(viewer.id, day, collection) % maximum + 1, 0
        rows = []
        if after == 0 or after >= pivot:
            rows = db.execute(query.where(User.id >= pivot, User.id > after).limit(size + 1)).all()
        if len(rows) <= size:
            lower = 0 if after >= pivot else after
            rows.extend(db.execute(query.where(User.id < pivot, User.id > lower).limit(size + 1 - len(rows))).all())
        more = f"{pivot}:{rows[size - 1][0].id}" if len(rows) > size else None
        rows = rows[:size]

    result = []
    for user, inbound, voice_id, duration in rows:
        if not (available_profile(viewer, user, set(), inbound is not None)
                and mutual_preferences(viewer, user, filters.intent) and filters.includes(user)):
            continue
        profiles = viewer.profile, user.profile
        intentions = [public_attributes(profile).get('intent', ['open_to_anything'])[0] for profile in profiles]
        if collection == "weekly" and intentions[0] != intentions[1] and "open_to_anything" not in intentions:
            continue
        signals = recommendation_signals(*profiles, include_music=include_music)
        is_relevant = {
            "most-compatible": bool(signals.reasons),
            "standouts": signals.content >= 2 and bool(signals.interests or signals.music or signals.reasons),
            "same-frequency": bool(signals.music),
            "common-ground": bool(signals.interests or signals.ambitions),
        }.get(collection, True)
        if is_relevant:
            result.append(Candidate(user, inbound, voice_id, duration, signals))

    def rank(candidate: Candidate):
        person = candidate.user
        signals = candidate.signals
        completed_at = person.profile.completed_at
        if completed_at and completed_at.tzinfo is None:
            completed_at = completed_at.replace(tzinfo=timezone.utc)
        freshness = weight("freshness") if completed_at and completed_at >= recent_cutoff else 0
        emphasis = {
            "standouts": signals.content * 3,
            "common-ground": 3 * len(signals.interests) + 4 * signals.ambitions,
            "same-frequency": weight("music") * len(signals.music),
            "new-faces": freshness,
        }.get(collection, 0)
        rotation = weight("rotation") * (rotation_value(viewer.id, person.id, day, collection) % 1000) / 1000
        return signals.score + emphasis + freshness + rotation, person.id

    ordered = sorted(result, key=rank, reverse=True)
    lead_count = min(6, len(ordered))
    if lead_count > 1 and collection not in ("most-compatible", "weekly"):
        offset = (day.toordinal() + rotation_value(viewer.id, collection)) % lead_count
        ordered = [*ordered[offset:lead_count], *ordered[:offset], *ordered[lead_count:]]
    return ordered, more
