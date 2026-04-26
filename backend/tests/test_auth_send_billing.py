from __future__ import annotations

import hashlib
import hmac
import json

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.user import User
from app.services import queue_service
from worker.celery_app import celery_app


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_onboarding_status_exposes_checklist(client, access_token: str):
    response = client.get("/api/auth/onboarding-status", headers=_auth_headers(access_token))
    assert response.status_code == 200
    payload = response.json()
    assert "configured" in payload
    assert "connected" in payload
    assert isinstance(payload.get("next_steps"), list)


def test_send_legacy_endpoint_starts_campaign(client, access_token: str, seeded_campaign, monkeypatch):
    class _FakeRedis:
        def hset(self, *args, **kwargs):
            return 1

        def expire(self, *args, **kwargs):
            return True

    monkeypatch.setattr(queue_service, "get_redis", lambda: _FakeRedis())
    monkeypatch.setattr(celery_app, "send_task", lambda *args, **kwargs: None)
    response = client.post(
        f"/api/send/campaigns/{seeded_campaign.id}/start",
        headers=_auth_headers(access_token),
    )
    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert data["queued"] >= 1


def test_billing_webhook_invalid_signature_rejected(client, monkeypatch):
    monkeypatch.setattr(settings, "lemon_squeezy_webhook_secret", "test-webhook-secret")
    response = client.post(
        "/api/billing/webhook",
        headers={"X-Signature": "invalid"},
        json={"meta": {"event_name": "subscription_created"}},
    )
    assert response.status_code == 400
    assert "signature" in response.json()["detail"].lower()


def test_billing_webhook_valid_signature_updates_user(client, seeded_user: User, db_session: Session, monkeypatch):
    monkeypatch.setattr(settings, "lemon_squeezy_webhook_secret", "test-webhook-secret")
    monkeypatch.setattr(settings, "lemon_squeezy_variant_id_power", "power-test-variant")
    payload = {
        "meta": {"event_name": "subscription_created", "custom_data": {"user_id": str(seeded_user.id)}},
        "data": {
            "id": "sub_123",
            "attributes": {
                "variant_id": settings.lemon_squeezy_variant_id_power or "power-test-variant",
                "status": "active",
                "renews_at": "2026-12-31T00:00:00Z",
            },
        },
    }
    raw = json.dumps(payload).encode("utf-8")
    signature = hmac.new(
        settings.lemon_squeezy_webhook_secret.encode("utf-8"),
        raw,
        hashlib.sha256,
    ).hexdigest()
    response = client.post(
        "/api/billing/webhook",
        headers={"X-Signature": signature, "Content-Type": "application/json"},
        content=raw,
    )
    assert response.status_code == 200
    db_session.refresh(seeded_user)
    assert seeded_user.billing_status == "active"
