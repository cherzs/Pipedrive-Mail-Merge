from __future__ import annotations

import hashlib
import hmac
from datetime import UTC, datetime
from uuid import UUID

import httpx
from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select

from app.core.auth_middleware import CurrentUser, DbSession
from app.core.config import settings
from app.models.user import User
from app.services.billing_service import get_daily_quota

router = APIRouter(prefix="/billing", tags=["billing"])


class CheckoutRequest(BaseModel):
    """Checkout creation payload."""

    plan_id: str


PLANS = [
    {"name": "Lite", "plan_id": "lite", "limit": 20, "price": 0},
    {"name": "Power", "plan_id": "power", "limit": 500, "price": 14},
    {"name": "Enterprise", "plan_id": "enterprise", "limit": -1, "price": 29},
]


def _variant_to_plan() -> dict[str, str]:
    mapping: dict[str, str] = {}
    if settings.lemon_squeezy_variant_id_power:
        mapping[settings.lemon_squeezy_variant_id_power] = "power"
    if settings.lemon_squeezy_variant_id_enterprise:
        mapping[settings.lemon_squeezy_variant_id_enterprise] = "enterprise"
    return mapping


def _normalize_status(event_name: str, incoming_status: str | None) -> str:
    normalized = (incoming_status or "").strip().lower()
    if event_name == "subscription_cancelled":
        return "cancelled"
    if normalized in {"active", "cancelled", "expired"}:
        return normalized
    if normalized in {"on_trial", "past_due", "paused"}:
        return "active"
    return "active"


def _extract_user_id(payload: dict) -> str | None:
    custom = payload.get("meta", {}).get("custom_data", {})
    if isinstance(custom, dict) and custom.get("user_id"):
        return str(custom["user_id"])

    payload_custom = payload.get("data", {}).get("attributes", {}).get("custom_data", {})
    if isinstance(payload_custom, dict) and payload_custom.get("user_id"):
        return str(payload_custom["user_id"])
    return None


def _extract_variant_id(payload: dict) -> str | None:
    attributes = payload.get("data", {}).get("attributes", {})
    variant_id = attributes.get("variant_id")
    if variant_id:
        return str(variant_id)

    first_item = attributes.get("first_order_item", {})
    if isinstance(first_item, dict) and first_item.get("variant_id"):
        return str(first_item["variant_id"])
    return None


def _extract_renews_at(payload: dict) -> datetime | None:
    renews_at = payload.get("data", {}).get("attributes", {}).get("renews_at")
    if not renews_at:
        return None
    try:
        return datetime.fromisoformat(str(renews_at).replace("Z", "+00:00")).astimezone(UTC).replace(tzinfo=None)
    except ValueError:
        return None


def _extract_subscription_id(payload: dict) -> str | None:
    subscription_id = payload.get("data", {}).get("id")
    return str(subscription_id) if subscription_id else None


@router.get("/plans")
def billing_plans() -> list[dict]:
    """Return static billing plans and limits."""
    plan_by_id = {item["plan_id"]: item.copy() for item in PLANS}
    if settings.lemon_squeezy_variant_id_power:
        plan_by_id["power"]["variant_id"] = settings.lemon_squeezy_variant_id_power
    if settings.lemon_squeezy_variant_id_enterprise:
        plan_by_id["enterprise"]["variant_id"] = settings.lemon_squeezy_variant_id_enterprise
    return [plan_by_id["lite"], plan_by_id["power"], plan_by_id["enterprise"]]


@router.get("/status")
def billing_status(user: CurrentUser) -> dict:
    """Return billing and usage status for current user."""
    plan_limit = get_daily_quota(user.plan)
    return {
        "plan": user.plan,
        "status": user.billing_status,
        "emails_used_today": user.daily_quota_used,
        "emails_limit": plan_limit,
        "renews_at": user.renews_at,
    }


