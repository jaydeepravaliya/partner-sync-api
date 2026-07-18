"""A stand-in for 'the old system' this platform has to integrate with.

Deliberately un-modern on purpose: plain blocking sqlite3, a denormalized
items blob instead of line-item rows, and partners identified by an opaque
"partner code" instead of a real foreign key. This is what a 15-year-old
ERP integration actually looks like, and the sync layer (services/sync.py)
is written to cope with exactly this kind of system, not an idealized one.

Callers on the async side should wrap these in ``asyncio.to_thread`` so a
slow legacy call doesn't block the event loop — see services/sync.py.
"""

from __future__ import annotations

import json
import random
import sqlite3
import string
from datetime import datetime, timezone
from pathlib import Path

from .config import settings

VALID_STATUSES = {"NEW", "PICKING", "SHIPPED", "DELIVERED", "BACKORDERED", "CANCELLED"}


def _connect() -> sqlite3.Connection:
    path = Path(settings.legacy_db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS erp_orders (
            erp_order_id TEXT PRIMARY KEY,
            partner_code TEXT NOT NULL,
            items_json TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'NEW',
            updated_at TEXT NOT NULL
        )
        """
    )
    return conn


def _new_id() -> str:
    return "ERP-" + "".join(random.choices(string.digits, k=6))


def create_order(partner_code: str, items: list[dict]) -> str:
    """Simulates the legacy ERP accepting a new order. Returns its ERP-side id."""
    erp_id = _new_id()
    with _connect() as conn:
        conn.execute(
            "INSERT INTO erp_orders (erp_order_id, partner_code, items_json, status, updated_at) "
            "VALUES (?, ?, ?, 'NEW', ?)",
            (erp_id, partner_code, json.dumps(items), datetime.now(timezone.utc).isoformat()),
        )
    return erp_id


def get_order(erp_order_id: str) -> dict | None:
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM erp_orders WHERE erp_order_id = ?", (erp_order_id,)
        ).fetchone()
    return dict(row) if row else None


def advance_status(erp_order_id: str, status: str) -> None:
    """Demo/test helper simulating the warehouse advancing an order's status.

    In real life this would be the ERP's own workflow doing this on its own
    schedule; here it lets us drive the demo (and tests) deterministically.
    """
    if status not in VALID_STATUSES:
        raise ValueError(f"Unknown legacy status: {status!r}")
    with _connect() as conn:
        cursor = conn.execute(
            "UPDATE erp_orders SET status = ?, updated_at = ? WHERE erp_order_id = ?",
            (status, datetime.now(timezone.utc).isoformat(), erp_order_id),
        )
        if cursor.rowcount == 0:
            raise LookupError(f"No such legacy order: {erp_order_id!r}")
