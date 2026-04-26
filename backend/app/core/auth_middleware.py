from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

import jwt
import structlog
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from redis import Redis
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.redis_client import get_redis
from app.models.auth_refresh_token import AuthRefreshToken
from app.models.user import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.api_prefix}/auth/refresh")

DbSession = Annotated[Session, Depends(get_db)]


class AuthError(Exception):
    """Raised when token validation or rotation fails."""


def _utc_now() -> datetime:
    """Return current UTC datetime."""
    return datetime.now(UTC)


def _jwt_encode(payload: dict[str, Any]) -> str:
    """Encode JWT payload with app signing secret."""
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)


def _jwt_decode(token: str) -> dict[str, Any]:
    """Decode JWT token with app signing secret."""
    return jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])


def _hash_refresh_token(token: str) -> str:
    """Hash refresh token for secure storage in database."""
    return hashlib.sha256(token.encode()).hexdigest()


def _refresh_blacklist_key(jti: str) -> str:
    """Build Redis key for used refresh-token blacklist."""
    return f"auth:refresh:blacklist:{jti}"


def _access_expiry_minutes() -> int:
    """Return configured access token expiry in minutes."""
    return settings.access_token_minutes


def _refresh_expiry_days() -> int:
    """Return configured refresh token expiry in days."""
    return settings.refresh_token_days


def create_access_token(user: User) -> tuple[str, datetime]:
    """Create short-lived access token for API authentication."""
    now = _utc_now()
    expires_at = now + timedelta(minutes=_access_expiry_minutes())
    payload = {
        "sub": str(user.id),
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
        "pipedrive_user_id": user.pipedrive_user_id,
    }
    return _jwt_encode(payload), expires_at


def create_refresh_token(user: User) -> tuple[str, str, datetime]:
    """Create long-lived refresh token and return (token, jti, expiry)."""
    now = _utc_now()
    expires_at = now + timedelta(days=_refresh_expiry_days())
    jti = uuid.uuid4().hex
    payload = {
        "sub": str(user.id),
        "type": "refresh",
        "jti": jti,
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    return _jwt_encode(payload), jti, expires_at


def _persist_refresh_token(db: Session, user: User, refresh_token: str, jti: str, expires_at: datetime) -> AuthRefreshToken:
    """Persist hashed refresh token session in database."""
    session = AuthRefreshToken(
        user_id=user.id,
        token_hash=_hash_refresh_token(refresh_token),
        jti=jti,
        expires_at=expires_at.replace(tzinfo=None),
    )
    db.add(session)
    db.flush()
    return session


def issue_token_pair(db: Session, user: User) -> dict[str, Any]:
    """Issue new access+refresh pair and save refresh token session."""
    access_token, access_expires_at = create_access_token(user)
    refresh_token, refresh_jti, refresh_expires_at = create_refresh_token(user)
    _persist_refresh_token(db, user, refresh_token, refresh_jti, refresh_expires_at)
    db.commit()

    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
        "access_expires_at": access_expires_at.isoformat(),
        "refresh_expires_at": refresh_expires_at.isoformat(),
        "user": {
            "id": str(user.id),
            "pipedrive_user_id": user.pipedrive_user_id,
            "pipedrive_company_id": user.pipedrive_company_id,
            "gmail_email": user.gmail_email,
            "plan": user.plan,
        },
    }


def _validate_refresh_claims(claims: dict[str, Any]) -> tuple[str, str, datetime]:
    """Validate refresh-token claims and return user_id, jti, and expiry."""
    if claims.get("type") != "refresh":
        raise AuthError("Invalid token type")

    user_id = claims.get("sub")
    jti = claims.get("jti")
    exp = claims.get("exp")
    if not user_id or not jti or not exp:
        raise AuthError("Invalid refresh token claims")

    expires_at = datetime.fromtimestamp(int(exp), tz=UTC)
    return str(user_id), str(jti), expires_at


def rotate_refresh_token(db: Session, redis_client: Redis, refresh_token: str) -> dict[str, Any]:
    """Rotate refresh token, blacklist used token, and return new token pair."""
    try:
        claims = _jwt_decode(refresh_token)
    except jwt.PyJWTError as exc:
        raise AuthError("Invalid refresh token") from exc

    user_id, jti, expires_at = _validate_refresh_claims(claims)

    if redis_client.exists(_refresh_blacklist_key(jti)):
        raise AuthError("Refresh token already used")

    token_hash = _hash_refresh_token(refresh_token)
    token_row = db.scalar(
        select(AuthRefreshToken)
        .where(AuthRefreshToken.token_hash == token_hash)
        .where(AuthRefreshToken.user_id == uuid.UUID(user_id))
        .where(AuthRefreshToken.revoked_at.is_(None))
    )
    if not token_row:
        raise AuthError("Refresh session not found")

    now = _utc_now()
    if token_row.expires_at < now.replace(tzinfo=None):
        raise AuthError("Refresh token expired")

    user = db.get(User, uuid.UUID(user_id))
    if not user:
        raise AuthError("User not found")

    token_row.revoked_at = now.replace(tzinfo=None)
    db.add(token_row)

    ttl_seconds = max(int((expires_at - now).total_seconds()), 1)
    redis_client.set(_refresh_blacklist_key(jti), "1", ex=ttl_seconds)

    access_token, access_expires_at = create_access_token(user)
    new_refresh_token, new_jti, new_refresh_expires_at = create_refresh_token(user)
    _persist_refresh_token(db, user, new_refresh_token, new_jti, new_refresh_expires_at)

    db.commit()

    return {
        "access_token": access_token,
        "refresh_token": new_refresh_token,
        "token_type": "bearer",
        "access_expires_at": access_expires_at.isoformat(),
        "refresh_expires_at": new_refresh_expires_at.isoformat(),
    }


def get_current_user(request: Request, token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    """Resolve authenticated user from access token."""
    try:
        claims = _jwt_decode(token)
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid access token") from exc

    if claims.get("type") != "access":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type")

    user_id = claims.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing user claim")

    user = db.get(User, uuid.UUID(str(user_id)))
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    request.state.user_id = str(user.id)
    structlog.contextvars.bind_contextvars(user_id=str(user.id))
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