@router.post("/checkout")
def create_checkout(payload: CheckoutRequest, user: CurrentUser) -> dict:
    """Create Lemon Squeezy checkout URL for selected plan."""
    if not settings.lemon_squeezy_api_key or not settings.lemon_squeezy_store_id:
        raise HTTPException(status_code=400, detail="Lemon Squeezy is not configured")

    plan_id = payload.plan_id.strip().lower()
    variant_mapping = {
        "power": settings.lemon_squeezy_variant_id_power,
        "enterprise": settings.lemon_squeezy_variant_id_enterprise,
    }
    variant_id = variant_mapping.get(plan_id)
    if plan_id == "lite":
        raise HTTPException(status_code=400, detail="Lite is a free default plan")
    if not variant_id:
        raise HTTPException(status_code=400, detail="Unknown or disabled plan")

    request_body = {
        "data": {
            "type": "checkouts",
            "attributes": {
                "checkout_data": {
                    "custom": {
                        "user_id": str(user.id),
                    }
                }
            },
            "relationships": {
                "store": {"data": {"type": "stores", "id": str(settings.lemon_squeezy_store_id)}},
                "variant": {"data": {"type": "variants", "id": str(variant_id)}},
            },
        }
    }
    try:
        response = httpx.post(
            "https://api.lemonsqueezy.com/v1/checkouts",
            headers={
                "Authorization": f"Bearer {settings.lemon_squeezy_api_key}",
                "Accept": "application/vnd.api+json",
                "Content-Type": "application/vnd.api+json",
            },
            json=request_body,
            timeout=20,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=400, detail=f"Checkout creation failed: {exc}") from exc

    checkout_url = (
        response.json().get("data", {}).get("attributes", {}).get("url")
        or response.json().get("data", {}).get("attributes", {}).get("checkout_url")
    )
    if not checkout_url:
        raise HTTPException(status_code=502, detail="Lemon Squeezy did not return checkout URL")
    return {"checkout_url": checkout_url}


@router.post("/webhook")
async def lemon_squeezy_webhook(
    request: Request,
    db: DbSession,
    x_signature: str | None = Header(default=None, alias="X-Signature"),
) -> dict:
    """Handle Lemon Squeezy webhook events as billing source of truth."""
    if not settings.lemon_squeezy_webhook_secret:
        raise HTTPException(status_code=400, detail="Lemon Squeezy webhook secret missing")
    if not x_signature:
        raise HTTPException(status_code=400, detail="Missing Lemon Squeezy signature")

    payload_raw = await request.body()
    computed = hmac.new(
        settings.lemon_squeezy_webhook_secret.encode("utf-8"),
        payload_raw,
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(computed, x_signature):
        raise HTTPException(status_code=400, detail="Invalid webhook signature")

    payload = await request.json()
    event_name = payload.get("meta", {}).get("event_name")
    if event_name not in {
        "order_created",
        "subscription_created",
        "subscription_updated",
        "subscription_cancelled",
    }:
        return {"received": True, "ignored": True}

    user_id = _extract_user_id(payload)
    if not user_id:
        return {"received": True, "ignored": True, "reason": "missing_user_id"}

    try:
        user_uuid = UUID(user_id)
    except ValueError:
        return {"received": True, "ignored": True, "reason": "invalid_user_id"}

    user = db.scalar(select(User).where(User.id == user_uuid))
    if not user:
        return {"received": True, "ignored": True, "reason": "unknown_user"}

    variant_id = _extract_variant_id(payload)
    plan = _variant_to_plan().get(str(variant_id), "lite")
    subscription_id = _extract_subscription_id(payload)
    billing_status = _normalize_status(
        event_name=event_name,
        incoming_status=payload.get("data", {}).get("attributes", {}).get("status"),
    )

    user.plan = plan
    user.billing_status = billing_status
    user.lemon_variant_id = str(variant_id) if variant_id else user.lemon_variant_id
    user.lemon_subscription_id = subscription_id if subscription_id else user.lemon_subscription_id
    user.renews_at = _extract_renews_at(payload)

    db.add(user)
    db.commit()
    return {"received": True}
