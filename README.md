# PipeMerge

PipeMerge is a Pipedrive Marketplace app for Gmail-first mail merge with personalized templates, queue-based sending, and per-email engagement tracking.

## Implemented Scope

- FastAPI backend with SQLAlchemy, Alembic migrations, Celery, Redis, Lemon Squeezy, Gmail API, and Pipedrive integration.
- JWT session auth:
  - Access token: 15 minutes
  - Refresh token: 30 days
  - Refresh rotation with Redis blacklist.
- Idempotency middleware for POST campaign create/send.
- SlowAPI rate limits for auth, campaign send/list, and tracking endpoints.
- Structured logging (structlog), request-id middleware, and health checks (DB/Redis/Celery).
- Celery hardening:
  - selective retries with exponential backoff (30s, 60s, 120s)
  - daily quota reset task via Celery Beat
  - Redis-backed atomic campaign stat updates.
- Frontend React + TypeScript + Tailwind with:
  - Dashboard, Compose, Analytics, Settings pages
  - Tiptap WYSIWYG editor + custom Pipedrive tag node
  - searchable/keyboard TagPicker with lazy-loaded custom fields
  - in-memory JWT session and Axios auto-refresh.

## Project Structure

```text
pipedrive-mail-merge/
├── backend/
├── frontend/
├── infra/
└── README.md
```

## Backend Setup

1. Install dependencies:

```bash
cd backend
pip install -r requirements.txt
```

2. Configure environment:

```bash
cp .env.example .env
# edit .env values
```

3. Run migrations:

```bash
alembic upgrade head
```

4. Seed demo data:

```bash
python -m app.seed
```

5. Start API:

```bash
uvicorn app.main:app --reload --port 8000
```

6. Start worker:

```bash
celery -A worker.celery_app.celery_app worker --loglevel=info
```

7. Start beat scheduler:

```bash
celery -A worker.celery_app.celery_app beat --loglevel=info
```

## Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

Default frontend URL: `http://localhost:5173`
Default backend API URL: `http://localhost:8000/api`

## Docker Compose

```bash
cd infra
docker compose up --build
```

Optional Redis Commander:

```bash
docker compose --profile debug up
```

## Migrations Added

- `001_initial_schema`: users, campaigns, email_logs, tracking_events + indexes
- `002_auth_refresh_tokens`: refresh-token persistence table for JWT rotation
