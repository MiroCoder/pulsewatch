# PulseWatch

**Stay in sync.** A lightweight uptime and HTTP monitoring dashboard built with Python and FastAPI.

## Features

- Scheduled asynchronous HTTP checks and manual checks
- Monitor creation, pause/resume and deletion
- Response-time history, 24-hour check success rate and incident tracking
- PostgreSQL persistence and Alembic migrations
- Responsive, single-page glass-inspired dashboard
- REST API with interactive Swagger documentation

## Screenshots

Actual browser captures of the dashboard using deterministic sample monitoring data.

### Dashboard

![PulseWatch dashboard](docs/screenshots/dashboard.png)

### Add a monitor

![Add monitor dialog](docs/screenshots/add-monitor.png)

## Stack

Python 3.11+, FastAPI, SQLAlchemy 2, PostgreSQL, Psycopg 3, HTTPX, asyncio, Alembic, HTML/CSS/JavaScript, pytest.

## Quick start

Create a PostgreSQL database and user, then:

```bash
git clone https://github.com/MiroCoder/pulsewatch.git
cd pulsewatch
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

On Windows (PowerShell), use `py -m venv .venv` and `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`. You can also activate the environment using `.\.venv\Scripts\Activate.ps1` where permitted.

Copy `.env.example` to `.env` and set your local database credentials:

```dotenv
DATABASE_URL=postgresql+psycopg://user:password@localhost:5432/pulsewatch
```

```bash
alembic upgrade head
uvicorn app.main:app --reload
```

Open [the dashboard](http://127.0.0.1:8000/) or [Swagger UI](http://127.0.0.1:8000/docs).

## API

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | /dashboard | Monitor counts, incident count and latest service statuses |
| GET / POST | /monitors | List or create monitors |
| GET / PATCH / PUT / DELETE | /monitors/{id} | Read, modify or delete |
| POST | /monitors/{id}/check | Run a check |
| GET | /monitors/{id}/history | Recent checks |
| GET | /monitors/{id}/stats | Aggregate statistics |
| GET | /monitors/{id}/incidents | Incident history |
| GET | /monitors/{id}/availability | Check success rate |
| GET | /monitors/{id}/downtime | Incident-based downtime |

Monitoring targets are restricted to the backend's trusted URL allowlist. This project is intended for local development; add authentication and authorization before public deployment.

## Tests

With the database environment configured:

```bash
python -m pytest tests
```

## Generate screenshots

The screenshot script intercepts API calls with sample data, so no database or network monitoring is required.

```bash
pip install playwright
python -m playwright install chromium
python scripts/capture_screenshots.py
```

Screenshots are saved in `docs/screenshots/`.

