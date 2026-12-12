import asyncio
import json
import secrets
from time import monotonic
from uuid import uuid4
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, Request, Response, WebSocket, WebSocketDisconnect, status
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.api.v1.matches import _get_user_match
from app.core.config import settings
from app.core.database import get_db
from app.models import BetaInvite, Campus, Profile, RevokedSession, User, VerificationToken
from app.schemas import (
    ForgotPasswordRequest,
    LoginRequest,
    RefreshTokenRequest,
    RegisterRequest,
    ResendVerificationRequest,
    ResetPasswordRequest,
    TokenResponse,
    VerifyEmailRequest,
)
from app.scripts.seed import CORE_STUDENTS, DEMO_PASSWORD, LEGACY_DEMO_EMAIL_DOMAIN, demo_identities
from app.security.deps import (
    account_generation, authenticate_access_token, bearer_scheme, get_current_user, session_digest,
    session_revoked, token_belongs_to_account,
)
from app.security.jwt import create_access_token, create_refresh_token, decode_token
from app.security.passwords import hash_password, verify_password
from app.security.rate_limit import check_rate_limit
from app.services.email_outbox import EmailDeliveryError, email_service, get_email_service
from app.utils.profile_helpers import calculate_age
from app.services.features import availability
from app.websocket.manager import Connection, ws_manager

router = APIRouter(prefix="/auth", tags=["auth"])

DEMO_SIGN_INS = {
    student["handle"]: student["email"]
    for student in CORE_STUDENTS
    if student["handle"] in {"aarav.cse", "ananya.ece"}
}
DEMO_EMAILS = frozenset(demo_identities())



SESSION_COOKIE = "afterclass_session"
SESSION_PATH = "/api/v1/auth"
REFRESH_COOKIE = "afterclass_refresh"
MEDIA_COOKIE = "afterclass_media"
MEDIA_PATH = "/uploads"


def _validate_cookie_csrf(request: Request) -> None:
    """Defense-in-depth CSRF check for cookie-authenticated endpoints."""
    sec_fetch = request.headers.get("sec-fetch-site")
    if sec_fetch == "cross-site":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-site request rejected.")
    origin = request.headers.get("origin")
    if origin:
        allowed_origins = {*settings.cors_origins_list, settings.FRONTEND_URL.rstrip("/")}
        if origin.rstrip("/") not in allowed_origins:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Origin not allowed.")


def _set_media_cookie(request: Request, response: Response, token: str) -> None:
    is_https = request.url.scheme == "https" or (
        settings.ALLOW_PROXY_HEADERS and request.headers.get("x-forwarded-proto") == "https"
    )
    response.set_cookie(
        MEDIA_COOKIE, token, httponly=True, samesite="strict",
        secure=is_https or settings.APP_ENV == "production",
        path=MEDIA_PATH, max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


def _set_browser_cookies(user: User, request: Request, response: Response, tokens: TokenResponse) -> None:
    is_https = request.url.scheme == "https" or (
        settings.ALLOW_PROXY_HEADERS and request.headers.get("x-forwarded-proto") == "https"
    )
    response.set_cookie(
        SESSION_COOKIE, tokens.access_token, httponly=True, samesite="strict",
        secure=is_https or settings.APP_ENV == "production",
        path=SESSION_PATH, max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )
    response.set_cookie(
        REFRESH_COOKIE, tokens.refresh_token, httponly=True, samesite="strict",
        secure=is_https or settings.APP_ENV == "production",
        path=SESSION_PATH, max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
    )
    response.headers["Cache-Control"] = "no-store"
    if user.is_verified:
        _set_media_cookie(request, response, tokens.access_token)


def _start_browser_session(user: User, request: Request, response: Response) -> TokenResponse:
    tokens = _session_tokens(user, uuid4().hex)
    _set_browser_cookies(user, request, response, tokens)
    return tokens


def _browser_refresh_tokens(db: Session, token: str | None) -> tuple[User, TokenResponse] | None:
    payload = decode_token(token or "")
    if not payload or payload.get("type") != "refresh" or not payload.get("sid"):
        return None
    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError):
        return None
    user = db.get(User, user_id)
    if (not user or not user.is_active or user.is_suspended or not user.is_verified
            or payload.get("version", 0) != user.session_version
            or not token_belongs_to_account(user, payload) or session_revoked(db, token or "", payload)):
        return None
    return user, _session_tokens(user, payload["sid"])


