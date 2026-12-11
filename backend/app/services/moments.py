"""Live audience checks and bounded serialization for Campus Moments."""
from collections import defaultdict, deque
from datetime import datetime
from itertools import islice

from fastapi import HTTPException
from sqlalchemy import case, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.matching.discovery import available_profile, mutual_preferences
from app.matching.preferences import normalize, public_attributes
from app.models import BlindMatchSession, Block, Match, Profile, Report, User
from app.models.campus_hub import CampusEvent, CampusRequest
from app.services.features import CAMPUS_KINDS, availability
from app.models.moments import (
    Moment, MomentAudience, MomentMedia, MomentMute, MomentOption, MomentPreference, MomentReaction, MomentReply,
    MomentViewerState, MomentVote,
)
from app.services.chat import aware, chat_enabled

CATEGORIES = ("Campus life", "Music", "Food", "Study", "Sports", "Creative", "Out & about", "Other")
ACTIVITIES = ("Badminton", "Study together", "Campus festival", "Photography", "Board games", "Movie", "Coffee",
              "Music", "Walking", "Workshop", "Other")
PAGE_SIZE = 36
SELECTED_LIMIT = 20


def missing() -> HTTPException:
    return HTTPException(404, "Moment unavailable.")


def read_snapshot(db: Session) -> None:
    if db.get_bind().dialect.name == "sqlite":
        db.connection().exec_driver_sql("BEGIN")
        db.expire_all()


def live(row: Moment, now: datetime) -> bool:
    return row.status == "active" and aware(row.expires_at) > now


def account_open(user: User | None) -> bool:
    return chat_enabled(user) and not user.profile.is_paused and not user.profile.is_incognito


def anonymous_players(db: Session, ids: set[int]) -> set[int]:
    if not ids:
        return set()
    rows = db.execute(select(BlindMatchSession.user1_id, BlindMatchSession.user2_id).where(
        BlindMatchSession.status == "active",
        or_(BlindMatchSession.user1_id.in_(ids), BlindMatchSession.user2_id.in_(ids)),
    ))
    return {uid for row in rows for uid in row if uid in ids}


def can_participate(db: Session, user: User | None) -> bool:
    if not account_open(user):
        return False
    settings = db.get(MomentPreference, user.id)
    return (not settings or settings.enabled) and not anonymous_players(db, {user.id})


def pair_ids(model, person: int):
    return or_(model.user1_id == person, model.user2_id == person)


def campus_ids(person: int):
    return or_(CampusRequest.sender_id == person, CampusRequest.recipient_id == person)


