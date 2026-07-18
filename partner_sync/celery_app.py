from __future__ import annotations

from celery import Celery

from .config import settings

celery_app = Celery(
    "partner_sync",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["partner_sync.tasks"],
)

celery_app.conf.timezone = "UTC"
celery_app.conf.beat_schedule = {
    "push-pending-orders": {
        "task": "partner_sync.tasks.push_orders_task",
        "schedule": 30.0,
    },
    "pull-fulfillment-updates": {
        "task": "partner_sync.tasks.pull_fulfillment_task",
        "schedule": 30.0,
    },
}
