from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from uuid import UUID

from app.core.auth_middleware import get_current_user
from app.core.database import get_db
from app.models.campaign import Campaign
from app.models.email_log import EmailLog
from app.models.user import User
from app.services.queue_service import enqueue_campaign
from app.services.billing_service import check_quota

router = APIRouter(prefix="/send", tags=["send"])


@router.post("/campaigns/{campaign_id}/start")
def start_campaign_send_legacy(
    campaign_id: str,
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Backward-compatible send endpoint delegating to new campaign send flow."""
    try:
        campaign_uuid = UUID(campaign_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Campaign not found") from exc

    campaign = db.get(Campaign, campaign_uuid)
    if not campaign or campaign.user_id != user.id:
        raise HTTPException(status_code=404, detail="Campaign not found")

    pending = int(
        db.scalar(
            select(func.count(EmailLog.id))
            .where(EmailLog.campaign_id == campaign.id)
            .where(EmailLog.status.in_(["pending", "retrying"]))
        )
        or 0
    )
    if pending <= 0:
        raise HTTPException(status_code=400, detail="No pending recipients to send")

    can_send, remaining = check_quota(db, user, pending)
    if not can_send:
        raise HTTPException(status_code=402, detail=f"Quota exceeded. Remaining quota: {remaining}")

    queued = enqueue_campaign(db, campaign)
    return {
        "ok": True,
        "campaign_id": str(campaign.id),
        "queued": queued["queued"],
        "remaining_quota": max(remaining - queued["queued"], 0),
    }
