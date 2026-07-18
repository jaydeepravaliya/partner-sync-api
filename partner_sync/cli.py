"""Local dev CLI — mirrors the ergonomics of customer360-sync-lab's CLI.

    python -m partner_sync.cli init --reset
    python -m partner_sync.cli sync
    python -m partner_sync.cli advance-erp ERP-000123 SHIPPED
"""

from __future__ import annotations

import argparse
import asyncio

from . import legacy_erp
from .database import SessionLocal, init_db
from .seed import seed_demo_data
from .services.sync import sync_in, sync_out


async def _init(reset: bool) -> None:
    await init_db()
    async with SessionLocal() as session:
        await seed_demo_data(session, reset=reset)


async def _sync(direction: str) -> None:
    async with SessionLocal() as session:
        if direction in ("out", "both"):
            print("sync-out:", await sync_out(session))
        if direction in ("in", "both"):
            print("sync-in:", await sync_in(session))


def main() -> None:
    parser = argparse.ArgumentParser(prog="partner_sync")
    sub = parser.add_subparsers(dest="command", required=True)

    init_p = sub.add_parser("init", help="Create tables and seed demo partners")
    init_p.add_argument("--reset", action="store_true", help="Wipe and reseed all data")

    sub.add_parser("sync-out", help="Push pending orders to the legacy ERP")
    sub.add_parser("sync-in", help="Pull fulfillment status from the legacy ERP")
    sub.add_parser("sync", help="Run sync-out then sync-in")

    advance_p = sub.add_parser(
        "advance-erp", help="Simulate the legacy warehouse advancing an order's status"
    )
    advance_p.add_argument("erp_order_id")
    advance_p.add_argument("status", choices=sorted(legacy_erp.VALID_STATUSES))

    args = parser.parse_args()

    if args.command == "init":
        asyncio.run(_init(args.reset))
    elif args.command == "sync-out":
        asyncio.run(_sync("out"))
    elif args.command == "sync-in":
        asyncio.run(_sync("in"))
    elif args.command == "sync":
        asyncio.run(_sync("both"))
    elif args.command == "advance-erp":
        legacy_erp.advance_status(args.erp_order_id, args.status)
        print(f"Advanced {args.erp_order_id} to {args.status}")


if __name__ == "__main__":
    main()
