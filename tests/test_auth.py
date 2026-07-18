from __future__ import annotations

import pytest

pytestmark = pytest.mark.asyncio


async def test_register_then_login(client):
    resp = await client.post(
        "/auth/register",
        json={"email": "newpartner@example.com", "password": "SuperSecret123", "company_name": "New Partner Co"},
    )
    assert resp.status_code == 201
    assert resp.json()["role"] == "partner"

    resp = await client.post(
        "/auth/token", data={"username": "newpartner@example.com", "password": "SuperSecret123"}
    )
    assert resp.status_code == 200
    assert resp.json()["token_type"] == "bearer"
    assert resp.json()["access_token"]


async def test_duplicate_email_rejected(client):
    payload = {"email": "dupe@example.com", "password": "SuperSecret123", "company_name": "Dupe Co"}
    first = await client.post("/auth/register", json=payload)
    second = await client.post("/auth/register", json=payload)
    assert first.status_code == 201
    assert second.status_code == 400


async def test_login_with_wrong_password_rejected(client):
    await client.post(
        "/auth/register",
        json={"email": "a@example.com", "password": "CorrectPass123", "company_name": "A Co"},
    )
    resp = await client.post("/auth/token", data={"username": "a@example.com", "password": "WrongPass"})
    assert resp.status_code == 401


async def test_orders_endpoint_requires_auth(client):
    resp = await client.get("/orders")
    assert resp.status_code == 401
