from __future__ import annotations

import base64
import json
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode
from uuid import UUID

import httpx
import jwt
from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import AliasChoices, BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.core.auth_middleware import AuthError, CurrentUser, DbSession, issue_token_pair, rotate_refresh_token
from app.core.config import settings
from app.core.database import get_db
from app.core.rate_limit import ip_rate_limit_key, limiter
from app.core.redis_client import get_redis
from app.core.security import decrypt_text, encrypt_text
from app.models.user import User

router = APIRouter(prefix="/auth", tags=["auth"])

GOOGLE_SCOPES = [
    "openid",
    "email",
    "https://www.googleapis.com/auth/gmail.send",
]


class RegisterPipedriveUserRequest(BaseModel):
    """Request payload for creating/logging in a Pipedrive user session."""

    pipedrive_user_id: str = Field(validation_alias=AliasChoices("pipedrive_user_id", "pipedriveUserId"))
    pipedrive_company_id: str | None = Field(
        default=None,
        validation_alias=AliasChoices("pipedrive_company_id", "pipedriveCompanyId"),
    )
    pipedrive_access_token: str | None = Field(
        default=None,
        validation_alias=AliasChoices("pipedrive_access_token", "pipedriveAccessToken"),
    )


class RefreshTokenRequest(BaseModel):
    """Request payload for rotating refresh tokens."""

    refresh_token: str


class SavePipedriveTokenRequest(BaseModel):
    """Request payload for updating encrypted Pipedrive API token."""

    pipedrive_access_token: str


def _configured_env_status() -> dict[str, bool]:
    """Return onboarding-relevant environment configuration checks."""
    return {
        "google_oauth": bool(settings.google_client_id and settings.google_client_secret and settings.google_redirect_uri),
        "pipedrive_oauth": bool(
            settings.pipedrive_client_id and settings.pipedrive_client_secret and settings.pipedrive_redirect_uri
        ),
        "lemon_squeezy": bool(
            settings.lemon_squeezy_api_key
            and settings.lemon_squeezy_store_id
            and settings.lemon_squeezy_webhook_secret
            and settings.lemon_squeezy_variant_id_power
            and settings.lemon_squeezy_variant_id_enterprise
        ),
    }


@router.post("/register-pipedrive-user")
@limiter.limit("10/minute", key_func=ip_rate_limit_key)
def register_pipedrive_user(
    request: Request,
    response: Response,
    payload: dict = Body(...),
    db: Session = Depends(get_db),
) -> dict:
    """Register or reuse a Pipedrive user and return JWT token pair."""
    pipedrive_user_id = payload.get("pipedrive_user_id") or payload.get("pipedriveUserId")
    pipedrive_company_id = payload.get("pipedrive_company_id") or payload.get("pipedriveCompanyId")
    pipedrive_access_token = payload.get("pipedrive_access_token") or payload.get("pipedriveAccessToken")

    if not pipedrive_user_id:
        raise HTTPException(status_code=422, detail="pipedrive_user_id is required")

    user = db.scalar(select(User).where(User.pipedrive_user_id == str(pipedrive_user_id)))

    if not user:
        user = User(
            pipedrive_user_id=str(pipedrive_user_id),
            pipedrive_company_id=str(pipedrive_company_id) if pipedrive_company_id else None,
            plan="lite",
        )

    user.pipedrive_company_id = str(pipedrive_company_id) if pipedrive_company_id else user.pipedrive_company_id
    if pipedrive_access_token:
        user.pipedrive_access_token = encrypt_text(str(pipedrive_access_token))

    db.add(user)
    db.commit()
    db.refresh(user)

    return issue_token_pair(db, user)


@router.post("/refresh")
@limiter.limit("10/minute", key_func=ip_rate_limit_key)
def refresh_access_token(request: Request, response: Response, payload: RefreshTokenRequest, db: Session = Depends(get_db)) -> dict:
    """Rotate refresh token and return new access+refresh token pair."""
    try:
        return rotate_refresh_token(db, get_redis(), payload.refresh_token)
    except AuthError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc


