"""Retirement, moderation notices and content-free Moment invalidation."""
from datetime import datetime, timedelta
from itertools import islice

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Notification, Swipe, User
from app.models.chat import ConversationSettings
from app.models.moments import (
    Moment, MomentAudience, MomentMedia, MomentMute, MomentNotice, MomentOption, MomentPreference, MomentReaction,
    MomentReport, MomentViewerState, MomentVote,
)
from app.services.chat import aware
from app.services.moments import Peers, account_open, anonymous_players, can_participate, context_ids, live
from app.services.notifications import add_notification, preferences
from app.websocket.manager import ws_manager


def discard_notices(db: Session, scope) -> None:
    ids = select(MomentNotice.notification_id).where(scope)
    db.execute(delete(Notification).where(Notification.id.in_(ids)).execution_options(synchronize_session=False))


def moment_notice(db: Session, row: Moment, recipient: User, actor_id: int | None, kind: str, title: str, *,
                  link: str = "/moments", message_id: int | None = None) -> Notification | None:
    if actor_id and db.get(MomentMute, (recipient.id, actor_id)):
        return None
    existing = db.scalar(select(MomentNotice.notification_id).where(
        MomentNotice.moment_id == row.id, MomentNotice.kind == kind, MomentNotice.actor_id == actor_id,
    ).limit(1))
    if existing:
        return None
    notice = add_notification(db, Notification(user_id=recipient.id, type="moment", title=title,
        body="Open AfterClass to see the update.", link=link, chat_message_id=message_id))
    if notice:
        db.flush()
        db.add(MomentNotice(notification_id=notice.id, moment_id=row.id, actor_id=actor_id, kind=kind))
    return notice


def allowed_notices(db: Session, user: User, ids: list[int], now) -> dict[int, datetime | None]:
    prefs = preferences(user.profile)
    if not ids or not prefs["moment"]:
        return {}
    scope = db.execute(select(MomentNotice, Moment).join(Moment, Moment.id == MomentNotice.moment_id)
        .where(MomentNotice.notification_id.in_(ids), Moment.author_id == user.id)).all()
    if not scope:
        return {}
    allowed = {entry.notification_id: None for entry, _ in scope if entry.kind == "moderation"}
    if not can_participate(db, user):
        return allowed
    actor_ids = {entry.actor_id for entry, _ in scope if entry.actor_id is not None}
    peers = Peers(db, user, actor_ids, now)
    quiet_matches = set(db.scalars(select(ConversationSettings.match_id).where(
        ConversationSettings.user_id == user.id, ConversationSettings.match_id.in_(peers.matches.values()),
        or_(ConversationSettings.muted.is_(True), ConversationSettings.archived.is_(True)),
    )))
    preference = db.get(MomentPreference, user.id)
    muted_ids = set(db.scalars(select(MomentMute.author_id).where(
        MomentMute.user_id == user.id, MomentMute.author_id.in_(actor_ids),
    )))
    grants = {(grant.moment_id, grant.user_id): grant for grant in db.scalars(select(MomentAudience).where(
        MomentAudience.moment_id.in_([row.id for _, row in scope]),
    ))}
    likes = {(swipe.from_user_id, swipe.liked_item_ref) for swipe in db.scalars(select(Swipe).where(
        Swipe.from_user_id.in_(actor_ids), Swipe.to_user_id == user.id, Swipe.liked_item_type == "moment",
        Swipe.action.in_(("like", "super_note")),
    ))}
    reaction_keys = {(r.moment_id, r.user_id) for r in db.scalars(select(MomentReaction).where(
        MomentReaction.moment_id.in_([row.id for _, row in scope]), MomentReaction.value.is_not(None),
    ))}
    hidden = {(r.moment_id, r.user_id) for r in db.scalars(select(MomentViewerState).where(
        MomentViewerState.moment_id.in_([row.id for _, row in scope]), MomentViewerState.hidden.is_(True),
    ))}
    for entry, row in scope:
        if not live(row, now):
            continue
        uid = entry.actor_id
        if entry.kind == "poll" and uid is None:
            if preference and preference.poll_updates:
                allowed[entry.notification_id] = aware(row.expires_at)
            continue
        grant = grants.get((row.id, uid))
        if not uid or uid in muted_ids or (row.id, uid) in hidden or not peers.visible(row, uid, grant):
            continue
        if entry.kind == "like" and (uid, row.id) not in likes:
            continue
        relation = peers.relation(row, uid, grant)
        if entry.kind == "reaction" and (row.id, uid) not in reaction_keys:
            continue
        if entry.kind in {"reaction", "reply"}:
            if not relation or (relation["kind"] == "match" and (not prefs["message"] or relation["id"] in quiet_matches)
                                or relation["kind"] == "campus" and not prefs["activity"]):
                continue
        end = peers.campus.get(uid, {}).get(grant.campus_request_id) if grant else None
        allowed[entry.notification_id] = min(aware(row.expires_at), end) if end else aware(row.expires_at)
    return allowed


