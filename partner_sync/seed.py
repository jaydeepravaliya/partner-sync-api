"""Seeds demo partners so the API and Vue demo page are immediately usable.

Credentials here are for local/demo use only — see README.md, which calls
this out explicitly. A real onboarding flow would never hand out shared
default passwords like this.
"""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from .models import FieldConflict, IdempotencyKey, Order, OrderLineItem, Partner, SyncRun
from .security import hash_password

DEMO_PARTNERS = [
    {
        "email": "ops@partnersync.example",
        "password": "OpsDemoPass123!",
        "company_name": "Internal Ops",
        "role": "internal_ops",
        "legacy_code": None,
    },
    {
        "email": "buyer@acme-supply.example",
        "password": "AcmeDemoPass123!",
        "company_name": "Acme Supply Co",
        "role": "partner",
        "legacy_code": "ACME01",
    },
    {
        "email": "orders@northwind-distribution.example",
        "password": "NorthwindDemoPass123!",
        "company_name": "Northwind Distribution",
        "role": "partner",
        "legacy_code": "NWD02",
    },
]


async def seed_demo_data(session: AsyncSession, reset: bool = False) -> None:
    if reset:
        await session.execute(delete(IdempotencyKey))
        await session.execute(delete(FieldConflict))
        await session.execute(delete(SyncRun))
        await session.execute(delete(OrderLineItem))
        await session.execute(delete(Order))
        await session.execute(delete(Partner))
        await session.commit()

    existing = await session.scalar(select(Partner).limit(1))
    if existing and not reset:
        return

    for data in DEMO_PARTNERS:
        session.add(
            Partner(
                email=data["email"],
                hashed_password=hash_password(data["password"]),
                company_name=data["company_name"],
                role=data["role"],
                legacy_code=data["legacy_code"],
            )
        )
    await session.commit()