class Peers:
    """One owner and one bounded batch of prospective peers, in either direction."""

    def __init__(self, db: Session, owner: User, ids: set[int], now: datetime):
        self.owner = owner
        self.active = set()
        self.people = {}
        self.excluded = set()
        self.matches = {}
        self.campus = defaultdict(dict)
        if not ids:
            return
        self.people = {row.id: row for row in db.scalars(select(User)
            .options(joinedload(User.profile), joinedload(User.campus))
            .where(User.id.in_(ids), User.campus_id == owner.campus_id))}
        disabled = set(db.scalars(select(MomentPreference.user_id).where(
            MomentPreference.user_id.in_(ids), MomentPreference.enabled.is_(False),
        )))
        self.active = {uid for uid, row in self.people.items() if uid not in disabled and account_open(row)}
        for model, left, right in (
            (Block, Block.blocker_id, Block.blocked_id), (Report, Report.reporter_id, Report.reported_user_id),
        ):
            opposite = case((left == owner.id, right), else_=left)
            self.excluded.update(db.scalars(select(opposite).select_from(model).where(
                or_(left == owner.id, right == owner.id), opposite.in_(ids),
            )))
        opposite = case((Match.user1_id == owner.id, Match.user2_id), else_=Match.user1_id)
        self.matches = dict(db.execute(select(opposite, Match.id).where(
            pair_ids(Match, owner.id), Match.is_active.is_(True), opposite.in_(ids),
        )).all())
        opposite = case((CampusRequest.sender_id == owner.id, CampusRequest.recipient_id), else_=CampusRequest.sender_id)
        flags = availability(db, owner.campus_id)
        campus_kinds = [kind for kind, feature in CAMPUS_KINDS.items() if flags[feature]]
        rows = db.execute(select(opposite, CampusRequest.id, CampusRequest.intention,
                                 CampusRequest.expires_at, CampusEvent.ends_at).outerjoin(
            CampusEvent, CampusRequest.event_id == CampusEvent.id,
        ).where(
            campus_ids(owner.id), opposite.in_(ids), CampusRequest.status == "accepted", CampusRequest.expires_at > now,
            CampusRequest.kind.in_(campus_kinds),
            or_(CampusRequest.event_id.is_(None), (CampusEvent.status == "published") & (CampusEvent.ends_at > now)),
        ).order_by(CampusRequest.updated_at.desc(), CampusRequest.id))
        for uid, request_id, intent, expires_at, event_end in rows:
            other = self.people.get(uid)
            if uid not in self.active or uid in self.excluded or not available_profile(owner, other, set(), False):
                continue
            if intent == "dating" and (
                owner.profile.intent not in ("dating", "open_to_anything")
                or other.profile.intent not in ("dating", "open_to_anything")
                or not mutual_preferences(owner, other)
            ):
                continue
            self.campus[uid][request_id] = min(aware(expires_at), aware(event_end)) if event_end else aware(expires_at)

    def allows(self, uid: int) -> bool:
        return uid in self.active and uid not in self.excluded

    def selected_relation(self, uid: int) -> tuple[int | None, str | None]:
        if not self.allows(uid):
            return None, None
        match = self.matches.get(uid)
        return (match, None) if match else (None, next(iter(self.campus.get(uid, {})), None))

    def visible(self, row: Moment, uid: int, grant: MomentAudience | None) -> bool:
        if not self.allows(uid):
            return False
        if row.audience == "selected":
            return bool(grant and (
                grant.match_id is not None and self.matches.get(uid) == grant.match_id
                or grant.campus_request_id in self.campus.get(uid, {})
            ))
        if uid in self.matches:
            return True
        if row.audience == "matches" or self.campus.get(uid):
            return False
        other = self.people[uid]
        return available_profile(self.owner, other, set(), False) and mutual_preferences(self.owner, other)

    def relation(self, row: Moment, uid: int, grant: MomentAudience | None) -> dict | None:
        match = self.matches.get(uid)
        if match and (row.audience != "selected" or grant and grant.match_id == match):
            return {"kind": "match", "id": match}
        if row.audience == "selected" and grant and grant.campus_request_id in self.campus.get(uid, {}):
            return {"kind": "campus", "id": grant.campus_request_id}
        return None


def candidate_connections(db: Session, user: User, now: datetime) -> list[dict]:
    match_peer = case((Match.user1_id == user.id, Match.user2_id), else_=Match.user1_id)
    campus_peer = case((CampusRequest.sender_id == user.id, CampusRequest.recipient_id), else_=CampusRequest.sender_id)
    matches = select(match_peer.label("peer")).where(pair_ids(Match, user.id), Match.is_active.is_(True))
    campus = select(campus_peer.label("peer")).where(
        campus_ids(user.id), CampusRequest.status == "accepted", CampusRequest.expires_at > now,
    )
    edges = matches.union(campus).subquery()
    ids = set(db.scalars(select(edges.c.peer).order_by(edges.c.peer).limit(100)))
    peers = Peers(db, user, ids, now)
    return sorted(({"id": uid, "name": peers.people[uid].profile.display_name, "kind": "match" if match else "campus"}
                   for uid in ids for match, campus_id in [peers.selected_relation(uid)] if match or campus_id),
                  key=lambda x: (x["name"].casefold(), x["id"]))


def grants_for(db: Session, ids: list[str], viewer_id: int) -> dict[str, MomentAudience]:
    return {row.moment_id: row for row in db.scalars(select(MomentAudience).where(
        MomentAudience.user_id == viewer_id, MomentAudience.moment_id.in_(ids),
    ))} if ids else {}


def muted(db: Session, viewer_id: int, author_id: int) -> bool:
    return db.get(MomentMute, (viewer_id, author_id)) is not None


def hidden_for(db: Session, moment_id: str, viewer: int) -> bool:
    state = db.get(MomentViewerState, (viewer, moment_id))
    return bool(state and state.hidden)


