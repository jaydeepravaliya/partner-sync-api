"""The heart of the project: keeping orders in sync with the legacy ERP.

Two directions, run independently (by Celery beat, a manual admin trigger,
or the CLI) so a slow or failing direction never blocks the other:

- sync_out: push newly-submitted orders to the legacy ERP.
- sync_in:  pull fulfillment status back from the legacy ERP, and flag a
            FieldConflict when the two systems disagree in a way that
            can't be resolved automatically (see _sync_one_order_in).

Both are plain async functions, independent of Celery or FastAPI, so they
can be called directly from tests, the CLI, or a Celery task with equal
ease — the execution mechanism is just a thin wrapper around these.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from .. import legacy_erp
from ..models import FieldConflict, Order, SyncRun

LEGACY_STATUS_MAP = {
    "NEW": "pending",
    "PICKING": "picking",
    "SHIPPED": "shipped",
    "DELIVERED": "delivered",
    "BACKORDERED": "backordered",
    "CANCELLED": "cancelled",
}

# Legacy statuses that mean "already left the warehouse" — cancelling on the
# platform after this point is a genuine conflict, not something we can
# silently apply.
SHIPPED_LIKE = {"SHIPPED", "DELIVERED"}


async def sync_out(session: AsyncSession) -> dict:
    """Push orders awaiting sync to the legacy ERP."""
    run = SyncRun(direction="out", status="running")
    session.add(run)
    await session.flush()

    result = await session.scalars(
        select(Order)
        .where(Order.status == "pending_sync")
        .options(selectinload(Order.line_items), selectinload(Order.partner))
    )
    orders = list(result.unique().all())

    processed = 0
    failed = 0
    for order in orders:
        try:
            if order.partner.legacy_code is None:
                raise ValueError(f"partner {order.partner_id} has no legacy_code mapping")
            items = [{"sku": li.sku, "quantity": li.quantity} for li in order.line_items]
            legacy_id = await asyncio.to_thread(
                legacy_erp.create_order, order.partner.legacy_code, items
            )
            order.legacy_order_id = legacy_id
            order.status = "synced"
            processed += 1
        except Exception as exc:  # noqa: BLE001 - deliberately broad: one bad order shouldn't sink the run
            order.status = "error"
            failed += 1
            run.message = f"{run.message or ''}\norder {order.id}: {exc}".strip()

    run.finished_at = datetime.now(timezone.utc)
    run.status = "success" if failed == 0 else "partial_failure"
    run.records_processed = processed
    run.records_failed = failed
    await session.commit()
    return {"direction": "out", "processed": processed, "failed": failed}


async def sync_in(session: AsyncSession) -> dict:
    """Pull fulfillment status from the legacy ERP for already-synced orders."""
    run = SyncRun(direction="in", status="running")
    session.add(run)
    await session.flush()

    result = await session.scalars(
        select(Order).where(Order.status == "synced", Order.legacy_order_id.is_not(None))
    )
    orders = list(result.unique().all())

    updated = 0
    conflicts = 0
    for order in orders:
        legacy_order = await asyncio.to_thread(legacy_erp.get_order, order.legacy_order_id)
        if legacy_order is None:
            continue
        changed, is_conflict = await _sync_one_order_in(session, order, legacy_order)
        if changed:
            updated += 1
        if is_conflict:
            conflicts += 1

    run.finished_at = datetime.now(timezone.utc)
    run.status = "success"
    run.records_processed = updated
    run.records_failed = conflicts
    await session.commit()
    return {"direction": "in", "updated": updated, "conflicts": conflicts}


async def _sync_one_order_in(session: AsyncSession, order: Order, legacy_order: dict) -> tuple[bool, bool]:
    legacy_status = legacy_order["status"]
    new_status = LEGACY_STATUS_MAP.get(legacy_status, order.fulfillment_status)
    is_conflict = False

    if order.cancel_requested and legacy_status in SHIPPED_LIKE:
        is_conflict = await _record_conflict_if_new(
            session,
            order,
            field_name="fulfillment_vs_cancel_request",
            platform_value="cancel_requested",
            legacy_value=legacy_status,
        )

    changed = new_status != order.fulfillment_status
    if changed:
        order.fulfillment_status = new_status
    return changed, is_conflict


async def _record_conflict_if_new(
    session: AsyncSession,
    order: Order,
    *,
    field_name: str,
    platform_value: str,
    legacy_value: str,
) -> bool:
    """Records a conflict, but only once per unresolved (order, field) pair —
    otherwise every sync_in tick would re-flag the same disagreement."""
    existing = await session.scalar(
        select(FieldConflict).where(
            FieldConflict.order_id == order.id,
            FieldConflict.field_name == field_name,
            FieldConflict.resolved_at.is_(None),
        )
    )
    if existing:
        return False
    session.add(
        FieldConflict(
            order_id=order.id,
            field_name=field_name,
            platform_value=platform_value,
            legacy_value=legacy_value,
        )
    )
    return True