def _session_tokens(user: User, session_id: str) -> TokenResponse:
    generation = account_generation(user)
    return TokenResponse(
        access_token=create_access_token(user.id, {"is_admin": user.is_admin, "account_created": generation},
                                         version=user.session_version, session_id=session_id),
        refresh_token=create_refresh_token(user.id, version=user.session_version, session_id=session_id,
                                           account_created=generation),
    )


@router.get("/session")
def browser_session(request: Request, response: Response, db: Session = Depends(get_db)) -> dict:
    response.headers["Cache-Control"] = "no-store"
    _validate_cookie_csrf(request)
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        try:
            user = get_current_user(HTTPAuthorizationCredentials(scheme="Bearer", credentials=token), db)
            if user.is_verified:
                payload = decode_token(token) or {}
                if payload.get("sid"):
                    tokens = _session_tokens(user, payload["sid"])
                    _set_browser_cookies(user, request, response, tokens)
                    return tokens.model_dump()
        except HTTPException:
            pass
    restored = _browser_refresh_tokens(db, request.cookies.get(REFRESH_COOKIE))
    if restored:
        user, tokens = restored
        _set_browser_cookies(user, request, response, tokens)
        return tokens.model_dump()
    response.delete_cookie(SESSION_COOKIE, path=SESSION_PATH)
    response.delete_cookie(REFRESH_COOKIE, path=SESSION_PATH)
    response.delete_cookie(MEDIA_COOKIE, path=MEDIA_PATH)
    return {"access_token": None}


VERIFICATION_PREFIX = "verify."
RECOVERY_PREFIX = "reset."


def _pending_codes(db: Session, user_id: int, prefix: str):
    return db.query(VerificationToken).filter(
        VerificationToken.user_id == user_id,
        VerificationToken.token.startswith(prefix, autoescape=True),
        VerificationToken.used_at.is_(None),
    )


def _consume_code(db: Session, user_id: int, prefix: str, token: str | None, code: str | None) -> bool:
    now = datetime.now(timezone.utc)
    query = _pending_codes(db, user_id, prefix).filter(VerificationToken.expires_at >= now)
    if token:
        query = query.filter(VerificationToken.token == token.strip())
    else:
        query = query.filter(VerificationToken.code == (code or "").strip())
    latest_id = query.with_entities(VerificationToken.id).order_by(VerificationToken.id.desc()).limit(1).scalar()
    if latest_id is None:
        return False
    count = query.filter(VerificationToken.id == latest_id).update({"used_at": now}, synchronize_session=False)
    return count == 1


