from app.models.models import (
    Activity,
    ActivityParticipant,
    AdminAuditLog,
    BetaInvite,
    BlindMatchMessage,
    BlindMatchQueue,
    BlindMatchSession,
    Block,
    Campus,
    Match,
    Message,
    Notification,
    PhotoVerificationRequest,
    Profile,
    RateLimitEntry,
    Report,
    RevokedSession,
    SecretCrush,
    Swipe,
    User,
    VerificationToken,
    WeeklyPick,
)

from app.models import campus_hub  # register campus hub tables in Base.metadata
from app.models import chat  # register conversation tables in Base.metadata
from app.models import games  # register game tables in Base.metadata
from app.models import double_dates  # register Double Dates tables in Base.metadata
from app.models import moments  # register Campus Moments tables in Base.metadata
from app.models import experiences  # register shared music and date tables in Base.metadata
from app.models import feature_flags  # register release controls in Base.metadata

__all__ = [
    "Activity",
    "ActivityParticipant",
    "AdminAuditLog",
    "BetaInvite",
    "BlindMatchMessage",
    "BlindMatchQueue",
    "BlindMatchSession",
    "Block",
    "Campus",
    "Match",
    "Message",
    "Notification",
    "PhotoVerificationRequest",
    "Profile",
    "RateLimitEntry",
    "Report",
    "RevokedSession",
    "SecretCrush",
    "Swipe",
    "User",
    "VerificationToken",
    "WeeklyPick",
]
