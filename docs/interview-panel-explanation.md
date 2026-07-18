# Explaining This to a 3-Person Panel

You said the panel is a tech lead, a systems engineer, and possibly one
more. They'll listen for different things from the same project — here's
how to lead for each, without changing what the project actually does.

## For the tech lead

They care about code structure, API design, and whether you understand
*why* you made the choices, not just that it runs.

Lead with: the separation between `services/sync.py` (the actual sync
logic — plain async functions, no framework dependency) and `tasks.py`
(a two-line Celery wrapper around it) and `cli.py` (same functions,
called from argparse). One implementation, three ways to trigger it.
That's the thing to point at if they ask "how did you structure this."

Be ready to defend: the `Order.status` vs. `Order.fulfillment_status`
split (sync state vs. physical state are genuinely different things and
conflating them is a bug waiting to happen), and the idempotency
409-on-mismatch decision (a design choice — you could silently accept
the newer body instead, but that hides client bugs).

If they push on testing: `tests/test_sync_service.py` tests the sync
engine directly against the DB, with zero Celery or HTTP involved —
show that you separated "does the logic work" from "does the plumbing
work."

## For the systems engineer

They care about what happens when things fail, how it deploys, and
whether you've thought about the boring-but-critical stuff.

Lead with: `docker-compose.yml` — one command brings up Postgres,
Redis, the API, and a Celery worker+beat together. Mention the
`healthcheck` on Postgres and the `depends_on: condition:
service_healthy` — the API won't try to start against a database that
isn't ready yet, which is a real failure mode in naive compose setups.

Be ready to talk about: what happens when the Celery worker is down
(intake keeps working, sync just queues up — see the interview guide),
and the `SyncRun` audit table — every sync execution is logged with
counts and any error message, so a failure isn't a silent gap, it's a
row you can query.

If they ask about observability you don't have: be honest. There's no
structured logging, metrics, or alerting here — for a real deployment
you'd want at minimum request logging and a metric on `records_failed`
from `SyncRun` with an alert threshold. Say that proactively if it
doesn't come up; it's better than pretending it's out of scope.

## For a third panelist (could be a PM, business analyst, or another engineer)

If they're less technical, don't lead with code — lead with the
conflict scenario, because it's the part that's obviously about the
*business*, not just the API: "a partner cancels an order, but the
warehouse already shipped it — what should happen?" There's no purely
technical right answer; the system's job is to surface that
disagreement to a person instead of guessing. That's the kind of
judgment call a business analyst or ops person would actually be
involved in defining, which is a good hook if they're evaluating how
you'd work with non-engineers day to day.

If they're another engineer, the Vue demo page is the thing to show —
it's a real, if small, illustration of you thinking about the API from
a frontend consumer's point of view (CORS is configured, the OpenAPI
schema at `/docs` is accurate, error responses have a consistent
`detail` field) rather than just the backend in isolation.

## One thing to have straight before you walk in

You don't know who the end client is, and that's fine — don't guess or
make something up if asked what industry this is for. It's reasonable
to say the recruiter hasn't disclosed the client yet, and pivot to: "so
I built something generic enough to apply to almost any B2B order flow
— that felt safer than guessing at a specific industry I might get
wrong."
