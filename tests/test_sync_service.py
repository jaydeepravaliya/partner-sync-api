from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from partner_sync import legacy_erp
from partner_sync.models import FieldConflict, Order, OrderLineItem, Partner
from partner_sync.security import hash_password
from partner_sync.services.sync import sync_in, sync_out

pytestmark = pytest.mark.asyncio


async def _make_partner_with_order(session, legacy_code="ACME01"):
    partner = Partner(
        email="acme@example.com",
        hashed_password=hash_password("pass"),
        company_name="Acme",
        role="partner",
        legacy_code=legacy_code,
    )
    session.add(partner)
    await session.flush()

    order = Order(partner_id=partner.id, status="pending_sync", total_cents=1000)
    order.line_items = [OrderLineItem(sku="SKU-1", description="Thing", quantity=2, unit_price_cents=500)]
    session.add(order)
    await session.commit()
    await session.refresh(order)
    return partner, order


async def test_sync_out_pushes_order_to_legacy_erp(db_session):
    partner, order = await _make_partner_with_order(db_session)

    result = await sync_out(db_session)

    assert result == {"direction": "out", "processed": 1, "failed": 0}
    refreshed = await db_session.get(Order, order.id)
    assert refreshed.status == "synced"
    assert refreshed.legacy_order_id is not None
    assert legacy_erp.get_order(refreshed.legacy_order_id) is not None


async def test_sync_out_fails_gracefully_without_legacy_code(db_session):
    partner, order = await _make_partner_with_order(db_session, legacy_code=None)

    result = await sync_out(db_session)

    assert result == {"direction": "out", "processed": 0, "failed": 1}
    refreshed = await db_session.get(Order, order.id)
    assert refreshed.status == "error"


async def test_sync_in_updates_fulfillment_status(db_session):
    partner, order = await _make_partner_with_order(db_session)
    await sync_out(db_session)
    refreshed = await db_session.get(Order, order.id)
    legacy_erp.advance_status(refreshed.legacy_order_id, "SHIPPED")

    result = await sync_in(db_session)

    assert result["updated"] == 1
    assert result["conflicts"] == 0
    refreshed = await db_session.get(Order, order.id)
    assert refreshed.fulfillment_status == "shipped"


async def test_sync_in_flags_conflict_when_cancelled_after_shipped(db_session):
    partner, order = await _make_partner_with_order(db_session)
    await sync_out(db_session)
    refreshed = await db_session.get(Order, order.id)

    # Partner cancels on the platform...
    refreshed.cancel_requested = True
    await db_session.commit()

    # ...but the legacy warehouse already shipped it before the cancel synced.
    legacy_erp.advance_status(refreshed.legacy_order_id, "SHIPPED")

    result = await sync_in(db_session)
    assert result["conflicts"] == 1

    conflicts = (
        await db_session.scalars(select(FieldConflict).where(FieldConflict.order_id == order.id))
    ).all()
    assert len(conflicts) == 1
    assert conflicts[0].legacy_value == "SHIPPED"
    assert conflicts[0].resolved_at is None


async def test_sync_in_does_not_duplicate_conflicts_across_runs(db_session):
    partner, order = await _make_partner_with_order(db_session)
    await sync_out(db_session)
    refreshed = await db_session.get(Order, order.id)
    refreshed.cancel_requested = True
    await db_session.commit()
    legacy_erp.advance_status(refreshed.legacy_order_id, "SHIPPED")

    await sync_in(db_session)
    await sync_in(db_session)  # runs again, e.g. the next Celery beat tick

    conflicts = (
        await db_session.scalars(select(FieldConflict).where(FieldConflict.order_id == order.id))
    ).all()
    assert len(conflicts) == 1


async def test_full_roundtrip_via_cli_style_calls(db_session):
    """Order intake -> sync out -> warehouse ships it -> sync in, end to end."""
    partner, order = await _make_partner_with_order(db_session)

    out_result = await sync_out(db_session)
    assert out_result["processed"] == 1

    refreshed = await db_session.scalar(
        select(Order).where(Order.id == order.id).options(selectinload(Order.line_items))
    )
    legacy_erp.advance_status(refreshed.legacy_order_id, "PICKING")
    in_result = await sync_in(db_session)
    assert in_result["updated"] == 1

    legacy_erp.advance_status(refreshed.legacy_order_id, "DELIVERED")
    await sync_in(db_session)

    final = await db_session.get(Order, order.id)
    assert final.fulfillment_status == "delivered"
