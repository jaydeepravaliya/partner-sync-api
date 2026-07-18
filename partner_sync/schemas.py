from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


class LineItemIn(BaseModel):
    sku: str
    description: str
    quantity: int = Field(gt=0)
    unit_price_cents: int = Field(ge=0)


class OrderCreate(BaseModel):
    line_items: list[LineItemIn] = Field(min_length=1)


class LineItemOut(BaseModel):
    sku: str
    description: str
    quantity: int
    unit_price_cents: int
    model_config = {"from_attributes": True}


class OrderOut(BaseModel):
    id: int
    status: str
    fulfillment_status: str
    cancel_requested: bool
    legacy_order_id: str | None
    total_cents: int
    created_at: datetime
    updated_at: datetime
    line_items: list[LineItemOut]
    model_config = {"from_attributes": True}


class OrderList(BaseModel):
    items: list[OrderOut]
    page: int
    page_size: int
    total: int


class PartnerRegister(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)
    company_name: str


class PartnerOut(BaseModel):
    id: int
    email: EmailStr
    company_name: str
    role: str
    model_config = {"from_attributes": True}


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class ConflictOut(BaseModel):
    id: int
    order_id: int
    field_name: str
    platform_value: str
    legacy_value: str
    detected_at: datetime
    resolved_at: datetime | None
    resolution_note: str | None
    model_config = {"from_attributes": True}


class ConflictResolve(BaseModel):
    resolution_note: str = Field(min_length=1)


class SyncRunOut(BaseModel):
    id: int
    direction: str
    started_at: datetime
    finished_at: datetime | None
    status: str
    records_processed: int
    records_failed: int
    message: str | None
    model_config = {"from_attributes": True}


class SyncOutResult(BaseModel):
    direction: str
    processed: int
    failed: int


class SyncInResult(BaseModel):
    direction: str
    updated: int
    conflicts: int
