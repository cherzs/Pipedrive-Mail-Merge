from __future__ import annotations

from datetime import UTC, datetime
import json
from typing import Any
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import case, desc, func, select

from app.core.auth_middleware import CurrentUser, DbSession
from app.core.config import settings
from app.core.database import get_db
from app.core.logging import get_logger
from app.core.rate_limit import limiter, user_rate_limit_key
from app.core.redis_client import get_redis
from app.core.security import decrypt_text
from app.models.campaign import Campaign
from app.models.email_log import EmailLog
from app.models.user import User
from app.core.auth_middleware import get_current_user
from app.services.queue_service import enqueue_campaign
from app.services.billing_service import check_quota
from app.services.template_engine import render_template

router = APIRouter(prefix="/campaigns", tags=["campaigns"])
logger = get_logger("pipemerge.campaigns")
DELIVERABILITY_PRESETS: dict[str, dict[str, int | str]] = {
    "safe": {"min_delay_seconds": 20, "max_delay_seconds": 45, "recommended_max_daily": 120},
    "balanced": {"min_delay_seconds": 8, "max_delay_seconds": 18, "recommended_max_daily": 300},
    "fast": {"min_delay_seconds": 2, "max_delay_seconds": 5, "recommended_max_daily": 500},
}


class Recipient(BaseModel):
    """Recipient object selected from Pipedrive data."""

    email: str
    name: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    phone: str | None = None
    company: str | None = None
    deal_name: str | None = None
    deal_value: str | None = None
    deal_stage: str | None = None
    close_date: str | None = None
    pipedrive_person_id: str | None = None
    pipedrive_deal_id: str | None = None
    custom_fields: dict[str, Any] | None = None


class CampaignCreate(BaseModel):
    """Payload for campaign draft creation."""

    name: str
    subject: str
    body_html: str
    body_text: str | None = None
    recipients: list[Recipient] = Field(default_factory=list)


class CampaignUpdate(BaseModel):
    """Payload for partial campaign update."""

    name: str | None = None
    subject: str | None = None
    body_html: str | None = None
    body_text: str | None = None
    status: str | None = None
    recipients: list[Recipient] | None = None


class RecipientImportRequest(BaseModel):
    """Filters for recipient import from Pipedrive."""

    pipeline_id: int | None = None
    stage_id: int | None = None
    label: str | None = None
    selected_ids: str | None = None
    limit: int = 100


def _campaign_dict(campaign: Campaign) -> dict[str, Any]:
    """Serialize campaign row into API response body."""
    return {
        "id": str(campaign.id),
        "user_id": str(campaign.user_id),
        "name": campaign.name,
        "subject": campaign.subject,
        "body_html": campaign.body_html,
        "body_text": campaign.body_text,
        "status": campaign.status,
        "total_recipients": campaign.total_recipients,
        "sent_count": campaign.sent_count,
        "open_count": campaign.open_count,
        "click_count": campaign.click_count,
        "failed_count": campaign.failed_count,
        "scheduled_at": campaign.scheduled_at,
        "started_at": campaign.started_at,
        "completed_at": campaign.completed_at,
        "created_at": campaign.created_at,
        "updated_at": campaign.updated_at,
    }


def _recipient_payload(recipient: Recipient) -> dict[str, Any]:
    """Build template payload from recipient fields."""
    payload = {
        "email": recipient.email,
        "name": recipient.name or "",
        "first_name": recipient.first_name or (recipient.name or "").split(" ")[0],
        "last_name": recipient.last_name or "",
        "phone": recipient.phone or "",
        "company": recipient.company or "",
        "deal_name": recipient.deal_name or "",
        "deal_value": recipient.deal_value or "",
        "deal_stage": recipient.deal_stage or "",
        "close_date": recipient.close_date or "",
    }
    if recipient.custom_fields:
        payload.update(recipient.custom_fields)
    return payload


