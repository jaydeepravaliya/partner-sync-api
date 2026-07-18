from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..database import get_session
from ..deps import get_current_partner, require_partner_role
from ..models import Order, Partner
from ..schemas import OrderCreate, OrderList, OrderOut
from ..services.orders import create_order

router = APIRouter(prefix="/orders", tags=["orders"])


@router.post("", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
async def submit_order(
    payload: OrderCreate,
    idempotency_key: str = Header(..., alias="Idempotency-Key", min_length=1, max_length=255),
    partner: Partner = Depends(require_partner_role),
    session: AsyncSession = Depends(get_session),
) -> Order:
    return await create_order(session, partner, payload, idempotency_key)


@router.get("", response_model=OrderList)
async def list_orders(
    status_filter: str | None = Query(None, alias="status"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    partner: Partner = Depends(get_current_partner),
    session: AsyncSession = Depends(get_session),
) -> OrderList:
    stmt = select(Order)
    if partner.role != "internal_ops":
        stmt = stmt.where(Order.partner_id == partner.id)
    if status_filter:
        stmt = stmt.where(Order.fulfillment_status == status_filter)

    total = await session.scalar(select(func.count()).select_from(stmt.subquery())) or 0

    stmt = (
        stmt.options(selectinload(Order.line_items))
        .order_by(Order.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    result = await session.scalars(stmt)
    orders = list(result.unique().all())

    return OrderList(items=orders, page=page, page_size=page_size, total=total)


@router.get("/{order_id}", response_model=OrderOut)
async def get_order(
    order_id: int,
    partner: Partner = Depends(get_current_partner),
    session: AsyncSession = Depends(get_session),
) -> Order:
    order = await session.scalar(
        select(Order).where(Order.id == order_id).options(selectinload(Order.line_items))
    )
    if order is None or (partner.role != "internal_ops" and order.partner_id != partner.id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")
    return order


@router.post("/{order_id}/cancel", response_model=OrderOut)
async def cancel_order(
    order_id: int,
    partner: Partner = Depends(require_partner_role),
    session: AsyncSession = Depends(get_session),
) -> Order:
    order = await session.scalar(
        select(Order).where(Order.id == order_id).options(selectinload(Order.line_items))
    )
    if order is None or order.partner_id != partner.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")

    order.cancel_requested = True
    # If it hasn't been pushed to the legacy ERP yet, we can cancel outright.
    # If it has, the next sync_in will reconcile against what the ERP says —
    # and flag a conflict if the warehouse already shipped it.
    if order.status == "pending_sync":
        order.fulfillment_status = "cancelled"

    await session.commit()
    refreshed = await session.scalar(
        select(Order).where(Order.id == order_id).options(selectinload(Order.line_items))
    )
    return refreshed
