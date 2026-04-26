from __future__ import annotations

from collections.abc import Generator
from datetime import UTC, datetime
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.auth_middleware import create_access_token
from app.core.database import Base, get_db
from app.main import app
from app.models.campaign import Campaign
from app.models.email_log import EmailLog
from app.models.user import User


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def seeded_user(db_session: Session) -> User:
    user = User(
        id=uuid.uuid4(),
        pipedrive_user_id="test-user",
        pipedrive_company_id="test-company",
        plan="lite",
        billing_status="inactive",
        daily_quota_used=0,
        quota_reset_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def access_token(seeded_user: User) -> str:
    token, _ = create_access_token(seeded_user)
    return token


@pytest.fixture
def seeded_campaign(db_session: Session, seeded_user: User) -> Campaign:
    campaign = Campaign(
        user_id=seeded_user.id,
        name="Test Campaign",
        subject="Hello",
        body_html="<p>Hello</p>",
        body_text="Hello",
        status="draft",
        total_recipients=1,
    )
    db_session.add(campaign)
    db_session.flush()
    db_session.add(
        EmailLog(
            campaign_id=campaign.id,
            recipient_email="demo@example.com",
            recipient_name="Demo User",
            status="pending",
        )
    )
    db_session.commit()
    db_session.refresh(campaign)
    return campaign