def _sample_recipients() -> list[dict[str, Any]]:
    """Provide deterministic fallback recipients for local development."""
    return [
        {
            "id": "person_demo_1",
            "name": "Nadia Putri",
            "first_name": "Nadia",
            "last_name": "Putri",
            "email": "nadia.putri@atlasmedia.co.id",
            "phone": "+62-811-0000-001",
            "company": "Atlas Media",
            "deal_name": "Q3 Expansion",
            "deal_value": "150000000",
            "deal_stage": "Proposal Made",
            "close_date": "2026-05-30",
            "pipedrive_person_id": "101",
            "pipedrive_deal_id": "5001",
            "custom_fields": {"industry": "Media"},
        },
        {
            "id": "person_demo_2",
            "name": "Ari Pratama",
            "first_name": "Ari",
            "last_name": "Pratama",
            "email": "ari.pratama@nusantarafoods.co.id",
            "phone": "+62-812-0000-002",
            "company": "Nusantara Foods",
            "deal_name": "Enterprise Renewal",
            "deal_value": "90000000",
            "deal_stage": "Negotiation",
            "close_date": "2026-06-07",
            "pipedrive_person_id": "102",
            "pipedrive_deal_id": "5002",
            "custom_fields": {"industry": "FMCG"},
        },
    ]


@router.post("", status_code=201)
def create_campaign(payload: CampaignCreate, request: Request, user: CurrentUser, db: DbSession) -> dict[str, Any]:
    """Create draft campaign and persist one pending email_log per recipient."""
    campaign = Campaign(
        user_id=user.id,
        name=payload.name,
        subject=payload.subject,
        body_html=payload.body_html,
        body_text=payload.body_text,
        status="draft",
        total_recipients=len(payload.recipients),
    )
    db.add(campaign)
    db.flush()

    logs: list[EmailLog] = []
    for recipient in payload.recipients:
        merged_payload = _recipient_payload(recipient)
        personalized_subject = render_template(payload.subject, merged_payload)
        personalized_body = render_template(payload.body_html, merged_payload)

        logs.append(
            EmailLog(
                campaign_id=campaign.id,
                recipient_email=recipient.email,
                recipient_name=recipient.name,
                pipedrive_person_id=recipient.pipedrive_person_id,
                pipedrive_deal_id=recipient.pipedrive_deal_id,
                personalized_subject=personalized_subject,
                personalized_body_html=personalized_body,
                status="pending",
            )
        )

    if logs:
        db.add_all(logs)

    db.commit()
    db.refresh(campaign)
    return _campaign_dict(campaign)


