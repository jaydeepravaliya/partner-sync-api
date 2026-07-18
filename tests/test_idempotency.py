from __future__ import annotations

import pytest

from tests.conftest import register_and_login

pytestmark = pytest.mark.asyncio

ORDER_BODY = {
    "line_items": [{"sku": "WIDGET-1", "description": "Widget", "quantity": 2, "unit_price_cents": 500}]
}


async def test_same_key_and_body_returns_same_order(client):
    headers = await register_and_login(client, "buyer1@example.com")
    headers["Idempotency-Key"] = "order-abc-123"

    first = await client.post("/orders", json=ORDER_BODY, headers=headers)
    second = await client.post("/orders", json=ORDER_BODY, headers=headers)

    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["id"] == second.json()["id"]


async def test_same_key_different_body_is_409(client):
    headers = await register_and_login(client, "buyer2@example.com")
    headers["Idempotency-Key"] = "order-xyz-999"
    other_body = {
        "line_items": [{"sku": "GADGET-9", "description": "Gadget", "quantity": 1, "unit_price_cents": 200}]
    }

    first = await client.post("/orders", json=ORDER_BODY, headers=headers)
    second = await client.post("/orders", json=other_body, headers=headers)

    assert first.status_code == 201
    assert second.status_code == 409


async def test_different_keys_create_different_orders(client):
    headers = await register_and_login(client, "buyer3@example.com")

    first = await client.post("/orders", json=ORDER_BODY, headers={**headers, "Idempotency-Key": "key-1"})
    second = await client.post("/orders", json=ORDER_BODY, headers={**headers, "Idempotency-Key": "key-2"})

    assert first.json()["id"] != second.json()["id"]


async def test_missing_idempotency_key_is_rejected(client):
    headers = await register_and_login(client, "buyer4@example.com")
    resp = await client.post("/orders", json=ORDER_BODY, headers=headers)
    assert resp.status_code == 422