@router.get("/me")
def auth_me(user: CurrentUser) -> dict:
    """Return current authenticated user profile for frontend session bootstrap."""
    return {
        "id": str(user.id),
        "pipedrive_user_id": user.pipedrive_user_id,
        "pipedrive_company_id": user.pipedrive_company_id,
        "gmail_connected": bool(user.gmail_token_encrypted),
        "gmail_email": user.gmail_email,
        "plan": user.plan,
        "daily_quota_used": user.daily_quota_used,
        "quota_reset_at": user.quota_reset_at,
    }


@router.get("/onboarding-status")
def onboarding_status(user: CurrentUser) -> dict:
    """Return onboarding checklist state for frontend setup guidance."""
    pipedrive_token_payload = decrypt_text(user.pipedrive_access_token)
    return {
        "user_id": str(user.id),
        "connected": {
            "pipedrive": bool(pipedrive_token_payload),
            "gmail": bool(user.gmail_token_encrypted),
        },
        "configured": _configured_env_status(),
        "next_steps": [
            "Connect Pipedrive OAuth in Settings.",
            "Connect Gmail OAuth in Settings.",
            "Import recipients and send a test campaign.",
            "Configure Lemon Squeezy webhook and test upgrade flow.",
        ],
    }


@router.post("/pipedrive/token")
@limiter.limit("10/minute", key_func=ip_rate_limit_key)
def save_pipedrive_token(
    request: Request,
    response: Response,
    user: CurrentUser,
    payload: SavePipedriveTokenRequest,
    db: Session = Depends(get_db),
) -> dict:
    """Save encrypted Pipedrive token for recipient/custom-field API reads."""
    user.pipedrive_access_token = encrypt_text(payload.pipedrive_access_token)
    db.add(user)
    db.commit()
    return {"ok": True}


@router.get("/google/start")
def google_oauth_start(user: CurrentUser) -> dict[str, str]:
    """Build Gmail OAuth URL using signed state tied to authenticated user."""
    if not settings.google_client_id or not settings.google_client_secret:
        raise HTTPException(status_code=400, detail="Google OAuth is not configured")

    now = datetime.now(UTC)
    state = jwt.encode(
        {
            "sub": str(user.id),
            "type": "gmail_oauth",
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=15)).timestamp()),
        },
        settings.secret_key,
        algorithm=settings.jwt_algorithm,
    )

    query = urlencode(
        {
            "client_id": settings.google_client_id,
            "redirect_uri": settings.google_redirect_uri,
            "response_type": "code",
            "scope": " ".join(GOOGLE_SCOPES),
            "access_type": "offline",
            "prompt": "consent",
            "state": state,
            "include_granted_scopes": "true",
        }
    )
    return {"auth_url": f"https://accounts.google.com/o/oauth2/v2/auth?{query}"}


@router.get("/gmail/callback", response_class=HTMLResponse)
def google_oauth_callback(db: DbSession, code: str = Query(...), state: str = Query(...)) -> str:
    """Exchange OAuth code and persist encrypted Gmail token payload for user."""
    try:
        claims = jwt.decode(state, settings.secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=400, detail="Invalid OAuth state") from exc

    if claims.get("type") != "gmail_oauth":
        raise HTTPException(status_code=400, detail="Invalid OAuth flow")

    user_id = claims.get("sub")
    if not user_id:
        raise HTTPException(status_code=400, detail="Missing user in OAuth state")

    try:
        user_uuid = UUID(str(user_id))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid user id in OAuth state") from exc

    user = db.get(User, user_uuid)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    try:
        token_resp = httpx.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "redirect_uri": settings.google_redirect_uri,
                "grant_type": "authorization_code",
            },
            timeout=20,
        )
        token_resp.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=400, detail=f"Google token exchange failed: {exc}") from exc

    token_data = token_resp.json()
    existing = decrypt_text(user.gmail_token_encrypted)
    existing_payload = json.loads(existing) if existing else {}

    merged = {
        "access_token": token_data.get("access_token"),
        "refresh_token": token_data.get("refresh_token") or existing_payload.get("refresh_token"),
        "expires_at": (datetime.now(UTC) + timedelta(seconds=int(token_data.get("expires_in", 3600)))).isoformat(),
        "token_type": token_data.get("token_type"),
        "updated_at": datetime.now(UTC).isoformat(),
    }

    userinfo_email: str | None = None
    try:
        userinfo_resp = httpx.get(
            "https://www.googleapis.com/oauth2/v2/userinfo",
            headers={"Authorization": f"Bearer {merged['access_token']}"},
            timeout=10,
        )
        if userinfo_resp.status_code < 400:
            userinfo_email = userinfo_resp.json().get("email")
    except httpx.HTTPError:
        userinfo_email = None

    user.gmail_token_encrypted = encrypt_text(json.dumps(merged))
    if userinfo_email:
        user.gmail_email = userinfo_email

    db.add(user)
    db.commit()

    return """
    <html>
      <body>
        <script>
          window.opener?.postMessage({ type: 'PIPEMERGE_GMAIL_CONNECTED' }, '*');
          window.close();
        </script>
        Gmail connected. You can close this tab.
      </body>
    </html>
    """


