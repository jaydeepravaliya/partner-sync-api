"""Celery entry points for the sync jobs.

Celery tasks are synchronous by nature; each task just bridges into the
same async sync_out/sync_in functions used by the CLI and the admin
'trigger sync' endpoint via asyncio.run(). There's exactly one
implementation of the sync logic — this file doesn't duplicate any of it.
"""

from __future__ import annotations

import asyncio

from .celery_app import celery_app
from .database import SessionLocal
from .services.sync import sync_in, sync_out


async def _run_sync_out() -> dict:
    async with SessionLocal() as session:
        return await sync_out(session)


async def _run_sync_in() -> dict:
    async with SessionLocal() as session:
        return await sync_in(session)


@celery_app.task(name="partner_sync.tasks.push_orders_task")
def push_orders_task() -> dict:
    return asyncio.run(_run_sync_out())


@celery_app.task(name="partner_sync.tasks.pull_fulfillment_task")
def pull_fulfillment_task() -> dict:
    return asyncio.run(_run_sync_in())
