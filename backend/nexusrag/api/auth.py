from datetime import UTC, datetime
from math import ceil

from fastapi import APIRouter, Depends, Request, Response

from nexusrag.api.dependencies import AuthSettings, CurrentUser, Db, request_id, require_cookie_origin
from nexusrag.api.errors import error_response
from nexusrag.config.settings import Settings
from nexusrag.errors import ApiError
from nexusrag.schemas.identity import LoginInput, Profile, SessionView
from nexusrag.security.credentials import create_access_token
from nexusrag.services import authentication
from nexusrag.services.authentication import SessionGrant
from nexusrag.services.identity import profile

router = APIRouter(prefix="/auth", tags=["Authentication"])
COOKIE_PATH = "/api/v1/auth"


def write_session(response: Response, settings: Settings, grant: SessionGrant) -> SessionView:
    response.headers["Cache-Control"] = "no-store"
    response.set_cookie(
        settings.cookie_name, grant.token, path=COOKIE_PATH, httponly=True,
        secure=settings.secure_cookies, samesite="strict",
        max_age=max(0, ceil((grant.expires_at - datetime.now(UTC)).total_seconds())),
    )
    return SessionView(
        access_token=create_access_token(settings, grant.user.id, grant.family_id),
        expires_in=settings.access_ttl_seconds,
        user=profile(grant.user),
    )


def clear_cookie(response: Response, settings: Settings) -> None:
    response.headers["Cache-Control"] = "no-store"
    response.delete_cookie(
        settings.cookie_name, path=COOKIE_PATH, httponly=True,
        secure=settings.secure_cookies, samesite="strict",
    )


@router.post("/login", dependencies=[Depends(require_cookie_origin)])
def login(body: LoginInput, request: Request, response: Response, settings: AuthSettings, db: Db) -> SessionView:
    peer = request.client.host if request.client else "unknown"
    grant = authentication.login(db, settings, request.app.state.login_limiter, peer, body, request_id(request))
    return write_session(response, settings, grant)


@router.post("/refresh", response_model=SessionView, dependencies=[Depends(require_cookie_origin)])
def refresh(request: Request, response: Response, settings: AuthSettings, db: Db) -> SessionView | Response:
    try:
        grant = authentication.refresh(db, request.cookies.get(settings.cookie_name), request_id(request))
    except ApiError as exc:
        if exc.status != 401:
            raise
        rejection = error_response(request, exc.status, exc.code, exc.message, exc.headers)
        clear_cookie(rejection, settings)
        return rejection
    return write_session(response, settings, grant)


@router.post("/logout", status_code=204, dependencies=[Depends(require_cookie_origin)])
def logout(request: Request, settings: AuthSettings, db: Db) -> Response:
    authentication.logout(db, request.cookies.get(settings.cookie_name), request_id(request))
    response = Response(status_code=204)
    clear_cookie(response, settings)
    return response


@router.get("/me")
def me(response: Response, user: CurrentUser) -> Profile:
    response.headers["Cache-Control"] = "no-store"
    return profile(user)