@router.get("/pipedrive/authorize")
def pipedrive_authorize() -> RedirectResponse:
    if not settings.pipedrive_client_id or not settings.pipedrive_redirect_uri:
        raise HTTPException(status_code=400, detail="Pipedrive OAuth not configured")

    url = f"https://oauth.pipedrive.com/oauth/authorize?client_id={settings.pipedrive_client_id}&redirect_uri={settings.pipedrive_redirect_uri}"
    return RedirectResponse(url)


@router.get("/pipedrive/callback")
def pipedrive_oauth_callback(db: DbSession, code: str = Query(...)) -> RedirectResponse:
    """Exchange OAuth code and persist encrypted Pipedrive token payload for user."""
    if not settings.pipedrive_client_id or not settings.pipedrive_client_secret:
        raise HTTPException(status_code=400, detail="Pipedrive OAuth is not configured")

    auth_str = f"{settings.pipedrive_client_id}:{settings.pipedrive_client_secret}"
    b64_auth = base64.b64encode(auth_str.encode()).decode()

    try:
        token_resp = httpx.post(
            "https://oauth.pipedrive.com/oauth/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": settings.pipedrive_redirect_uri,
            },
            headers={
                "Authorization": f"Basic {b64_auth}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
            timeout=20,
        )
        token_resp.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=400, detail=f"Pipedrive token exchange failed: {exc}") from exc

    token_data = token_resp.json()
    access_token = token_data.get("access_token")

    try:
        user_resp = httpx.get(
            f"{settings.pipedrive_api_base}/users/me",
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=10,
        )
        user_resp.raise_for_status()
        pipedrive_user = user_resp.json().get("data", {})
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=400, detail=f"Failed to fetch Pipedrive user info: {exc}") from exc

    pd_user_id = str(pipedrive_user.get("id"))
    pd_company_id = str(pipedrive_user.get("company_id"))
    user = db.scalar(select(User).where(User.pipedrive_user_id == pd_user_id))
    if not user:
        user = User(
            pipedrive_user_id=pd_user_id,
            pipedrive_company_id=pd_company_id,
            plan="lite",
        )

    user.pipedrive_company_id = pd_company_id
    
    merged = {
        "access_token": token_data.get("access_token"),
        "refresh_token": token_data.get("refresh_token"),
        "expires_at": (datetime.now(UTC) + timedelta(seconds=int(token_data.get("expires_in", 3600)))).isoformat(),
        "token_type": token_data.get("token_type"),
        "updated_at": datetime.now(UTC).isoformat(),
    }
    user.pipedrive_access_token = encrypt_text(json.dumps(merged))

    db.add(user)
    db.commit()

    from app.core.auth_middleware import issue_token_pair
    token_pair = issue_token_pair(db, user)

    redirect_url = (
        f"{settings.frontend_url}/?pipedrive_connected=true"
        f"&access_token={token_pair['access_token']}"
        f"&refresh_token={token_pair['refresh_token']}"
        f"&access_expires_at={token_pair['access_expires_at']}"
    )
    return RedirectResponse(url=redirect_url)