def _issue_verification(db: Session, user: User, campus: Campus) -> dict:
    now = datetime.now(timezone.utc)
    _pending_codes(db, user.id, VERIFICATION_PREFIX).update({"used_at": now}, synchronize_session=False)

    code = f"{secrets.randbelow(900000) + 100000}"
    token = VERIFICATION_PREFIX + secrets.token_urlsafe(24)
    vt = VerificationToken(
        user_id=user.id,
        code=code,
        token=token,
        expires_at=now + timedelta(minutes=30),
    )
    db.add(vt)
    db.commit()
    verify_url = f"{settings.FRONTEND_URL.rstrip('/')}/verify?email={user.email}&token={token}"
    return get_email_service().send_verification_email(user.email, code, verify_url, campus.short_name)


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    client_ip = request.client.host if request.client else "local"
    check_rate_limit(db, f"register:{client_ip}", max_requests=15, window_seconds=60)

    if not settings.REGISTRATION_ENABLED:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Registration is currently closed.",
        )

    if not payload.age_confirmed_18_plus:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="AfterClass is strictly for adults aged 18 and above.",
        )

    age = calculate_age(payload.birth_date)
    if age < 18:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You must be at least 18 years old to join AfterClass.",
        )

    campus = db.query(Campus).filter(Campus.slug == payload.campus_slug, Campus.is_active == True).first()  # noqa: E712
    if not campus:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Selected campus not found.")

    expected_domain = campus.email_domain.lower()
    email_domain = payload.email.split("@")[-1].lower() if "@" in payload.email else ""
    if email_domain != expected_domain and not email_domain.endswith(f".{expected_domain}"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Please use your institutional {campus.short_name} email (@{campus.email_domain}).",
        )
    allowed_domains = settings.allowed_campus_domains_set
    if allowed_domains and email_domain not in allowed_domains:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This institutional email domain is not enabled for the current beta.",
        )

    # Serialize closed-beta capacity & invite redemption atomically
    if (settings.BETA_INVITE_ONLY or settings.BETA_MAX_USERS > 0) and db.get_bind().dialect.name == "sqlite":
        db.commit()
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")

    if settings.BETA_MAX_USERS > 0:
        current_count = db.query(User).filter(User.is_active.is_(True), User.is_admin.is_(False)).count()
        if current_count >= settings.BETA_MAX_USERS:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Closed beta capacity has been reached.",
            )

    if settings.BETA_INVITE_ONLY:
        submitted = (payload.invite_code or "").strip()
        if not submitted:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="A valid closed-beta invitation code is required.",
            )
        invite = db.query(BetaInvite).filter(BetaInvite.code == submitted).first()
        if invite is None:
            env_map = settings.beta_invite_codes_map
            matched_code = next(
                (allowed for allowed in env_map if secrets.compare_digest(submitted, allowed)),
                None,
            )
            if matched_code is not None:
                invite = BetaInvite(code=matched_code, max_uses=env_map[matched_code], used_count=0, is_active=True)
                db.add(invite)
                db.flush()
        now_utc = datetime.now(timezone.utc)
        exp = (
            invite.expires_at.replace(tzinfo=timezone.utc)
            if invite and invite.expires_at and invite.expires_at.tzinfo is None
            else (invite.expires_at if invite else None)
        )
        if (
            not invite
            or not invite.is_active
            or (exp is not None and exp < now_utc)
            or invite.used_count >= invite.max_uses
        ):
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid, expired, or exhausted beta invitation code.",
            )
        invite.used_count += 1

    if db.query(User).filter(User.email == payload.email).first():
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")

    if db.query(Profile).filter(Profile.handle == payload.handle).first():
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This campus handle is already taken.")

    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
        campus_id=campus.id,
        is_verified=False,
        birth_date=payload.birth_date,
        age_verified_18_plus=True,
    )
    db.add(user)
    db.flush()

    profile = Profile(
        user_id=user.id,
        handle=payload.handle,
        display_name=payload.display_name.strip(),
        gender=payload.gender,
        interested_in_json=["all"],
        department=payload.department.strip(),
        degree_level=payload.degree_level.strip(),
        graduation_year=payload.graduation_year,
        bio="",
        intent="open_to_anything",
        prompts_json=[],
        interests_json=[],
        photos_json=[],
        onboarding_completed=False,
    )
    db.add(profile)
    db.commit()
    db.refresh(user)

    try:
        outbox_record = _issue_verification(db, user, campus)
    except EmailDeliveryError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Account created, but verification email delivery is temporarily unavailable.",
        )
    return {
        "message": (
            "Account created. Your verification code was written to the local outbox."
            if settings.is_development
            else "Account created. Please check your institutional email for your verification code."
        ),
        "email": user.email,
        "campus": campus.short_name,
        "dev_outbox_id": outbox_record["id"] if settings.DEBUG else None,
    }


@router.post("/verify", response_model=TokenResponse)
def verify_email(payload: VerifyEmailRequest, request: Request, response: Response, db: Session = Depends(get_db)) -> TokenResponse:
    email = payload.email.strip().lower()
    client_ip = request.client.host if request.client else "local"
    check_rate_limit(db, f"verify:{client_ip}:{email}", max_requests=10, window_seconds=300)

    if not payload.code and not payload.token:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Verification code or token is required.")

    user = db.query(User).filter(User.email == email).first()
    if not user or not user.is_active or user.is_verified:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired verification code.")

    if not _consume_code(db, user.id, VERIFICATION_PREFIX, payload.token, payload.code):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired verification code.")

    user.is_verified = True
    db.commit()

    return _start_browser_session(user, request, response)


