from __future__ import annotations

import json

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..models import IdempotencyKey, Order, OrderLineItem, Partner
from ..schemas import OrderCreate
from .idempotency import hash_request


async def create_order(
    session: AsyncSession,
    partner: Partner,
    payload: OrderCreate,
    idempotency_key: str,
) -> Order:
    """Creates an order, or replays the result of a previous identical request.

    Semantics, deliberately B2B-order-shaped:
    - New key -> create the order, cache the outcome.
    - Same key + same body -> return the original order (safe retry).
    - Same key + different body -> 409. A client reusing a key for a
      different order is a bug worth surfacing, not something to guess at.
    """
    request_hash = hash_request(payload.model_dump())

    existing_key = await session.scalar(
        select(IdempotencyKey).where(
            IdempotencyKey.partner_id == partner.id,
            IdempotencyKey.key == idempotency_key,
        )
    )
    if existing_key:
        if existing_key.request_hash != request_hash:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This Idempotency-Key was already used with a different order body",
            )
        order_id = json.loads(existing_key.response_body)["id"]
        order = await session.scalar(
            select(Order).where(Order.id == order_id).options(selectinload(Order.line_items))
        )
        if order is not None:
            return order
        # Cached key but the order vanished somehow — fall through and re-create.

    total_cents = sum(li.quantity * li.unit_price_cents for li in payload.line_items)
    order = Order(partner_id=partner.id, total_cents=total_cents)
    order.line_items = [
        OrderLineItem(
            sku=li.sku,
            description=li.description,
            quantity=li.quantity,
            unit_price_cents=li.unit_price_cents,
        )
        for li in payload.line_items
    ]
    session.add(order)
    await session.flush()  # assigns order.id without committing yet

    session.add(
        IdempotencyKey(
            key=idempotency_key,
            partner_id=partner.id,
            request_hash=request_hash,
            response_body=json.dumps({"id": order.id}),
            status_code=status.HTTP_201_CREATED,
        )
    )
    await session.commit()

    refreshed = await session.scalar(
        select(Order).where(Order.id == order.id).options(selectinload(Order.line_items))
    )
    assert refreshed is not None
    return refreshed
