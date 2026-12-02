from datetime import UTC, datetime, timedelta
from functools import lru_cache
from hashlib import sha256
from secrets import token_urlsafe
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from nexusrag.config.settings import SERVICE_NAME, Settings

AUDIENCE = "nexusrag-web"
PASSWORD_HASHER = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2)


def hash_password(password: str) -> str:
    return PASSWORD_HASHER.hash(password)


@lru_cache(maxsize=1)
def dummy_hash() -> str:
    return hash_password(token_urlsafe(32))


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return PASSWORD_HASHER.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def refresh_hash(token: str) -> str:
    return sha256(token.encode("ascii")).hexdigest()


def create_access_token(settings: Settings, user_id: UUID, family_id: UUID) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": str(user_id), "sid": str(family_id), "iss": SERVICE_NAME,
            "aud": AUDIENCE, "iat": now, "exp": now + timedelta(seconds=settings.access_ttl_seconds),
        },
        settings.signing_key(),
        algorithm="HS256",
    )


def read_access_token(settings: Settings, token: str) -> tuple[UUID, UUID] | None:
    if len(token) > 4096:
        return None
    try:
        claims = jwt.decode(
            token, settings.signing_key(), algorithms=["HS256"], audience=AUDIENCE, issuer=SERVICE_NAME,
            options={"require": ["sub", "sid", "iss", "aud", "iat", "exp"]},
        )
        return UUID(claims["sub"]), UUID(claims["sid"])
    except (jwt.InvalidTokenError, ValueError, TypeError, AttributeError):
        return None
