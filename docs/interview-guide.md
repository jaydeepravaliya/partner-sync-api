# Interview Guide

## 30-second pitch

"I built a B2B partner order API in FastAPI — partners submit purchase
orders, they get pushed asynchronously to a mock legacy ERP, and
fulfillment updates flow back. It's got idempotent order intake, JWT
auth with partner and internal-ops roles, Celery-based background sync,
and it flags conflicts when the platform and the legacy system
disagree — like a partner cancelling an order the warehouse already
shipped. I built it specifically because the role's about exactly this:
scalable APIs plus legacy-to-modern data sync."

## How this maps to the JD, directly

| JD asks for | Where it is here |
|---|---|
| Scalable APIs in FastAPI | `partner_sync/routers/` — paginated, filtered, role-scoped endpoints |
| Data sync between legacy and modern systems | `services/sync.py` — bidirectional, with conflict detection |
| Collaborate with frontend engineers (Vue) | `web/index.html` — a real Vue 3 consumer of the API; CORS configured; OpenAPI schema at `/docs` |
| Agile / iterative delivery | The commit history and the "what I'd add for production" section in `docs/architecture.md` — I can speak to what's a deliberate v1 cut vs. a gap I didn't think of |
| Cloud (AWS) nice-to-have | Not in *this* repo on purpose — see "if they ask about AWS" below; it's in `customer360-sync-lab` and AIDBA instead |
| Greenfield | The whole project — schema, sync strategy, and auth model designed from nothing |

## Demo script (run this before the interview at least once)

```bash
git clone <your repo url>
cd partner-sync-api
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/python -m partner_sync.cli init --reset
.venv/bin/uvicorn partner_sync.main:app --reload
```

Then, in a second terminal, or just narrate through `/docs` (Swagger UI)
and `web/index.html` open directly in a browser:

1. Open `web/index.html`. Log in as **Acme Supply Co** (button fills the
   demo credentials).
2. Submit an order (a SKU, quantity, price). Point out: it's sitting at
   stage 1, "Submitted" — `status=pending_sync`, nothing's hit the ERP
   yet.
3. Log out, log in as **Internal Ops**. Click **Sync Out →**. Refresh —
   the order moves to "Synced to ERP."
4. In a terminal: `.venv/bin/python -m partner_sync.cli advance-erp
   <the ERP id from the order detail> SHIPPED` — this simulates the
   warehouse doing its thing on its own schedule.
5. Back in the ops view, click **← Sync In**. The order advances to
   "Shipped."
6. **The conflict demo** (this is the one worth rehearsing): submit a
   new order, sync it out, then as the *partner* click **Cancel order**
   — but advance the ERP to `SHIPPED` *before* you sync in. Sync in.
   Watch a conflict appear in the ops **Open Conflicts** panel instead
   of the system silently picking a side.

If you don't want to click through the UI live, `GET /docs` (Swagger)
lets you do the same sequence directly against the API, which might
actually be steadier under interview pressure than a live UI demo.

## Likely questions, and how I'd answer them

**"Walk me through what happens when a partner submits a duplicate
request."** — Point at the `Idempotency-Key` header and
`services/orders.py`. Same key + same body returns the original order.
Same key + different body is a `409`, because that's a client bug, not
a retry, and I'd rather surface that than guess.

**"Why is the legacy ERP using plain `sqlite3` instead of the same
async stack as the rest of the app?"** — Deliberate. A real legacy
system won't be async-native either, and the point of the exercise is
writing a sync layer that copes with that reality — including wrapping
the blocking calls in `asyncio.to_thread` so they don't stall the event
loop.

**"What happens if the Celery worker is down?"** — Orders keep getting
accepted through the API regardless (`POST /orders` never touches
Celery). They just queue up as `pending_sync` until a worker's running
again, or someone hits the manual trigger endpoint. Intake and sync are
decoupled on purpose.

**"How would this scale to thousands of users?"** — The API layer is
already async end-to-end and stateless (JWT, no server-side sessions),
so it horizontally scales behind a load balancer as-is. The sync jobs
run independently in Celery workers, which scale separately from the
API. The thing I'd add first is pagination-aware indexes and probably
splitting the beat schedule from a fixed 30s tick to something
volume-aware.

**"Where's the AWS / cloud piece?"** — Not in this repo on purpose — I
wanted this one to be tight and fully explainable rather than padded
out with infrastructure that doesn't teach you anything new about me.
My AWS/Terraform experience is in AIDBA (RDS automation, CloudWatch,
IAM) — happy to walk through that instead if that's what you want to
see.

**"What would you do differently in production?"** — Straight to the
"What I'd add for a production version" section in `docs/architecture.md`
— Alembic migrations, a real dead-letter/backoff strategy instead of
retrying forever, webhook intake instead of polling if the ERP
supports it, refresh tokens.

## If they hand you a live coding task instead

If the interview shifts to "extend this" rather than "explain this,"
the seams to know cold: `services/sync.py` for anything sync-related,
`services/orders.py` for idempotency, and `routers/orders.py` for
anything API-shape-related. Adding a new field to the order is:
`models.py` → `schemas.py` → the relevant router → a migration (there
isn't one yet — `Base.metadata.create_all` — mention that's the first
thing you'd fix for real schema evolution).
