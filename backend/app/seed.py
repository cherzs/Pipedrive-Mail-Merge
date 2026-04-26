from __future__ import annotations

import random
from datetime import UTC, datetime, timedelta
from typing import Iterable
from uuid import UUID

from sqlalchemy import delete, select

from app.core.database import Base, SessionLocal, engine
from app.models.campaign import Campaign
from app.models.email_log import EmailLog
from app.models.tracking import TrackingEvent
from app.models.user import User


def ensure_schema() -> None:
    """Ensure schema exists for local/demo environments."""
    Base.metadata.create_all(bind=engine)


def get_or_create_demo_user() -> User:
    """Return a stable demo user used by local development seed data."""
    session = SessionLocal()
    try:
        user = session.scalar(select(User).where(User.pipedrive_user_id == "demo-pipedrive-user-001"))
        if user:
            return user

        user = User(
            pipedrive_user_id="demo-pipedrive-user-001",
            pipedrive_company_id="demo-company-001",
            pipedrive_access_token="encrypted-demo-token",
            gmail_token_encrypted="encrypted-gmail-demo-token",
            gmail_email="nina.santoso@pipemerge-demo.com",
            plan="power",
            billing_status="active",
            daily_quota_used=27,
            quota_reset_at=datetime.now(UTC).replace(tzinfo=None),
            lemon_variant_id="variant_demo_power_001",
            lemon_subscription_id="sub_demo_power_001",
            renews_at=(datetime.now(UTC) + timedelta(days=28)).replace(tzinfo=None),
        )
        session.add(user)
        session.commit()
        session.refresh(user)
        return user
    finally:
        session.close()


def clear_existing_demo_campaigns(user_id: UUID) -> None:
    """Delete old demo campaigns so seed stays deterministic across runs."""
    session = SessionLocal()
    try:
        existing_ids = [
            row[0]
            for row in session.execute(
                select(Campaign.id).where(Campaign.user_id == user_id).where(Campaign.name.like("Demo:%"))
            ).all()
        ]
        if not existing_ids:
            return

        session.execute(delete(TrackingEvent).where(TrackingEvent.email_log_id.in_(select(EmailLog.id).where(EmailLog.campaign_id.in_(existing_ids)))))
        session.execute(delete(EmailLog).where(EmailLog.campaign_id.in_(existing_ids)))
        session.execute(delete(Campaign).where(Campaign.id.in_(existing_ids)))
        session.commit()
    finally:
        session.close()


def _recipient_names() -> Iterable[tuple[str, str, str]]:
    """Yield realistic Indonesian sales-contact style recipients."""
    companies = [
        "Nusantara Foods",
        "Garuda Logistics",
        "Atlas Media",
        "Bumi Retail",
        "Cakrawala Tech",
        "Samudra Energy",
        "Maju Finance",
        "Sinar Properti",
        "Pertiwi Travel",
        "Indo Health",
    ]
    first_names = [
        "Rani",
        "Bagas",
        "Tegar",
        "Nadia",
        "Aulia",
        "Rizky",
        "Farhan",
        "Dewi",
        "Vina",
        "Fajar",
        "Ilham",
        "Salsa",
        "Ari",
        "Naufal",
        "Maya",
    ]
    last_names = [
        "Pratama",
        "Saputra",
        "Putri",
        "Wijaya",
        "Santoso",
        "Rahmawati",
        "Setiawan",
        "Hidayat",
        "Kusuma",
        "Mahendra",
    ]

    for idx in range(1, 51):
        first = random.choice(first_names)
        last = random.choice(last_names)
        company = companies[(idx - 1) % len(companies)]
        yield first, last, company


