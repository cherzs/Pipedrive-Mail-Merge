from __future__ import annotations

from fastapi import Request
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address


def ip_rate_limit_key(request: Request) -> str:
    """Build per-IP key for anonymous/risky endpoints."""
    return get_remote_address(request)


def user_rate_limit_key(request: Request) -> str:
    """Build per-user key and fallback to IP when user context is missing."""
    user_id = getattr(request.state, "user_id", None)
    if user_id:
        return f"user:{user_id}"
    return f"ip:{get_remote_address(request)}"


limiter = Limiter(key_func=ip_rate_limit_key, headers_enabled=True)


def rate_limit_exceeded_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
    """Return standardized 429 response with Retry-After header."""
    retry_after = str(int(getattr(exc, "retry_after", 60) or 60))
    return JSONResponse(
        status_code=429,
        content={"detail": "Rate limit exceeded"},
        headers={"Retry-After": retry_after},
    )