@router.post("/resend")
def resend_verification(payload: ResendVerificationRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    email = payload.email.strip().lower()
    client_ip = request.client.host if request.client else "local"
    check_rate_limit(db, f"resend:{client_ip}:{email}", max_requests=5, window_seconds=120)

    user = db.query(User).filter(User.email == email).first()
    if user and not user.is_verified and user.is_active:
        try:
            _issue_verification(db, user, user.campus)
        except EmailDeliveryError:
            # The SMTP adapter records delivery failures. Keep the public response uniform.
            pass

    return {
        "message": (
            "If an unverified account exists for that email, a new verification code has been sent to the local outbox."
            if settings.is_development
            else "If an unverified account exists for that email, a new verification code has been sent."
        )
    }


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)) -> TokenResponse:
    email = payload.email.strip().lower()
    client_ip = request.client.host if request.client else "local"
    check_rate_limit(db, f"login:{client_ip}:{email}", max_requests=20, window_seconds=60)

    user = db.query(User).filter(User.email == email).first()
    demo_password_disabled = (
        settings.APP_ENV != "development" and email in DEMO_EMAILS and payload.password == DEMO_PASSWORD
    )
    if demo_password_disabled or not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid institutional email or password.",
        )
    if not user.is_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Please verify your institutional email before signing in.",
        )
    if user.is_suspended:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Account suspended: {user.suspension_reason or 'Policy violation'}",
        )

    return _start_browser_session(user, request, response)


@router.post("/dev-demo/{handle}", response_model=TokenResponse, include_in_schema=False)
def dev_demo_login(handle: str, request: Request, response: Response, db: Session = Depends(get_db)) -> TokenResponse:
    email = DEMO_SIGN_INS.get(handle)
    if settings.APP_ENV != "development" or not email:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Demo sign-in is unavailable.")
    if not db.query(User.id).filter(User.email == email).first():
        email = f"{handle}@{LEGACY_DEMO_EMAIL_DOMAIN}"
    return login(LoginRequest(email=email, password=DEMO_PASSWORD), request, response, db)


@router.post("/refresh", response_model=TokenResponse)
def refresh_token(payload: RefreshTokenRequest, request: Request, response: Response,
                  db: Session = Depends(get_db)) -> TokenResponse:
    decoded = decode_token(payload.refresh_token)
    if not decoded or decoded.get("type") != "refresh" or not decoded.get("sid"):
        raise HTTPException(status_code=401, detail="Invalid refresh token.")
    if session_revoked(db, payload.refresh_token, decoded):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token.")
    user = db.query(User).filter(User.id == int(decoded["sub"]), User.is_active == True).first()  # noqa: E712
    if (not user or user.is_suspended or decoded.get("version", 0) != user.session_version
            or not token_belongs_to_account(user, decoded)):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account unavailable.")

    tokens = _session_tokens(user, decoded["sid"])
    cookie_refresh = request.cookies.get(REFRESH_COOKIE)
    cookie_session = decode_token(request.cookies.get(SESSION_COOKIE, ""))
    if cookie_refresh == payload.refresh_token and cookie_session and cookie_session.get("sid") == decoded["sid"]:
        _set_browser_cookies(user, request, response, tokens)
    return tokens


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> dict:
    _validate_cookie_csrf(request)
    response.delete_cookie(SESSION_COOKIE, path=SESSION_PATH)
    response.delete_cookie(REFRESH_COOKIE, path=SESSION_PATH)
    response.delete_cookie(MEDIA_COOKIE, path=MEDIA_PATH)
    tokens = {credentials.credentials if credentials else None, request.cookies.get(SESSION_COOKIE)}
    for token in tokens - {None}:
        if db.get_bind().dialect.name == "sqlite":
            db.connection().exec_driver_sql("BEGIN IMMEDIATE")
        try:
            user = authenticate_access_token(token, db)
        except HTTPException:
            db.rollback()
            continue
        payload = decode_token(token)
        digest = session_digest(token, payload or {})
        if not db.query(RevokedSession.id).filter_by(token_hash=digest).first():
            db.add(RevokedSession(token_hash=digest, user_id=user.id))
            db.commit()
        await ws_manager.close_session(user.id, digest)
    refresh = request.cookies.get(REFRESH_COOKIE)
    refresh_payload = decode_token(refresh or "")
    if refresh and refresh_payload and refresh_payload.get("type") == "refresh" and refresh_payload.get("sid"):
        try:
            refresh_user_id = int(refresh_payload["sub"])
            digest = session_digest(refresh, refresh_payload)
            if not db.query(RevokedSession.id).filter_by(token_hash=digest).first():
                db.add(RevokedSession(token_hash=digest, user_id=refresh_user_id))
                db.commit()
            await ws_manager.close_session(refresh_user_id, digest)
        except (KeyError, TypeError, ValueError):
            db.rollback()
    return {"ok": True}


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    email = payload.email.strip().lower()
    client_ip = request.client.host if request.client else "local"
    check_rate_limit(db, f"forgot:{client_ip}:{email}", max_requests=5, window_seconds=120)

    user = db.query(User).filter(User.email == email).first()
    if user and user.is_active:
        now = datetime.now(timezone.utc)
        _pending_codes(db, user.id, RECOVERY_PREFIX).update({"used_at": now}, synchronize_session=False)
        code = f"{secrets.randbelow(900000) + 100000}"
        token = RECOVERY_PREFIX + secrets.token_urlsafe(24)
        vt = VerificationToken(
            user_id=user.id,
            code=code,
            token=token,
            expires_at=now + timedelta(minutes=30),
        )
        db.add(vt)
        db.commit()
        reset_url = f"{settings.FRONTEND_URL.rstrip('/')}/reset-password?email={user.email}&token={token}"
        try:
            get_email_service().send_password_reset_email(user.email, code, reset_url)
        except EmailDeliveryError:
            # The SMTP adapter records delivery failures. Keep the public response uniform.
            pass

    return {
        "message": (
            "If an account exists for that email, a reset code has been sent to the local outbox."
            if settings.is_development
            else "If an account exists for that email, a reset code has been sent."
        )
    }