def create_demo_campaigns(user: User) -> None:
    """Insert one completed campaign with 50 logs and one draft campaign."""
    session = SessionLocal()
    try:
        now = datetime.now(UTC).replace(tzinfo=None)

        completed_campaign = Campaign(
            user_id=user.id,
            name="Demo: Q2 Renewal Outreach",
            subject="Quick idea for {{company}} Q2 pipeline",
            body_html="<p>Hi {{first_name}},</p><p>I reviewed {{company}}'s current deal stage and have a proposal to shorten cycle time.</p><p>Open for 15 minutes this week?</p>",
            body_text="Hi {{first_name}}, I reviewed {{company}}'s current deal stage and have a proposal to shorten cycle time. Open for 15 minutes this week?",
            status="completed",
            total_recipients=50,
            sent_count=42,
            open_count=20,
            click_count=7,
            failed_count=8,
            started_at=now - timedelta(hours=4),
            completed_at=now - timedelta(hours=2, minutes=30),
            created_at=now - timedelta(days=2),
            updated_at=now - timedelta(hours=2),
        )
        session.add(completed_campaign)
        session.flush()

        logs: list[EmailLog] = []
        sent_indices = set(range(42))
        opened_indices = set(range(20))
        clicked_indices = set(range(7))

        for idx, (first, last, company) in enumerate(_recipient_names()):
            full_name = f"{first} {last}"
            email = f"{first.lower()}.{last.lower()}{idx + 1}@{company.lower().replace(' ', '')}.co.id"

            status = "sent" if idx in sent_indices else "failed"
            sent_at = (now - timedelta(hours=4) + timedelta(minutes=idx * 2)) if status == "sent" else None
            opened_at = (sent_at + timedelta(minutes=11)) if idx in opened_indices and sent_at else None
            clicked_at = (opened_at + timedelta(minutes=5)) if idx in clicked_indices and opened_at else None

            log = EmailLog(
                campaign_id=completed_campaign.id,
                recipient_email=email,
                recipient_name=full_name,
                pipedrive_person_id=f"person_{1000 + idx}",
                pipedrive_deal_id=f"deal_{5000 + idx}",
                personalized_subject=f"{first}, a faster follow-up flow for {company}",
                personalized_body_html=f"<p>Hi {first},</p><p>Based on your current {company} process, we can reduce follow-up lag by 37%.</p>",
                status=status,
                gmail_message_id=f"gmail_msg_demo_{idx + 1}" if status == "sent" else None,
                opened_at=opened_at,
                clicked_at=clicked_at,
                error_message=None if status == "sent" else "SMTP recipient rejected: mailbox temporarily unavailable",
                retry_count=0 if status == "sent" else 3,
                sent_at=sent_at,
                created_at=(now - timedelta(hours=4) + timedelta(minutes=idx)),
            )
            logs.append(log)

        session.add_all(logs)
        session.flush()

        tracking_events: list[TrackingEvent] = []
        for idx, log in enumerate(logs):
            if log.opened_at:
                tracking_events.append(
                    TrackingEvent(
                        email_log_id=log.id,
                        event_type="open",
                        ip_address=f"103.22.200.{(idx % 25) + 10}",
                        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                        created_at=log.opened_at,
                    )
                )
            if log.clicked_at:
                tracking_events.append(
                    TrackingEvent(
                        email_log_id=log.id,
                        event_type="click",
                        ip_address=f"103.22.201.{(idx % 25) + 10}",
                        user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4)",
                        url_clicked="https://pipemerge.com/demo/case-study",
                        created_at=log.clicked_at,
                    )
                )

        session.add_all(tracking_events)

        draft_campaign = Campaign(
            user_id=user.id,
            name="Demo: New Leads Warm Intro",
            subject="{{first_name}}, intro for {{company}} sales acceleration",
            body_html="<p>Hello {{first_name}},</p><p>We built a quick benchmark for {{company}} and would love to share it.</p>",
            body_text="Hello {{first_name}}, we built a quick benchmark for {{company}} and would love to share it.",
            status="draft",
            total_recipients=12,
            sent_count=0,
            open_count=0,
            click_count=0,
            failed_count=0,
            scheduled_at=now + timedelta(days=1, hours=2),
            created_at=now - timedelta(hours=6),
            updated_at=now - timedelta(hours=1),
        )
        session.add(draft_campaign)
        session.commit()
    finally:
        session.close()


def seed() -> None:
    """Seed demo user, campaigns, email logs, and tracking events."""
    ensure_schema()
    user = get_or_create_demo_user()
    clear_existing_demo_campaigns(user.id)
    create_demo_campaigns(user)
    print("Seed completed: demo user + campaign dataset created.")


if __name__ == "__main__":
    seed()
