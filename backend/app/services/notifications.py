from sqlalchemy.orm import Session

from app.models import Notification
from app.websocket.manager import ws_manager


async def create_and_push_notification(
    db: Session,
    user_id: int,
    notif_type: str,
    title: str,
    body: str,
    link: str | None = None,
) -> Notification:
    notif = Notification(
        user_id=user_id,
        type=notif_type,
        title=title,
        body=body,
        link=link,
    )
    db.add(notif)
    db.commit()
    db.refresh(notif)

    await push_notification(notif)
    return notif


async def push_notification(notif: Notification) -> None:
    await ws_manager.send_to_user(
        notif.user_id,
        "notification",
        {
            "id": notif.id,
            "type": notif.type,
            "title": notif.title,
            "body": notif.body,
            "link": notif.link,
            "is_read": notif.is_read,
            "created_at": notif.created_at.isoformat(),
        },
    )
