from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Partner(Base):
    """A company that can log in and submit orders, or an internal ops user.

    ``legacy_code`` is how the legacy ERP identifies this partner — the two
    systems don't share a primary key, which is the reality of most
    legacy-to-modern integrations. Internal ops accounts don't have one.
    """

    __tablename__ = "partners"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    company_name: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="partner")  # partner | internal_ops
    legacy_code: Mapped[str | None] = mapped_column(String(50), unique=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    orders: Mapped[list["Order"]] = relationship(back_populates="partner")


class Order(Base):
    """A purchase order submitted by a partner.

    ``status`` tracks this order's position in the *sync* lifecycle
    (pending_sync -> synced -> error), which is separate from
    ``fulfillment_status`` — what the legacy warehouse says is actually
    happening to it (pending -> picking -> shipped -> delivered).
    """

    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("partners.id"))

    status: Mapped[str] = mapped_column(String(20), default="pending_sync")
    fulfillment_status: Mapped[str] = mapped_column(String(20), default="pending")
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    legacy_order_id: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    total_cents: Mapped[int] = mapped_column(Integer, default=0)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    partner: Mapped["Partner"] = relationship(back_populates="orders")
    line_items: Mapped[list["OrderLineItem"]] = relationship(
        back_populates="order", cascade="all, delete-orphan"
    )


class OrderLineItem(Base):
    __tablename__ = "order_line_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    sku: Mapped[str] = mapped_column(String(50))
    description: Mapped[str] = mapped_column(String(255))
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price_cents: Mapped[int] = mapped_column(Integer)

    order: Mapped["Order"] = relationship(back_populates="line_items")


class IdempotencyKey(Base):
    """Caches the outcome of a POST /orders call by (partner, Idempotency-Key).

    A replayed key with the *same* request body returns the original order.
    A replayed key with a *different* body is a client bug, not a retry —
    that returns 409 instead of silently doing the wrong thing.
    """

    __tablename__ = "idempotency_keys"
    __table_args__ = (UniqueConstraint("partner_id", "key", name="uq_idempotency_partner_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(255), index=True)
    partner_id: Mapped[int] = mapped_column(ForeignKey("partners.id"))
    request_hash: Mapped[str] = mapped_column(String(64))
    response_body: Mapped[str] = mapped_column(Text)
    status_code: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class SyncRun(Base):
    """Audit trail for every sync job execution, in either direction."""

    __tablename__ = "sync_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    direction: Mapped[str] = mapped_column(String(10))  # out | in
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="running")
    records_processed: Mapped[int] = mapped_column(Integer, default=0)
    records_failed: Mapped[int] = mapped_column(Integer, default=0)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)


class FieldConflict(Base):
    """Recorded when the platform and the legacy ERP disagree on an order's state.

    The canonical example: a partner cancels on the new platform, but the
    legacy warehouse system already marked it shipped. Neither side is
    simply "right," so this gets surfaced for a human instead of silently
    picking one value.
    """

    __tablename__ = "field_conflicts"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    field_name: Mapped[str] = mapped_column(String(100))
    platform_value: Mapped[str] = mapped_column(String(255))
    legacy_value: Mapped[str] = mapped_column(String(255))
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)
