from sqlalchemy.orm import Session

from app.models import Notification, Profile, User
from app.websocket.manager import ws_manager

CATEGORIES = ("match", "secret_crush", "message", "activity", "conversation_reminder", "game", "double_date", "moment", "experience")
PREFERENCES_KEY = "_notification_preferences"


def preferences(profile: Profile | None) -> dict[str, bool]:
    stored = (profile.personality_json or {}).get(PREFERENCES_KEY, {}) if profile else {}
    return {category: stored.get(category, category != "conversation_reminder") for category in CATEGORIES}


def add_notification(db: Session, notice: Notification) -> Notification | None:
    recipient = db.get(User, notice.user_id)
    if not recipient or not preferences(recipient.profile).get(notice.type, True):
        return None
    db.add(notice)
    return notice


async def push_notification(notif: Notification) -> None:
    # Authenticated inbox reads provide the payload. The socket only invalidates it.
    await ws_manager.send_to_user(notif.user_id, "notification", {})
