from datetime import datetime, timedelta, timezone
import hashlib
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import RevokedSession, User
from app.security.jwt import decode_token

bearer_scheme = HTTPBearer(auto_error=False)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def session_digest(token: str, payload: dict) -> str:
    session_id = payload.get("sid")
    return hash_token(f"session:{session_id}") if session_id else hash_token(token)


def session_revoked(db: Session, token: str, payload: dict) -> bool:
    return db.query(RevokedSession.id).filter_by(token_hash=session_digest(token, payload)).first() is not None


def account_generation(user: User) -> str:
    created = user.created_at
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    return created.astimezone(timezone.utc).isoformat(timespec="microseconds")


def token_belongs_to_account(user: User, payload: dict) -> bool:
    generation = account_generation(user)
    if "account_created" in payload:
        return payload["account_created"] == generation
    # Older sessions can be restored, but must predate neither a reused ID nor
    # its ambiguous creation second.
    issued = payload.get("iat")
    return isinstance(issued, int) and issued > int(datetime.fromisoformat(generation).timestamp())


def authenticate_access_token(token: str, db: Session) -> User:
    payload = decode_token(token)
    if not payload or payload.get("type") != "access":
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    if session_revoked(db, token, payload):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session has been signed out",
        )
    try:
        user_id = int(payload["sub"])
    except (KeyError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token subject",
        )

    user = db.query(User).filter(User.id == user_id).first()
    if (not user or not user.is_active or payload.get("version", 0) != user.session_version
            or not token_belongs_to_account(user, payload)):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive",
        )
    if user.is_suspended:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Account suspended: {user.suspension_reason or 'Policy violation'}",
        )

    return user


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or not credentials.credentials:
        raise HTTPException(status_code=401, detail="Authentication required")
    user = authenticate_access_token(credentials.credentials, db)
    now = datetime.now(timezone.utc)
    last_active = user.last_active_at
    if last_active.tzinfo is None:
        last_active = last_active.replace(tzinfo=timezone.utc)
    if now - last_active >= timedelta(minutes=5):
        user.last_active_at = now
    db.commit()
    return user


def get_current_verified_user(current_user: User = Depends(get_current_user)) -> User:
    if not current_user.is_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Institutional email verification required",
        )
    return current_user


def get_current_admin_user(current_user: User = Depends(get_current_verified_user)) -> User:
    if not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required",
        )
    return current_user