def require_view(db: Session, moment_id: str, user: User, now: datetime) -> tuple[Moment, Peers, MomentAudience | None]:
    if len(moment_id) != 32 or any(char not in "0123456789abcdef" for char in moment_id):
        raise missing()
    row = db.get(Moment, moment_id)
    if not row or row.campus_id != user.campus_id or not live(row, now) or not can_participate(db, user):
        raise missing()
    if row.author_id == user.id:
        return row, Peers(db, user, set(), now), None
    peers = Peers(db, user, {row.author_id}, now)
    grant = db.get(MomentAudience, (row.id, user.id)) if row.audience == "selected" else None
    if not peers.visible(row, row.author_id, grant) or muted(db, user.id, row.author_id) or hidden_for(db, row.id, user.id):
        raise missing()
    return row, peers, grant


def require_reply(db: Session, moment_id: str, sender: User, peer_id: int, kind: str,
                  connection_id: str | int, now: datetime) -> Moment:
    row, peers, grant = require_view(db, moment_id, sender, now)
    if row.author_id != peer_id or peers.relation(row, peer_id, grant) != {"kind": kind, "id": connection_id}:
        raise missing()
    return row


def options_by_id(db: Session, ids: list[str]) -> dict[str, list[dict]]:
    grouped = defaultdict(list)
    if ids:
        for row in db.scalars(select(MomentOption).where(MomentOption.moment_id.in_(ids)).order_by(MomentOption.position)):
            grouped[row.moment_id].append({"position": row.position, "label": row.label})
    return grouped


def moment_card(row: Moment, author: User, viewer_id: int, *, state=None, options=None, vote=None,
                reaction=None, relation=None, connected=False, photo=False, shared=None, cutoff=None) -> dict:
    return {
        "id": row.id, "kind": row.kind, "category": row.category, "audience": row.audience,
        "text": row.text, "content": row.content, "created_at": aware(row.created_at),
        "expires_at": min(aware(row.expires_at), cutoff) if cutoff else aware(row.expires_at),
        "author": {"id": author.id, "name": author.profile.display_name,
                   "avatar": f"/uploads/moments/{row.id}/avatar" if author.profile.photos_json else None},
        "photo": f"/uploads/moments/{row.id}/photo" if photo else None,
        "options": options or [], "my_vote": vote, "my_reaction": reaction,
        "saved": bool(state and state.saved), "seen": bool(state and state.seen), "mine": author.id == viewer_id,
        "reply": relation, "can_like": not connected and author.id != viewer_id,
        "shared": shared or [],
    }