def conversation_alert_allowed(db: Session, recipient: User, sender: int, match_id: int | None = None) -> bool:
    if not can_participate(db, recipient) or db.get(MomentMute, (recipient.id, sender)):
        return False
    if match_id is None:
        return preferences(recipient.profile)["activity"]
    state = db.get(ConversationSettings, (match_id, recipient.id))
    return preferences(recipient.profile)["message"] and not (state and (state.muted or state.archived))


def audience_targets(db: Session, row: Moment, now, *, voters_only: bool = False) -> set[int]:
    author = db.get(User, row.author_id)
    targets = {row.author_id}
    ids = ws_manager.online_users() - targets
    preference = db.get(MomentPreference, row.author_id)
    if not ids or not account_open(author) or preference and not preference.enabled:
        return targets
    grants = {grant.user_id: grant for grant in db.scalars(select(MomentAudience).where(
        MomentAudience.moment_id == row.id,
    ))} if row.audience == "selected" else {}
    people = iter(sorted(ids))
    while batch := set(islice(people, 64)):
        batch -= anonymous_players(db, batch)
        if voters_only and batch:
            batch = set(db.scalars(select(MomentVote.user_id).where(
                MomentVote.moment_id == row.id, MomentVote.user_id.in_(batch),
            )))
        if not batch:
            continue
        peers = Peers(db, author, batch, now)
        hidden = set(db.scalars(select(MomentViewerState.user_id).where(
            MomentViewerState.moment_id == row.id, MomentViewerState.user_id.in_(batch), MomentViewerState.hidden.is_(True),
        )))
        muted = set(db.scalars(select(MomentMute.user_id).where(
            MomentMute.author_id == author.id, MomentMute.user_id.in_(batch),
        )))
        targets.update(uid for uid in batch - hidden - muted if peers.visible(row, uid, grants.get(uid)))
    return targets


def author_targets(db: Session, author_id: int, now) -> set[int]:
    targets = {author_id}
    for row in db.scalars(select(Moment).where(Moment.author_id == author_id, Moment.status == "active",
                                             Moment.expires_at > now).limit(12)):
        targets.update(audience_targets(db, row, now))
    return targets


async def signals(ids: set[int], *, revoke: bool = False, notice: bool = False) -> None:
    for uid in ids:
        await ws_manager.send_to_user(uid, "moment_access_changed" if revoke else "moment_changed", {})
        if revoke or notice:
            await ws_manager.send_to_user(uid, "notification", {})


def close_moment(db: Session, row: Moment, now, status: str) -> None:
    archive = db.get(MomentPreference, row.author_id)
    row.status = status
    row.closed_at = aware(row.expires_at) if status == "expired" else now
    if status != "expired" or not archive or not archive.archive or row.closed_at <= now - timedelta(days=settings.MOMENT_ARCHIVE_DAYS):
        row.text = ""
    row.content = {}
    discard_notices(db, MomentNotice.moment_id == row.id)
    for model in (MomentMedia, MomentOption, MomentReaction, MomentViewerState, MomentAudience):
        db.execute(delete(model).where(model.moment_id == row.id).execution_options(synchronize_session=False))


