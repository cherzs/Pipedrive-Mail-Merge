from __future__ import annotations

from fastapi import APIRouter, Request

router = APIRouter(prefix="/pipedrive-webhook", tags=["pipedrive-webhook"])


@router.post("")
async def pipedrive_webhook(request: Request) -> dict:
    """Receive raw Pipedrive webhooks for future synchronization workflows."""
    payload = await request.json()
    return {"received": True, "event": payload.get("event")}
