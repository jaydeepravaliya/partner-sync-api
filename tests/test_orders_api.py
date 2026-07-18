from __future__ import annotations

import pytest

from partner_sync.models import Partner
from partner_sync.security import create_access_token, hash_password
from tests.conftest import register_and_login

pytestmark = pytest.mark.asyncio

ORDER_BODY = {
    "line_items": [{"sku": "WIDGET-1", "description": "Widget", "quantity": 2, "unit_price_cents": 500}]
}


async def _submit_order(client, headers, key):
    return await client.post("/orders", json=ORDER_BODY, headers={**headers, "Idempotency-Key": key})


async def test_partner_only_sees_own_orders(client):
    headers_a = await register_and_login(client, "partner-a@example.com")
    headers_b = await register_and_login(client, "partner-b@example.com")

    order_a = (await _submit_order(client, headers_a, "a-key-1")).json()
    await _submit_order(client, headers_b, "b-key-1")

    resp_a = await client.get("/orders", headers=headers_a)
    assert resp_a.status_code == 200
    body_a = resp_a.json()
    assert body_a["total"] == 1
    assert body_a["items"][0]["id"] == order_a["id"]

    resp_b = await client.get("/orders", headers=headers_b)
    b_order_ids = [o["id"] for o in resp_b.json()["items"]]
    assert order_a["id"] not in b_order_ids


async def test_internal_ops_sees_all_orders(client, session_factory):
    headers_a = await register_and_login(client, "partner-c@example.com")
    headers_b = await register_and_login(client, "partner-d@example.com")
    await _submit_order(client, headers_a, "c-key-1")
    await _submit_order(client, headers_b, "d-key-1")

    async with session_factory() as session:
        ops = Partner(
            email="ops@example.com",
            hashed_password=hash_password("OpsPass123"),
            company_name="Ops",
            role="internal_ops",
        )
        session.add(ops)
        await session.commit()
        await session.refresh(ops)
        ops_token = create_access_token(subject=str(ops.id), role="internal_ops")

    resp = await client.get("/orders", headers={"Authorization": f"Bearer {ops_token}"})
    assert resp.status_code == 200
    assert resp.json()["total"] == 2


async def test_pagination(client):
    headers = await register_and_login(client, "bulk-buyer@example.com")
    for i in range(5):
        await _submit_order(client, headers, f"bulk-key-{i}")

    resp = await client.get("/orders", params={"page": 1, "page_size": 2}, headers=headers)
    body = resp.json()
    assert body["total"] == 5
    assert len(body["items"]) == 2
    assert body["page"] == 1


async def test_cancel_before_sync_marks_cancelled_immediately(client):
    headers = await register_and_login(client, "canceller@example.com")
    order = (await _submit_order(client, headers, "cancel-key-1")).json()

    resp = await client.post(f"/orders/{order['id']}/cancel", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["cancel_requested"] is True
    assert resp.json()["fulfillment_status"] == "cancelled"


async def test_cannot_cancel_another_partners_order(client):
    headers_a = await register_and_login(client, "owner@example.com")
    headers_b = await register_and_login(client, "intruder@example.com")
    order = (await _submit_order(client, headers_a, "owner-key-1")).json()

    resp = await client.post(f"/orders/{order['id']}/cancel", headers=headers_b)
    assert resp.status_code == 404
