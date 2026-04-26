from __future__ import annotations

import json
import re
import uuid
from base64 import b64decode, b64encode
from typing import Iterable

from fastapi import Request
from fastapi.responses import JSONResponse, Response
from redis import Redis
from starlette.middleware.base import BaseHTTPMiddleware

IDEMPOTENCY_HEADER = "Idempotency-Key"
UUID_V4_PATTERN = re.compile(
    r"^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$",
    re.IGNORECASE,
)


class IdempotencyMiddleware(BaseHTTPMiddleware):
    """Cache responses for idempotent POST endpoints using Redis."""

    def __init__(self, app, redis_client: Redis, tracked_prefixes: Iterable[str], ttl_seconds: int = 86400) -> None:
        """Initialize middleware with Redis backend and watched path prefixes."""
        super().__init__(app)
        self.redis_client = redis_client
        self.tracked_prefixes = tuple(tracked_prefixes)
        self.ttl_seconds = ttl_seconds

    def _matches_path(self, path: str) -> bool:
        """Check whether path is guarded by idempotency middleware."""
        if path.endswith("/campaigns"):
            return True
        if re.match(r"^.*/campaigns/[0-9a-f\-]{36}/send$", path):
            return True
        return any(path.startswith(prefix) for prefix in self.tracked_prefixes)

    def _is_valid_uuid4(self, key: str) -> bool:
        """Validate UUID v4 header format strictly."""
        if not UUID_V4_PATTERN.match(key):
            return False
        try:
            parsed = uuid.UUID(key)
        except ValueError:
            return False
        return parsed.version == 4

    def _cache_key(self, request: Request, idempotency_key: str) -> str:
        """Build deterministic Redis key from method+path+idempotency key."""
        return f"idempotency:{request.method}:{request.url.path}:{idempotency_key}"

    async def dispatch(self, request: Request, call_next):
        """Serve cached response or store successful response for matching POSTs."""
        if request.method != "POST" or not self._matches_path(request.url.path):
            return await call_next(request)

        idem_key = request.headers.get(IDEMPOTENCY_HEADER)
        if not idem_key:
            return JSONResponse(status_code=400, content={"detail": "Missing Idempotency-Key header"})

        if not self._is_valid_uuid4(idem_key):
            return JSONResponse(status_code=400, content={"detail": "Idempotency-Key must be a valid UUID v4"})

        redis_key = self._cache_key(request, idem_key)
        cached = self.redis_client.get(redis_key)
        if cached:
            payload = json.loads(cached)
            body = b64decode(payload["body"]) if payload.get("body") else b""
            headers = payload.get("headers") or {}
            return Response(
                content=body,
                status_code=int(payload.get("status_code", 200)),
                media_type=headers.get("content-type"),
                headers=headers,
            )

        response = await call_next(request)
        body = b""
        async for chunk in response.body_iterator:
            body += chunk

        wrapped = Response(
            content=body,
            status_code=response.status_code,
            headers=dict(response.headers),
            media_type=response.media_type,
        )

        if response.status_code < 500:
            cache_payload = {
                "status_code": response.status_code,
                "headers": {"content-type": response.headers.get("content-type", "application/json")},
                "body": b64encode(body).decode(),
            }
            self.redis_client.set(redis_key, json.dumps(cache_payload), ex=self.ttl_seconds)

        return wrapped
