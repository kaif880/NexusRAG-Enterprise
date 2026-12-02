from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from nexusrag.config.settings import Settings
from nexusrag.errors import ApiError
from nexusrag.models.identity import RefreshSession, User
from nexusrag.repositories.database import Database
from nexusrag.security.credentials import read_access_token
from nexusrag.security.permissions import Permission, grant_permissions
from nexusrag.services.audit import record_event
from nexusrag.services.authentication import unauthorized
from nexusrag.services.identity import load_user, lock_admin_changes

bearer = HTTPBearer(auto_error=False)


def get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    if not settings.auth_enabled:
        raise ApiError(503, "identity_unavailable", "Authentication is not configured.")
    return settings


def get_session(request: Request) -> Iterator[Session]:
    database: Database | None = request.app.state.database
    if database is None:
        raise ApiError(503, "database_unavailable", "The database is unavailable.")
    with database.sessions() as db:
        yield db


Db = Annotated[Session, Depends(get_session)]
AuthSettings = Annotated[Settings, Depends(get_settings)]


def request_id(request: Request) -> UUID:
    return UUID(request.state.request_id)


def require_cookie_origin(request: Request, settings: AuthSettings, db: Db) -> None:
    if (
        request.headers.get("origin") not in settings.frontend_origins
        or request.headers.get("x-csrf-protection") != "1"
    ):
        record_event(db, request_id(request), "cookie_origin_denied", "denied")
        db.commit()
        raise ApiError(403, "request_origin_denied", "This request origin is not permitted.")


def get_current_user(
    settings: AuthSettings, db: Db,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Security(bearer)],
) -> User:
    decoded = read_access_token(settings, credentials.credentials) if credentials else None
    if decoded is None:
        raise unauthorized()
    user_id, family_id = decoded
    user = load_user(db, user_id)
    if user is None or not user.is_active:
        raise unauthorized()
    active_session = db.scalar(select(exists().where(
        RefreshSession.family_id == family_id, RefreshSession.user_id == user_id,
        RefreshSession.revoked_at.is_(None), RefreshSession.expires_at > datetime.now(UTC),
    )))
    if not active_session:
        raise unauthorized()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_permission(permission: Permission, *, mutation: bool = False):
    def enforce(request: Request, db: Db, user: CurrentUser) -> User:
        if mutation:
            lock_admin_changes(db)
            refreshed = load_user(db, user.id)
            if refreshed is None or not refreshed.is_active:
                raise unauthorized()
            user = refreshed
        if permission not in grant_permissions([role.code for role in user.roles]):
            record_event(db, request_id(request), "permission_denied", "denied", actor_id=user.id)
            db.commit()
            raise ApiError(403, "permission_denied", "You do not have permission to perform this operation.")
        return user
    return enforce
