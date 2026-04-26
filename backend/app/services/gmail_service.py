from __future__ import annotations

import base64
import json
import re
from datetime import UTC, datetime, timedelta
from email.mime.text import MIMEText
from typing import Any

from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import decrypt_text, encrypt_text
from app.models.user import User

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class GmailRecoverableError(Exception):
    """Raised for temporary Gmail errors that can be retried."""


class GmailNonRecoverableError(Exception):
    """Raised for permanent Gmail errors that should not be retried."""


class GmailAuthError(GmailNonRecoverableError):
    """Raised when Gmail OAuth token is missing, expired, or unauthorized."""


class GmailQuotaError(GmailNonRecoverableError):
    """Raised when account quota is exceeded and retries should stop."""


class GmailInvalidRecipientError(GmailNonRecoverableError):
    """Raised when recipient email format is invalid."""


def _load_token_payload(user: User) -> dict[str, Any]:
    """Decrypt and parse stored Gmail token payload from database."""
    raw = decrypt_text(user.gmail_token_encrypted)
    if not raw:
        return {}
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def _save_token_payload(db: Session, user: User, token_payload: dict[str, Any]) -> None:
    """Persist encrypted Gmail token payload on the user row."""
    user.gmail_token_encrypted = encrypt_text(json.dumps(token_payload))
    db.add(user)
    db.commit()


def _build_credentials(token_payload: dict[str, Any]) -> Credentials:
    """Build google-auth Credentials object from stored token payload."""
    return Credentials(
        token=token_payload.get("access_token"),
        refresh_token=token_payload.get("refresh_token"),
        token_uri="https://oauth2.googleapis.com/token",
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret,
        scopes=["https://www.googleapis.com/auth/gmail.send", "openid", "email"],
    )


def _ensure_valid_recipient(recipient_email: str) -> None:
    """Validate recipient email format before dispatching Gmail API call."""
    if not EMAIL_PATTERN.match(recipient_email.strip().lower()):
        raise GmailInvalidRecipientError("Invalid recipient email format")


def _maybe_refresh_credentials(db: Session, user: User, creds: Credentials, token_payload: dict[str, Any]) -> Credentials:
    """Refresh expired credentials using refresh token and persist updated access token."""
    now = datetime.now(UTC)
    expires_at = token_payload.get("expires_at")
    parsed_expiry: datetime | None = None

    if isinstance(expires_at, str):
        try:
            parsed_expiry = datetime.fromisoformat(expires_at)
            if parsed_expiry.tzinfo is None:
                parsed_expiry = parsed_expiry.replace(tzinfo=UTC)
        except ValueError:
            parsed_expiry = None

    is_expired = bool(parsed_expiry and parsed_expiry <= now)
    if not is_expired and not creds.expired:
        return creds

    if not creds.refresh_token:
        raise GmailAuthError("Gmail refresh token is missing")

    try:
        creds.refresh(GoogleRequest())
    except Exception as exc:  # noqa: BLE001
        raise GmailAuthError(f"Failed refreshing Gmail token: {exc}") from exc

    token_payload["access_token"] = creds.token
    token_payload["expires_at"] = (now + timedelta(seconds=3300)).isoformat()
    _save_token_payload(db, user, token_payload)
    return creds


def _classify_http_error(exc: HttpError) -> Exception:
    """Map Gmail HttpError into retryable or permanent exception types."""
    status_code = getattr(exc.resp, "status", None)
    content = exc.content.decode(errors="ignore") if getattr(exc, "content", None) else str(exc)
    normalized = content.lower()

    if status_code in {500, 502, 503, 504}:
        return GmailRecoverableError(content)

    if status_code == 429:
        if "quota" in normalized or "daily limit" in normalized:
            return GmailQuotaError(content)
        return GmailRecoverableError(content)

    if status_code in {401, 403}:
        return GmailAuthError(content)

    if status_code == 400 and ("invalid to header" in normalized or "invalid argument" in normalized):
        return GmailInvalidRecipientError(content)

    return GmailNonRecoverableError(content)


def send_email(db: Session, user: User, recipient_email: str, subject: str, html_body: str) -> str:
    """Send one email via Gmail API and return Gmail message ID."""
    _ensure_valid_recipient(recipient_email)

    token_payload = _load_token_payload(user)
    if not token_payload.get("access_token"):
        raise GmailAuthError("Gmail is not connected")

    creds = _build_credentials(token_payload)
    creds = _maybe_refresh_credentials(db, user, creds, token_payload)

    message = MIMEText(html_body, "html")
    message["to"] = recipient_email
    message["subject"] = subject
    raw_message = base64.urlsafe_b64encode(message.as_bytes()).decode()

    try:
        gmail = build("gmail", "v1", credentials=creds, cache_discovery=False)
        result = gmail.users().messages().send(userId="me", body={"raw": raw_message}).execute()
        message_id = result.get("id")
        if not message_id:
            raise GmailRecoverableError("Gmail send response missing message id")
        return message_id
    except HttpError as exc:
        raise _classify_http_error(exc) from exc
    except (TimeoutError, ConnectionError) as exc:
        raise GmailRecoverableError(str(exc)) from exc
