import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from secrets import token_urlsafe
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from nexusrag.config.settings import Settings
from nexusrag.errors import ApiError
from nexusrag.models.identity import RefreshSession, User
from nexusrag.schemas.identity import LoginInput, normalize_email
from nexusrag.security.credentials import dummy_hash, refresh_hash, verify_password
from nexusrag.security.rate_limit import LoginLimiter
from nexusrag.services.audit import record_event
from nexusrag.services.identity import load_user, revoke_sessions

TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{64}")


@dataclass(frozen=True)
class SessionGrant:
    user: User
    token: str
    family_id: UUID
    expires_at: datetime


def unauthorized() -> ApiError:
    return ApiError(401, "authentication_required", "Authentication required.", {"WWW-Authenticate": "Bearer"})


def user_for_session(db: Session, user_id: UUID, family_id: UUID, *, restricted: bool = False) -> User:
    user = load_user(db, user_id, restricted=restricted)
    active_session = select(RefreshSession.family_id).where(
        RefreshSession.family_id == family_id, RefreshSession.user_id == user_id,
        RefreshSession.revoked_at.is_(None), RefreshSession.expires_at > datetime.now(UTC),
    ).exists()
    if user is None or not user.is_active or not db.scalar(select(active_session)):
        raise unauthorized()
    return user


def issue_refresh(db: Session, user: User, family_id: UUID, expires_at: datetime) -> SessionGrant:
    token = token_urlsafe(48)
    db.add(RefreshSession(
        family_id=family_id, user_id=user.id, token_hash=refresh_hash(token), expires_at=expires_at,
    ))
    return SessionGrant(user, token, family_id, expires_at)


def login(
    db: Session, settings: Settings, limiter: LoginLimiter, peer: str, body: LoginInput, request_id: UUID,
) -> SessionGrant:
    try:
        email = normalize_email(body.email)
    except ValueError:
        email = None
    wait = limiter.retry_after(peer, email or body.email.strip().lower())
    if wait:
        record_event(db, request_id, "login_rate_limited", "denied")
        db.commit()
        raise ApiError(429, "login_rate_limited", "Too many login attempts. Try again shortly.", {"Retry-After": str(wait)})

    user = db.scalar(select(User).where(User.email == email).with_for_update()) if email else None
    password_ok = verify_password(user.password_hash if user else dummy_hash(), body.password.get_secret_value())
    if user is None or not user.is_active or not password_ok:
        record_event(db, request_id, "login", "failure", actor_id=user.id if user else None)
        db.commit()
        raise ApiError(401, "invalid_credentials", "Invalid email or password.", {"WWW-Authenticate": "Bearer"})

    grant = issue_refresh(db, user, uuid4(), datetime.now(UTC) + timedelta(seconds=settings.session_ttl_seconds))
    record_event(db, request_id, "login", "success", actor_id=user.id)
    db.commit()
    return grant


def lock_refresh(db: Session, token: str | None) -> tuple[RefreshSession, User] | None:
    if token is None or not TOKEN_PATTERN.fullmatch(token):
        return None
    digest = refresh_hash(token)
    pair = db.execute(
        select(RefreshSession.id, RefreshSession.user_id).where(RefreshSession.token_hash == digest)
    ).one_or_none()
    if pair is None:
        return None
    # Users are locked before sessions everywhere, including deactivation and rotation.
    user = load_user(db, pair.user_id, lock=True)
    session = db.get(RefreshSession, pair.id, with_for_update=True, populate_existing=True)
    return (session, user) if session is not None and user is not None else None


def refresh(db: Session, token: str | None, request_id: UUID) -> SessionGrant:
    locked = lock_refresh(db, token)
    if locked is None:
        raise unauthorized()
    session, user = locked
    now = datetime.now(UTC)
    if session.rotated_at is not None and session.expires_at > now:
        revoke_sessions(db, now, family_id=session.family_id)
        record_event(db, request_id, "refresh_reuse", "denied", actor_id=user.id)
        db.commit()
        raise unauthorized()
    if session.revoked_at is not None or session.expires_at <= now or not user.is_active:
        raise unauthorized()
    session.revoked_at = session.rotated_at = now
    db.flush()
    grant = issue_refresh(db, user, session.family_id, session.expires_at)
    db.commit()
    return grant


def logout(db: Session, token: str | None, request_id: UUID) -> None:
    locked = lock_refresh(db, token)
    if locked is None:
        return
    session, user = locked
    revoke_sessions(db, datetime.now(UTC), family_id=session.family_id)
    record_event(db, request_id, "logout", "success", actor_id=user.id)
    db.commit()