def feed(db: Session, user: User, now: datetime, tab: str, sort: str, category: str | None, after: int) -> dict:
    if not can_participate(db, user):
        return {"items": [], "next": None}
    query = select(Moment, MomentViewerState).join(User, User.id == Moment.author_id).join(Profile, Profile.user_id == User.id)
    query = query.outerjoin(MomentViewerState, (MomentViewerState.moment_id == Moment.id) & (MomentViewerState.user_id == user.id))
    # Trim ineligible records before paging. Viewer/author relationship checks are batched below.
    audience = or_(Moment.audience == "campus",
        (Moment.audience == "matches") & select(Match.id).where(
            Match.is_active.is_(True), pair_ids(Match, user.id), pair_ids(Match, Moment.author_id),
        ).correlate(Moment).exists(),
        (Moment.audience == "selected") & select(MomentAudience.moment_id).where(
            MomentAudience.moment_id == Moment.id, MomentAudience.user_id == user.id,
        ).correlate(Moment).exists())
    query = query.where(
        Moment.campus_id == user.campus_id, Moment.author_id != user.id,
        Moment.status == "active", Moment.expires_at > now, audience,
        User.campus_id == user.campus_id, User.is_verified.is_(True), User.age_verified_18_plus.is_(True),
        User.is_active.is_(True), User.is_suspended.is_(False), Profile.onboarding_completed.is_(True),
        Profile.is_paused.is_(False), Profile.is_incognito.is_(False),
        or_(MomentViewerState.hidden.is_(None), MomentViewerState.hidden.is_(False)),
        ~select(MomentMute.author_id).where(MomentMute.user_id == user.id, MomentMute.author_id == Moment.author_id)
          .correlate(Moment).exists(),
        ~select(MomentPreference.user_id).where(MomentPreference.user_id == Moment.author_id, MomentPreference.enabled.is_(False))
          .correlate(Moment).exists(),
    )
    if category:
        query = query.where(Moment.category == category)
    if tab == "saved":
        query = query.where(MomentViewerState.saved.is_(True))
    if tab == "unseen":
        query = query.where(or_(MomentViewerState.seen.is_(None), MomentViewerState.seen.is_(False)))
    rows = db.execute(query.order_by(Moment.created_at.desc(), Moment.id.desc()).offset(after).limit(PAGE_SIZE + 1)).all()
    page = rows[:PAGE_SIZE]
    peers = Peers(db, user, {row.author_id for row, _ in page}, now)
    grants = grants_for(db, [row.id for row, _ in page], user.id)
    page = [(row, state) for row, state in page if peers.visible(row, row.author_id, grants.get(row.id))]
    ids = [row.id for row, _ in page]
    if not ids:
        return {"items": [], "next": after + PAGE_SIZE if len(rows) > PAGE_SIZE and after < 1800 else None}
    options = options_by_id(db, ids)
    votes = dict(db.execute(select(MomentVote.moment_id, MomentVote.position).where(
        MomentVote.user_id == user.id, MomentVote.moment_id.in_(ids),
    )).all())
    reactions = dict(db.execute(select(MomentReaction.moment_id, MomentReaction.value).where(
        MomentReaction.user_id == user.id, MomentReaction.moment_id.in_(ids),
    )).all())
    photos = set(db.scalars(select(MomentMedia.moment_id).where(MomentMedia.moment_id.in_(ids), MomentMedia.expires_at > now)))
    own_interests = normalize(public_attributes(user.profile).get("hobbies", []))
    cards = []
    for row, state in page:
        author = peers.people[row.author_id]
        shared = [value for value in public_attributes(author.profile).get("hobbies", [])
                  if value.strip().casefold() in own_interests][:3]
        relation = peers.relation(row, row.author_id, grants.get(row.id))
        connected = row.author_id in peers.matches or bool(peers.campus.get(row.author_id))
        cards.append((row, moment_card(row, author, user.id, state=state, options=options.get(row.id), vote=votes.get(row.id),
            reaction=reactions.get(row.id), relation=relation, connected=connected, photo=row.id in photos, shared=shared,
            cutoff=peers.campus.get(row.author_id, {}).get(relation["id"]) if relation else None)))
    if sort == "recommended":
        cards.sort(key=lambda item: (
            -bool(item[1]["reply"]), -len(item[1]["shared"]), -aware(item[0].created_at).timestamp(), item[0].id,
        ))
        by_author = defaultdict(deque)
        for row, card in cards:
            by_author[row.author_id].append((row, card))
        cards = []
        while by_author:
            for author, queued in list(by_author.items()):
                cards.append(queued.popleft())
                if not queued:
                    del by_author[author]
    return {"items": [card for _, card in cards], "next": after + PAGE_SIZE if len(rows) > PAGE_SIZE and after < 1800 else None}


def poll_results(db: Session, row: Moment, author: User, now: datetime) -> dict | None:
    """Count eligible votes in batches. The feed never runs this detail-only tally."""
    query = select(MomentVote.user_id, MomentVote.position).where(MomentVote.moment_id == row.id).order_by(MomentVote.user_id)
    counts = defaultdict(int)
    grants = {grant.user_id: grant for grant in db.scalars(select(MomentAudience)
              .where(MomentAudience.moment_id == row.id))} if row.audience == "selected" else {}
    votes = iter(db.execute(query.execution_options(yield_per=64)))
    while batch := list(islice(votes, 64)):
        peers = Peers(db, author, {uid for uid, _ in batch}, now)
        for uid, pos in batch:
            if peers.visible(row, uid, grants.get(uid)):
                counts[pos] += 1
    if sum(counts.values()) < settings.MOMENT_POLL_MIN_VOTES:
        return None
    return {"total": sum(counts.values()), "counts": dict(counts)}


