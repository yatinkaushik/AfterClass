from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.models.double_dates import GroupHide, GroupMessage, GroupReaction, GroupVoice
from app.services.chat import aware
from app.services.double_dates import bounded_id, unavailable


def hidden(viewer: int):
    return exists().where(GroupHide.message_id == GroupMessage.id, GroupHide.user_id == viewer)


def message(db: Session, gid: str, mid: int, viewer: int) -> GroupMessage:
    if bounded_id(mid):
        item = db.scalar(select(GroupMessage).where(
            GroupMessage.id == mid, GroupMessage.group_id == gid, ~hidden(viewer),
        ))
        if item:
            return item
    raise unavailable()


def message_outputs(db: Session, room, items: list[GroupMessage], viewer: int, now) -> list[dict]:
    if not items:
        return []
    ids = [r.id for r in items if not r.withdrawn_at]
    referenced = [r.reply_to_id for r in items if r.reply_to_id and not r.withdrawn_at]
    replies = {r.id: r for r in db.scalars(select(GroupMessage).where(
        GroupMessage.id.in_(referenced), GroupMessage.group_id == room.group.id, ~hidden(viewer),
        GroupMessage.withdrawn_at.is_(None),
    ))} if referenced else {}
    voices = dict(db.execute(select(GroupVoice.message_id, GroupVoice.duration_ms).where(
        GroupVoice.message_id.in_(ids), GroupVoice.expires_at > now,
    )).all())
    reactions = {}
    for mid, actor, emoji in db.execute(select(GroupReaction.message_id, GroupReaction.user_id, GroupReaction.emoji)
                                       .where(GroupReaction.message_id.in_(ids), GroupReaction.user_id.in_(room.seats))):
        counts = reactions.setdefault(mid, {})
        item = counts.setdefault(emoji, {"emoji": emoji, "count": 0, "mine": False})
        item["count"] += 1
        item["mine"] |= actor == viewer
    output = []
    for row in items:
        deleted = row.withdrawn_at is not None
        original = replies.get(row.reply_to_id)
        quote = None
        if row.reply_to_id and not deleted:
            quote = {"id": row.reply_to_id, "available": bool(original)}
            if original:
                quote["name"] = room.people.users[original.sender_id].profile.display_name
                quote["text"] = original.content[:140] if original.kind == "text" else "Voice message"
        output.append({
            "id": row.id, "sender": row.sender_id, "mine": row.sender_id == viewer, "kind": row.kind,
            "content": row.content if not deleted else "", "deleted": deleted,
            "created_at": aware(row.created_at), "edited": bool(row.edited_at and not deleted), "reply": quote,
            "duration_ms": voices.get(row.id),
            "voice_url": f"/uploads/double-dates/voice/{room.group.id}/{row.id}" if row.id in voices else None,
            "reactions": list(reactions.get(row.id, {}).values()),
        })
    return output