@router.get("")
@limiter.limit("60/minute", key_func=user_rate_limit_key)
def list_campaigns(
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> list[dict[str, Any]]:
    """List campaigns for currently authenticated user."""
    rows = db.scalars(select(Campaign).where(Campaign.user_id == user.id).order_by(desc(Campaign.created_at))).all()
    return [_campaign_dict(row) for row in rows]


@router.get("/deliverability/presets")
def deliverability_presets(user: CurrentUser) -> dict[str, Any]:
    """Expose sending cadence presets and simple warm-up guidance."""
    return {
        "default_profile": "balanced",
        "presets": DELIVERABILITY_PRESETS,
        "warmup_guide": [
            "Days 1-3: keep sends below 20/day.",
            "Days 4-7: increase gradually to 40-60/day.",
            "After day 7: use balanced cadence and monitor failure ratio.",
        ],
    }


@router.get("/{campaign_id}")
def get_campaign(campaign_id: str, user: CurrentUser, db: DbSession) -> dict[str, Any]:
    """Return campaign detail and expanded recipients from email logs."""
    campaign = db.get(Campaign, UUID(campaign_id))
    if not campaign or campaign.user_id != user.id:
        raise HTTPException(status_code=404, detail="Campaign not found")

    logs = db.scalars(select(EmailLog).where(EmailLog.campaign_id == campaign.id)).all()
    body = _campaign_dict(campaign)
    body["recipients"] = [
        {
            "id": str(log.id),
            "email": log.recipient_email,
            "name": log.recipient_name,
            "pipedrive_person_id": log.pipedrive_person_id,
            "pipedrive_deal_id": log.pipedrive_deal_id,
            "status": log.status,
        }
        for log in logs
    ]
    return body


@router.put("/{campaign_id}")
def update_campaign(campaign_id: str, payload: CampaignUpdate, user: CurrentUser, db: DbSession) -> dict[str, Any]:
    """Update mutable campaign fields for draft management."""
    campaign = db.get(Campaign, UUID(campaign_id))
    if not campaign or campaign.user_id != user.id:
        raise HTTPException(status_code=404, detail="Campaign not found")

    if payload.name is not None:
        campaign.name = payload.name
    if payload.subject is not None:
        campaign.subject = payload.subject
    if payload.body_html is not None:
        campaign.body_html = payload.body_html
    if payload.body_text is not None:
        campaign.body_text = payload.body_text
    if payload.status is not None:
        campaign.status = payload.status

    # If updating a draft, rewrite email logs if recipients are provided
    if campaign.status == "draft" and payload.recipients is not None:
        from sqlalchemy import delete
        db.execute(delete(EmailLog).where(EmailLog.campaign_id == campaign.id))
        
        campaign.total_recipients = len(payload.recipients)
        
        logs: list[EmailLog] = []
        for recipient in payload.recipients:
            merged_payload = _recipient_payload(recipient)
            personalized_subject = render_template(campaign.subject, merged_payload)
            personalized_body = render_template(campaign.body_html, merged_payload)

            logs.append(
                EmailLog(
                    campaign_id=campaign.id,
                    recipient_email=recipient.email,
                    recipient_name=recipient.name,
                    pipedrive_person_id=recipient.pipedrive_person_id,
                    pipedrive_deal_id=recipient.pipedrive_deal_id,
                    personalized_subject=personalized_subject,
                    personalized_body_html=personalized_body,
                    status="pending",
                )
            )
        if logs:
            db.add_all(logs)

    campaign.updated_at = datetime.now(UTC).replace(tzinfo=None)
    db.add(campaign)
    db.commit()
    db.refresh(campaign)
    return _campaign_dict(campaign)


@router.delete("/{campaign_id}")
def delete_campaign(campaign_id: str, user: CurrentUser, db: DbSession) -> dict[str, Any]:
    """Delete a campaign and its associated email logs."""
    campaign = db.get(Campaign, UUID(campaign_id))
    if not campaign or campaign.user_id != user.id:
        raise HTTPException(status_code=404, detail="Campaign not found")

    from sqlalchemy import delete
    db.execute(delete(EmailLog).where(EmailLog.campaign_id == campaign.id))
    db.delete(campaign)
    db.commit()
    return {"status": "ok"}


@router.post("/{campaign_id}/send")
@limiter.limit("5/minute", key_func=user_rate_limit_key)
def start_campaign_send(
    campaign_id: str,
    request: Request,
    response: Response,
    deliverability_profile: str = Query(default="balanced"),
    user: User = Depends(get_current_user),
    db: DbSession = Depends(get_db),
) -> dict[str, Any]:
    """Queue campaign recipients for delayed send execution via Celery."""
    campaign = db.get(Campaign, UUID(campaign_id))
    if not campaign or campaign.user_id != user.id:
        raise HTTPException(status_code=404, detail="Campaign not found")

    if campaign.status == "sending":
        raise HTTPException(status_code=409, detail="Campaign is already sending")

    pending_count = int(
        db.scalar(
            select(func.count(EmailLog.id))
            .where(EmailLog.campaign_id == campaign.id)
            .where(EmailLog.status.in_(["pending", "retrying"]))
        )
        or 0
    )
    if pending_count <= 0:
        raise HTTPException(status_code=400, detail="No pending recipients to send")

    if not user.gmail_token_encrypted:
        raise HTTPException(status_code=400, detail="Connect Gmail before sending")

    can_send, remaining = check_quota(db, user, pending_count)
    if not can_send:
        raise HTTPException(status_code=402, detail=f"Quota exceeded. Remaining quota: {remaining}")

    if campaign.total_recipients > 0 and remaining > 0:
        usage_ratio = 1 - (remaining / max(remaining + user.daily_quota_used, 1))
        if usage_ratio >= 0.8:
            logger.warning(
                "quota_nearly_exhausted",
                user_id=str(user.id),
                campaign_id=str(campaign.id),
                remaining_quota=remaining,
            )

    profile = deliverability_profile.strip().lower()
    if profile not in DELIVERABILITY_PRESETS:
        raise HTTPException(status_code=400, detail="Invalid deliverability profile")

    preset = DELIVERABILITY_PRESETS[profile]
    warnings: list[str] = []
    recommended_max_daily = int(preset["recommended_max_daily"])
    if pending_count > recommended_max_daily:
        warnings.append(
            f"Pending recipients ({pending_count}) exceed recommended daily volume for '{profile}' profile "
            f"({recommended_max_daily})."
        )

    stats = enqueue_campaign(db, campaign, profile=profile)  # type: ignore[arg-type]
    return {
        "ok": True,
        "campaign_id": str(campaign.id),
        "queued": stats["queued"],
        "deliverability_profile": stats["profile"],
        "delay_range_seconds": stats["delay_range_seconds"],
        "warnings": warnings,
        "remaining_quota": max(remaining - stats["queued"], 0),
    }


@router.get("/{campaign_id}/analytics")
def campaign_analytics(campaign_id: str, user: CurrentUser, db: DbSession) -> dict[str, Any]:
    """Return aggregated and row-level analytics for a campaign."""
    campaign = db.get(Campaign, UUID(campaign_id))
    if not campaign or campaign.user_id != user.id:
        raise HTTPException(status_code=404, detail="Campaign not found")

    totals = db.execute(
        select(
            func.count(EmailLog.id).label("total"),
            func.sum(case((EmailLog.status == "sent", 1), else_=0)).label("sent"),
            func.sum(case((EmailLog.status == "failed", 1), else_=0)).label("failed"),
            func.sum(case((EmailLog.opened_at.is_not(None), 1), else_=0)).label("opened"),
            func.sum(case((EmailLog.clicked_at.is_not(None), 1), else_=0)).label("clicked"),
        ).where(EmailLog.campaign_id == campaign.id)
    ).first()

    recent_logs = db.scalars(
        select(EmailLog).where(EmailLog.campaign_id == campaign.id).order_by(desc(EmailLog.created_at)).limit(50)
    ).all()

    sent = int((totals.sent if totals else 0) or 0)
    clicked = int((totals.clicked if totals else 0) or 0)
    opened = int((totals.opened if totals else 0) or 0)
    total = int((totals.total if totals else 0) or 0)
    replied = int(
        db.scalar(
            select(func.count(EmailLog.id))
            .where(EmailLog.campaign_id == campaign.id)
            .where(EmailLog.status == "replied")
        )
        or 0
    )
    click_through_rate = round((clicked / max(sent, 1)) * 100, 2) if sent else 0.0
    reply_rate = round((replied / max(sent, 1)) * 100, 2) if sent else 0.0
    engagement_rate = round((((clicked + replied) / max(sent, 1)) * 100), 2) if sent else 0.0

    return {
        "campaign": _campaign_dict(campaign),
        "summary": {
            "total": total,
            "sent": sent,
            "failed": int((totals.failed if totals else 0) or 0),
            "opened": opened,
            "clicked": clicked,
            "replied": replied,
            "click_through_rate": click_through_rate,
            "reply_rate": reply_rate,
            "engagement_rate": engagement_rate,
        },
        "recent": [
            {
                "id": str(log.id),
                "recipient_email": log.recipient_email,
                "recipient_name": log.recipient_name,
                "status": log.status,
                "sent_at": log.sent_at,
                "opened_at": log.opened_at,
                "clicked_at": log.clicked_at,
                "error_message": log.error_message,
                "retry_count": log.retry_count,
            }
            for log in recent_logs
        ],
    }


@router.post("/import-recipients")
def import_recipients(payload: RecipientImportRequest, user: CurrentUser) -> dict[str, Any]:
    """Import contacts from Pipedrive Person API or fallback to sample dataset."""
    token_payload = decrypt_text(user.pipedrive_access_token)
    token = json.loads(token_payload).get("access_token") if token_payload else None
    if not token:
        return {"items": _sample_recipients(), "source": "sample"}

    data = []
    if payload.selected_ids:
        target_ids = [x.strip() for x in payload.selected_ids.split(",") if x.strip()]
        for pid in target_ids[:50]: # limit to 50 concurrent individual fetches to avoid timeout
            try:
                res = httpx.get(
                    f"{settings.pipedrive_api_base}/persons/{pid}",
                    headers={"Authorization": f"Bearer {token}"},
                    timeout=5,
                )
                if res.status_code == 200:
                    person_data = res.json().get("data")
                    if person_data:
                        data.append(person_data)
            except Exception:
                pass
    else:
        try:
            response = httpx.get(
                f"{settings.pipedrive_api_base}/persons",
                headers={"Authorization": f"Bearer {token}"},
                params={"start": 0, "limit": min(payload.limit, 500)},
                timeout=15,
            )
            response.raise_for_status()
            data = response.json().get("data") or []
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=400, detail=f"Pipedrive import failed: {exc}") from exc

    recipients: list[dict[str, Any]] = []
    for person in data:
        email_items = person.get("email") or []
        if not email_items:
            continue

        primary = next((item for item in email_items if item.get("primary")), email_items[0])
        email = primary.get("value")
        if not email:
            continue

        company_name = None
        org = person.get("org_id")
        if isinstance(org, dict):
            company_name = org.get("name")

        recipient = {
            "id": str(person.get("id")),
            "name": person.get("name"),
            "first_name": person.get("first_name") or "",
            "last_name": person.get("last_name") or "",
            "email": email,
            "phone": (person.get("phone") or [{}])[0].get("value") if isinstance(person.get("phone"), list) else None,
            "company": company_name,
            "deal_name": None,
            "deal_value": None,
            "deal_stage": None,
            "close_date": None,
            "pipedrive_person_id": str(person.get("id")),
            "pipedrive_deal_id": None,
            "custom_fields": {},
        }

        if payload.label and payload.label.lower() not in (recipient.get("name") or "").lower():
            continue

        recipients.append(recipient)

    return {"items": recipients, "source": "pipedrive"}