def details(db: Session, row: Moment, user: User, peers: Peers, grant: MomentAudience | None, now: datetime) -> dict:
    author = user if row.author_id == user.id else peers.people[row.author_id]
    state = db.get(MomentViewerState, (user.id, row.id))
    own_vote = db.get(MomentVote, (row.id, user.id)) if row.kind == "poll" else None
    own_reaction = db.get(MomentReaction, (row.id, user.id))
    media = row.kind == "photo" and db.scalar(select(MomentMedia.id).where(
        MomentMedia.moment_id == row.id, MomentMedia.expires_at > now,
    )) is not None
    relation = peers.relation(row, author.id, grant)
    card = moment_card(row, author, user.id, state=state,
        options=options_by_id(db, [row.id]).get(row.id), vote=own_vote.position if own_vote else None,
        reaction=own_reaction.value if own_reaction else None, relation=relation,
        connected=author.id in peers.matches or bool(peers.campus.get(author.id)), photo=media,
        cutoff=peers.campus.get(author.id, {}).get(relation["id"]) if relation else None)
    if row.kind == "poll" and (author.id == user.id or own_vote):
        card["results"] = poll_results(db, row, author, now)
        card["minimum_votes"] = settings.MOMENT_POLL_MIN_VOTES
    if author.id == user.id:
        card["recipient_ids"] = list(db.scalars(select(MomentAudience.user_id).where(MomentAudience.moment_id == row.id)))
        rows = db.scalars(select(MomentReaction).where(MomentReaction.moment_id == row.id, MomentReaction.value.is_not(None))
                         .order_by(MomentReaction.user_id).limit(24)).all()
        if rows:
            grants = {grant.user_id: grant for grant in db.scalars(select(MomentAudience).where(MomentAudience.moment_id == row.id))}
            followers = Peers(db, author, {item.user_id for item in rows}, now)
            muted_ids = set(db.scalars(select(MomentMute.author_id).where(
                MomentMute.user_id == author.id, MomentMute.author_id.in_([item.user_id for item in rows]),
            )))
            card["private_reactions"] = [
                {"name": followers.people[item.user_id].profile.display_name, "value": item.value}
                for item in rows if item.user_id not in muted_ids and followers.visible(row, item.user_id, grants.get(item.user_id))
                and followers.relation(row, item.user_id, grants.get(item.user_id))
            ]
    return card


def context_ids(db: Session, viewer: User, ids: set[str], now: datetime) -> dict[str, datetime]:
    """Project only authorized Moment links, never a snapshot of conversation context."""
    if not ids or not can_participate(db, viewer):
        return {}
    rows = db.scalars(select(Moment).where(Moment.id.in_(ids), Moment.campus_id == viewer.campus_id,
                                          Moment.status == "active", Moment.expires_at > now)).all()
    peers = Peers(db, viewer, {row.author_id for row in rows if row.author_id != viewer.id}, now)
    grants = grants_for(db, [row.id for row in rows], viewer.id)
    muted_ids = set(db.scalars(select(MomentMute.author_id).where(
        MomentMute.user_id == viewer.id, MomentMute.author_id.in_(peers.people),
    )))
    hidden_ids = set(db.scalars(select(MomentViewerState.moment_id).where(
        MomentViewerState.user_id == viewer.id, MomentViewerState.moment_id.in_(ids), MomentViewerState.hidden.is_(True),
    )))
    allowed = {}
    for row in rows:
        grant = grants.get(row.id)
        if row.author_id == viewer.id or (row.author_id not in muted_ids and row.id not in hidden_ids
                                         and peers.visible(row, row.author_id, grant)):
            end = peers.campus.get(row.author_id, {}).get(grant.campus_request_id) if grant else None
            allowed[row.id] = min(aware(row.expires_at), end) if end else aware(row.expires_at)
    return allowed


def reply_contexts(db: Session, viewer: User, message_ids: list[int], now: datetime, *, campus: bool = False) -> dict:
    if not message_ids:
        return {}
    key = MomentReply.campus_message_id if campus else MomentReply.message_id
    rows = db.execute(select(key, MomentReply.moment_id).where(key.in_(message_ids))).all()
    allowed = (context_ids(db, viewer, {moment_id for _, moment_id in rows if moment_id}, now)
               if rows and availability(db, viewer.campus_id)["campus_moments"] else {})
    return {message_id: {"id": moment_id if moment_id in allowed else None, "expires_at": allowed.get(moment_id)}
            for message_id, moment_id in rows}