def purge_moments(db: Session, now) -> tuple[dict, set[int]]:
    expired = list(db.scalars(select(Moment).where(Moment.status == "active", Moment.expires_at <= now)
                            .order_by(Moment.expires_at).limit(200)))
    targets = set()
    for row in expired:
        targets.update(audience_targets(db, row, now))
        close_moment(db, row, now, "expired")
    cutoff = now - timedelta(days=settings.MOMENT_ARCHIVE_DAYS)
    doomed = select(Moment.id).where(Moment.closed_at < cutoff).order_by(Moment.closed_at).limit(200)
    doomed_ids = list(db.scalars(doomed))
    if doomed_ids:
        discard_notices(db, MomentNotice.moment_id.in_(doomed_ids))
        db.execute(delete(Moment).where(Moment.id.in_(doomed_ids)))
    photo_count = db.execute(delete(MomentMedia).where(MomentMedia.expires_at <= now)).rowcount
    evidence_count = db.execute(delete(MomentReport).where(MomentReport.expires_at <= now)).rowcount
    return {"moments_expired": len(expired), "moments_pruned": len(doomed_ids),
            "moment_media_pruned": photo_count, "moment_evidence_pruned": evidence_count}, targets


def discard_account_notices(db: Session, uid: int) -> None:
    discard_notices(db, or_(MomentNotice.actor_id == uid,
        MomentNotice.moment_id.in_(select(Moment.id).where(Moment.author_id == uid))))


def archive_rows(db: Session, user_id: int, now, after: int = 0) -> list[dict]:
    preference = db.get(MomentPreference, user_id)
    if not preference or not preference.archive:
        return []
    cutoff = now - timedelta(days=settings.MOMENT_ARCHIVE_DAYS)
    rows = db.scalars(select(Moment).where(Moment.author_id == user_id,
        Moment.status.in_(("active", "expired")), Moment.expires_at <= now, Moment.expires_at > cutoff,
        Moment.text != "",
    ).order_by(Moment.expires_at.desc()).offset(after).limit(30))
    return [{"id": row.id, "kind": row.kind, "category": row.category, "text": row.text,
             "expired_at": aware(row.expires_at)} for row in rows]


def export_moments(db: Session, user: User, now) -> dict:
    authored = []
    for row in db.scalars(select(Moment).where(Moment.author_id == user.id, Moment.status == "active",
                                             Moment.expires_at > now).limit(12)):
        card = {"id": row.id, "kind": row.kind, "audience": row.audience, "category": row.category, "text": row.text,
                "content": row.content, "created_at": aware(row.created_at), "expires_at": aware(row.expires_at)}
        if row.kind == "photo" and can_participate(db, user):
            card["photo"] = f"/uploads/moments/{row.id}/photo"
        if row.kind == "poll":
            card["options"] = [entry.label for entry in db.scalars(select(MomentOption)
                               .where(MomentOption.moment_id == row.id).order_by(MomentOption.position))]
        if row.audience == "selected":
            card["recipient_ids"] = list(db.scalars(select(MomentAudience.user_id).where(MomentAudience.moment_id == row.id)))
        authored.append(card)
    # The export includes only the owner's interactions and currently authorized references.
    activity = {}
    for model, key in ((MomentViewerState, "view_state"), (MomentVote, "votes"), (MomentReaction, "reactions")):
        entries = db.scalars(select(model).join(Moment, Moment.id == model.moment_id)
            .where(model.user_id == user.id, Moment.status == "active", Moment.expires_at > now)
            .order_by(Moment.created_at.desc()).limit(100)).all()
        allowed = context_ids(db, user, {row.moment_id for row in entries}, now)
        activity[key] = [
            {"moment_id": row.moment_id,
             **({"seen": row.seen, "saved": row.saved, "hidden": row.hidden} if model is MomentViewerState
                else {"position": row.position} if model is MomentVote else {"value": row.value})}
            for row in entries if row.moment_id in allowed or model is MomentViewerState and row.hidden
        ]
    preference = db.get(MomentPreference, user.id)
    return {"authored": authored, "archive": archive_rows(db, user.id, now),
            "settings": {"enabled": not preference or preference.enabled, "archive": bool(preference and preference.archive),
                         "poll_updates": bool(preference and preference.poll_updates)},
            **activity}
