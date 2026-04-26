from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings


def _get_fernet() -> Fernet:
    """Build Fernet client from configured key."""
    return Fernet(settings.fernet_key.encode())


def encrypt_text(raw: str | None) -> str | None:
    """Encrypt plain text with Fernet."""
    if not raw:
        return None
    return _get_fernet().encrypt(raw.encode()).decode()


def decrypt_text(token: str | None) -> str | None:
    """Decrypt Fernet text and return None when token is missing/invalid."""
    if not token:
        return None
    try:
        return _get_fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        return None