@router.get("/pipedrive/custom-fields")
async def get_pipedrive_custom_fields(user: CurrentUser) -> list[dict[str, str]]:
    """Fetch and cache Pipedrive custom fields (person+deal) for one hour."""
    redis_client = get_redis()
    cache_key = f"pipedrive:custom-fields:{user.id}"
    cached = redis_client.get(cache_key)
    if cached:
        return json.loads(cached)

    token_payload = decrypt_text(user.pipedrive_access_token)
    token = json.loads(token_payload).get("access_token") if token_payload else None
    if not token:
        return []

    allowed_types = {"varchar", "text", "date", "monetary"}

    async with httpx.AsyncClient(timeout=20) as client:
        try:
            person_resp, deal_resp = await client.get(
                f"{settings.pipedrive_api_base}/personFields",
                headers={"Authorization": f"Bearer {token}"},
            ), await client.get(
                f"{settings.pipedrive_api_base}/dealFields",
                headers={"Authorization": f"Bearer {token}"},
            )
            person_resp.raise_for_status()
            deal_resp.raise_for_status()
        except httpx.HTTPError as exc:
            raise HTTPException(status_code=400, detail=f"Failed fetching custom fields: {exc}") from exc

    person_fields = person_resp.json().get("data") or []
    deal_fields = deal_resp.json().get("data") or []

    default_contact_keys = {"first_name", "last_name", "email", "phone", "org_name"}
    default_deal_keys = {"title", "value", "stage_id", "expected_close_date"}

    output: list[dict[str, str]] = []

    for field in person_fields:
        field_type = str(field.get("field_type") or "").lower()
        if field_type not in allowed_types:
            continue
        key = str(field.get("key") or "")
        label = str(field.get("name") or key)
        category = "contact" if key in default_contact_keys else "custom"
        output.append({"category": category, "key": key, "label": label})

    for field in deal_fields:
        field_type = str(field.get("field_type") or "").lower()
        if field_type not in allowed_types:
            continue
        key = str(field.get("key") or "")
        label = str(field.get("name") or key)
        category = "deal" if key in default_deal_keys else "custom"
        output.append({"category": category, "key": key, "label": label})

    redis_client.set(cache_key, json.dumps(output), ex=3600)
    return output
