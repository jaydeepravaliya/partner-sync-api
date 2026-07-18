# Partner Sync API

A B2B partner order platform, built in FastAPI, that keeps orders in
sync with a legacy ERP system — the two systems don't share a database,
identify partners differently, and disagree with each other sometimes,
which is the actual shape of most legacy-to-modern integrations.

Partners submit purchase orders through the API (or the included demo
page); orders get pushed to the ERP asynchronously; fulfillment status
flows back; and disagreements between the two systems — like a partner
cancelling an order the warehouse already shipped — get flagged for a
human instead of resolved silently.

See [`docs/architecture.md`](docs/architecture.md) for how it fits
together, or [`docs/interview-guide.md`](docs/interview-guide.md) for a
walkthrough demo script.

## Features

- **Idempotent order intake** — `Idempotency-Key` header, safe retries,
  `409` on a reused key with a different body
- **Bidirectional sync** — push orders out to the ERP, pull fulfillment
  status back, both independently schedulable
- **Conflict detection** — surfaced, not auto-resolved, and deduplicated
  across sync runs
- **JWT auth** with `partner` / `internal_ops` roles
- **Celery + Redis** for async sync jobs — same core logic also runs
  from the CLI or a manual admin trigger, with zero duplication
- **A real Vue 3 demo page** (`web/index.html`) — CDN-based, no build
  step, showing both the partner and ops views of the same data
- Full test suite (`pytest`), GitHub Actions CI, `docker-compose` for
  the fuller Postgres + Redis stack

## Quick start (local, zero setup)

Requires Python 3.11+.

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"

.venv/bin/python -m partner_sync.cli init --reset   # creates tables + seeds demo accounts
.venv/bin/uvicorn partner_sync.main:app --reload
```

API docs: <http://localhost:8000/docs>
Demo page: open `web/index.html` directly in a browser (it talks to
`http://localhost:8000` by default).

Run the sync jobs by hand instead of waiting for Celery:

```bash
.venv/bin/python -m partner_sync.cli sync        # runs sync-out then sync-in
.venv/bin/python -m partner_sync.cli advance-erp ERP-000123 SHIPPED  # simulate the warehouse
```

### Demo accounts

Seeded by `cli.py init`. **Local/demo only** — a real onboarding flow
would never hand out shared default passwords like this.

| Role | Email | Password |
|---|---|---|
| Partner | `buyer@acme-supply.example` | `AcmeDemoPass123!` |
| Partner | `orders@northwind-distribution.example` | `NorthwindDemoPass123!` |
| Internal ops | `ops@partnersync.example` | `OpsDemoPass123!` |

## Full stack (Postgres + Redis + Celery worker)

```bash
docker compose up --build
```

Brings up Postgres, Redis, the API (seeded automatically on start), and
a Celery worker running both the sync tasks on a 30-second beat
schedule. API is still on <http://localhost:8000>.

## Running tests

```bash
.venv/bin/pytest -v
```

19 tests covering auth, idempotency, order visibility/pagination, and
the sync engine directly (including the conflict-detection path) —
independent of Celery or a running server.

## Project structure

```
partner_sync/
  main.py            FastAPI app assembly
  models.py           SQLAlchemy models
  schemas.py            Pydantic request/response schemas
  security.py, deps.py    JWT + password hashing, auth dependencies
  legacy_erp.py             mock legacy system (plain sqlite3, deliberately)
  routers/                    auth, orders, admin endpoints
  services/
    orders.py                  idempotent order creation
    sync.py                     sync_out / sync_in — the core of the project
  celery_app.py, tasks.py         Celery config + task wrappers around services/sync.py
  cli.py                            local dev CLI
web/index.html      Vue 3 demo page (no build step)
tests/               pytest suite
docs/                architecture + interview prep notes
```

## Why this exists

Built to demonstrate the specific combination a B2B-platform / FastAPI
/ legacy-sync job description asks for, in one coherent example rather
than three disconnected ones. See `docs/interview-guide.md` for more.
