# PulseWatch

**Asynchronous uptime monitoring and incident management platform.**

PulseWatch monitors a trusted set of HTTP endpoints, tracks latency and availability, records outages, and delivers webhook notifications. It combines an authenticated multi-user REST API with a lightweight dashboard.

## Engineering highlights

- **Async I/O & concurrency:** FastAPI, asyncio, HTTPX, bounded concurrent checks, reusable HTTP clients, background scheduling and graceful shutdown.
- **Authentication & authorization:** JWT (HS256), Argon2 password hashing, protected endpoints and per-user monitor ownership.
- **Persistence:** PostgreSQL, SQLAlchemy 2, Alembic migrations and SQL window functions for efficient dashboard aggregation.
- **Reliability:** incident lifecycle, transactional outbox, background notification worker, retry/backoff and recovery of stuck notification claims.
- **Quality:** pytest tests for authentication, validation, monitoring operations, concurrency and HTTP client reuse.
- **User interface:** responsive dashboard with monitor management, latency charts, incident and notification history.

## Screenshots

Dashboard previews captured with deterministic sample data. The application opens with a sign-in screen before showing the dashboard.

![PulseWatch dashboard](docs/screenshots/dashboard.png)

![Add monitor dialog](docs/screenshots/add-monitor.png)

## Architecture

```mermaid
flowchart LR
    UI[Dashboard] --> API[FastAPI REST API]
    API --> AUTH[JWT and ownership checks]
    API --> DB[(PostgreSQL)]
    API --> SCH[Async scheduler]
    SCH --> HTTP[HTTPX checks]
    SCH --> DB
    DB --> OUT[Outbox worker]
    OUT --> WH[Webhook endpoint]
```

The scheduler runs asynchronous checks with a concurrency limit. Check results and incidents are persisted, while webhook delivery is handled separately by the notification worker.

## Tech stack

Python 3.11+ · FastAPI · asyncio · HTTPX · SQLAlchemy 2 · PostgreSQL · Psycopg 3 · Alembic · PyJWT · Argon2 · pytest · SQLite (test fixtures) · HTML/CSS/JavaScript

## Quick start

Create a **fresh** PostgreSQL database and user, then clone and install the project:

```bash
git clone https://github.com/MiroCoder/pulsewatch.git
cd pulsewatch
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

On Windows PowerShell, use `py -m venv .venv` and `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`; activate the environment with `.\.venv\Scripts\Activate.ps1` where permitted.

Copy `.env.example` to `.env` and configure your own database credentials and JWT secret:

```dotenv
DATABASE_URL=postgresql+psycopg://user:password@localhost:5432/pulsewatch
JWT_SECRET_KEY=replace_with_generated_secret
WEBHOOK_URL=
```

Generate your JWT secret with `python -c "import secrets; print(secrets.token_hex(32))"` and paste it into your local `.env`. Do not commit the real secret. Set `WEBHOOK_URL` only if you want to enable webhook delivery.

```bash
alembic upgrade head
python -m uvicorn app.main:app --reload
```

When upgrading from the pre-authentication schema, existing monitors and their history are preserved under a disabled legacy account and paused; assign them to the intended user explicitly before reactivating them. If you have manually altered your local schema, inspect the migration state before upgrading.

Open [the dashboard](http://127.0.0.1:8000/) to register or sign in, or explore the [Swagger API documentation](http://127.0.0.1:8000/docs).

## API

| Method | Endpoint | Purpose |
| --- | --- | --- |
| POST | /auth/register | Create an account |
| POST | /auth/login | Obtain an access token |
| GET | /auth/me | Read current user |
| GET | /dashboard | Monitor and incident overview |
| GET / POST | /monitors | List or create monitors |
| GET / PATCH / PUT / DELETE | /monitors/{id} | Read, modify or delete owned monitors |
| POST | /monitors/{id}/check | Run a manual check |
| GET | /monitors/{id}/history | Recent check results |
| GET | /monitors/{id}/stats | Aggregate statistics |
| GET | /monitors/{id}/incidents | Incident history |
| GET | /monitors/{id}/availability | Check success rate |
| GET | /monitors/{id}/downtime | Incident-based downtime |
| GET | /incidents | User incident history |
| GET | /notifications | Notification delivery history |

Protected requests use `Authorization: Bearer <access_token>`. The dashboard keeps the token in memory; sign in again after refreshing or token expiry.

## Testing

Configure the environment as above, then run:

```bash
python -m pytest -q
```

The test suite uses isolated SQLite database fixtures for API tests. Monitoring targets are restricted to the configured URL allowlist.

## Scope

This is a backend engineering portfolio project intended for local development and demonstration, not a production-hosted monitoring service. Public deployment would require HTTPS, production secrets/configuration, operational monitoring and further security review.

## Regenerate dashboard screenshots

The screenshot script intercepts API calls using sample data, so it does not require a live database or monitoring service.

```bash
python -m pip install playwright
python -m playwright install chromium
python scripts/capture_screenshots.py
```