@router.post("/reset-password")
async def reset_password(payload: ResetPasswordRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    email = payload.email.strip().lower()
    client_ip = request.client.host if request.client else "local"
    check_rate_limit(db, f"reset:{client_ip}:{email}", max_requests=10, window_seconds=300)

    if not payload.code and not payload.token:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reset code or token is required.")

    user = db.query(User).filter(User.email == email).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset code.")

    if not _consume_code(db, user.id, RECOVERY_PREFIX, payload.token, payload.code):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset code.")

    user.password_hash = hash_password(payload.new_password)
    user.session_version += 1
    db.commit()
    await ws_manager.close_invalid(user.id)
    return {"message": "Password updated successfully. You can now sign in."}


@router.get("/dev-outbox")
def dev_outbox(email: str | None = None) -> list[dict]:
    """Local development helper to inspect verification codes in storage/email_outbox."""
    if settings.APP_ENV != "development":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not available outside development.")
    return email_service.list_emails(to_email=email, limit=15)



@router.websocket("/ws")
async def session_socket(socket: WebSocket, db: Session = Depends(get_db)) -> None:
    allowed_origins = {*settings.cors_origins_list, settings.FRONTEND_URL.rstrip("/")}
    token = socket.cookies.get(SESSION_COOKIE)
    if socket.headers.get("origin") not in allowed_origins or socket.scope["query_string"] or not token:
        await socket.close(code=4401)
        return

    def verified_id() -> int | None:
        try:
            user = authenticate_access_token(token, db)
            return user.id if user.is_verified else None
        except HTTPException:
            return None
        finally:
            db.rollback()

    user_id = verified_id()
    if user_id is None:
        await socket.close(code=4401)
        return
    digest = session_digest(token, decode_token(token) or {})
    campus_id = db.get(User, user_id).campus_id
    db.rollback()

    def socket_features():
        try:
            return availability(db, campus_id)
        finally:
            db.rollback()

    await ws_manager.connect(user_id, socket, Connection(digest, lambda: verified_id() == user_id, campus_id, socket_features))
    last_typing = -float("inf")
    try:
        while True:
            try:
                frame = await asyncio.wait_for(socket.receive(), timeout=15)
                if frame["type"] == "websocket.disconnect":
                    break
                raw = frame.get("text")
            except TimeoutError:
                raw = ""
            if verified_id() != user_id:
                await ws_manager.close(user_id, socket)
                return
            if not raw or len(raw) > 256:
                continue
            try:
                event = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(event, dict):
                continue
            if event.get("type") == "ping":
                await socket.send_json({"type": "pong"})
                continue
            if event.get("type") != "typing":
                continue
            match_id = event.get("match_id")
            if type(match_id) is not int or not 0 < match_id < 2**63 or monotonic() - last_typing < 2:
                continue
            last_typing = monotonic()
            try:
                match = _get_user_match(db, match_id, user_id)
                other_id = match.user2_id if match.user1_id == user_id else match.user1_id
            except HTTPException:
                continue
            finally:
                db.rollback()
            await ws_manager.send_to_user(other_id, "typing", {"match_id": match_id})
    except (WebSocketDisconnect, RuntimeError):
        pass
    finally:
        ws_manager.disconnect(user_id, socket)
