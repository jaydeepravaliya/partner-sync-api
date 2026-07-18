# Architecture

## What this is

A B2B partner order API. Partners submit purchase orders through a REST
API (and a small Vue demo page); orders get pushed asynchronously to a
mock legacy ERP; fulfillment status flows back from the ERP into the
platform; and the two systems' disagreements — the normal state of any
long-running integration — get surfaced as conflicts instead of silently
resolved one way or the other.

```mermaid
flowchart LR
    subgraph Partner-facing
        V[Vue demo page] -->|HTTPS + JWT| API[FastAPI]
    end

    API -->|async SQLAlchemy| DB[(Platform DB\nSQLite / Postgres)]
    API -->|manual trigger| SYNC[sync_out / sync_in]

    subgraph Async sync
        BEAT[Celery beat\nevery 30s] --> WORKER[Celery worker]
        WORKER --> SYNC
    end

    SYNC -->|asyncio.to_thread| ERP[(Legacy ERP\nsqlite3, blocking)]
    SYNC --> DB
```

## Components

| Piece | What it does | Where |
|---|---|---|
| FastAPI app | Order intake, auth, admin/ops endpoints | `partner_sync/main.py`, `routers/` |
| Platform DB | Partners, orders, line items, idempotency keys, sync runs, conflicts | `partner_sync/models.py` (async SQLAlchemy) |
| Legacy ERP | Stand-in for "the old system" — deliberately blocking, denormalized | `partner_sync/legacy_erp.py` (plain `sqlite3`) |
| Sync engine | `sync_out` / `sync_in` — the actual integration logic | `partner_sync/services/sync.py` |
| Celery | Runs the sync engine on a schedule, decoupled from request/response | `celery_app.py`, `tasks.py` |
| CLI | Same sync engine, run by hand — `python -m partner_sync.cli sync` | `cli.py` |
| Vue demo | Partner + ops views of the same data | `web/index.html` |

The sync engine is the one thing every other piece calls into — the
Celery task, the CLI, and the admin `POST /admin/sync/trigger` endpoint
all call the exact same `sync_out(session)` / `sync_in(session)`
functions in `services/sync.py`. There's one implementation of the sync
logic, and three different ways to invoke it.

## Data model

- **Partner** — a company account (`role=partner`) or an internal ops
  account (`role=internal_ops`). Partners have a `legacy_code`, which is
  how the ERP identifies them — the two systems don't share a primary
  key, because that's what a real 15-year-old integration looks like.
- **Order / OrderLineItem** — what a partner submitted.
- **IdempotencyKey** — caches the outcome of a `POST /orders` call per
  `(partner, key)`, so a network retry doesn't create a duplicate order.
- **SyncRun** — an audit row for every sync job execution, in either
  direction, with counts and any error message.
- **FieldConflict** — recorded when the platform and the ERP disagree in
  a way that can't be resolved automatically (see below).

An `Order.status` (`pending_sync` / `synced` / `error`) tracks its
position in the *sync* lifecycle. `Order.fulfillment_status` (`pending`
/ `picking` / `shipped` / `delivered` / `backordered` / `cancelled`)
tracks what the ERP says is physically happening to it. They're
deliberately separate fields — an order can be fully synced and still
sitting in `picking` for days.

## The sync flow

**`sync_out`** finds orders with `status=pending_sync`, pushes each to
the legacy ERP, and records the ERP's own order id
(`Order.legacy_order_id`) so `sync_in` knows what to poll. A failure on
one order (missing `legacy_code`, ERP error) marks that order `error`
and moves on — one bad order doesn't sink the whole run.

**`sync_in`** polls the ERP for every `synced` order and maps its status
back onto `fulfillment_status`. The interesting case: if a partner
requested a cancellation (`cancel_requested=True`) but the ERP already
says `SHIPPED` or `DELIVERED`, that's a genuine conflict — the warehouse
already acted, so silently applying either value would be wrong. That
gets written to `FieldConflict` instead, for a human to resolve via
`POST /admin/conflicts/{id}/resolve`. Conflicts are deduplicated: an
unresolved conflict for the same `(order, field)` won't be re-recorded
on the next tick.

Both directions write a `SyncRun` row — direction, timing, counts,
message — regardless of which triggered them (Celery beat, the CLI, or
the admin endpoint).

## Idempotency

`POST /orders` requires an `Idempotency-Key` header. On a repeated
request:
- **Same key, same body** → returns the original order (safe retry —
  the client's connection dropped after the order was created but
  before it saw the response, so it retried).
- **Same key, different body** → `409 Conflict`. Reusing a key for a
  different order is a client bug, not a retry, and silently doing
  *something* with it would hide that bug.

This is enforced with a unique `(partner_id, key)` constraint plus a
hash of the request body, in `services/idempotency.py` and
`services/orders.py`.

## Why these choices

- **SQLite by default, Postgres via `docker-compose`.** Local dev and
  CI need zero setup — clone, `pip install -e .`, run. `docker-compose
  up` gives the fuller stack (Postgres + Redis + a worker) when that's
  what you want to show. The schema doesn't lean on anything
  Postgres-specific, so switching is just a connection string.
- **The legacy ERP uses plain blocking `sqlite3`, not async SQLAlchemy.**
  On purpose — a real legacy system isn't going to be async-native, and
  the sync engine has to be written to cope with that, not with an
  idealized version of it. Calls into it are wrapped in
  `asyncio.to_thread` so a slow legacy call doesn't block the event
  loop for other requests.
- **Celery tasks are thin wrappers, not where the logic lives.** A
  Celery task does `asyncio.run(sync_out(session))` and nothing else.
  That keeps the actual sync logic testable and callable without a
  broker running at all (see `tests/test_sync_service.py`, which never
  touches Celery).
- **No `localStorage` in the Vue demo.** The JWT lives in a reactive JS
  variable for the session only. Fine for a demo; a real deployment
  would use an httpOnly cookie instead of anything JS-readable.

## What I'd add for a production version

- Alembic migrations instead of `create_all` on startup.
- A dead-letter table for orders that fail `sync_out` repeatedly, with
  backoff instead of retrying every 30s forever.
- Webhook intake from the ERP instead of polling on a timer, if the ERP
  actually supports it — polling is the fallback, not the ideal.
- Refresh tokens; the JWT here is a single 60-minute access token with
  no rotation.
- Rate limiting on `POST /orders` per partner.
