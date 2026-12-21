"""Celery application and queue topology.

Queue names and the retry-affecting defaults come from DOC-04 §9. Task modules
are registered by the vertical slices that add them; Phase 0 declares the broker,
the three documented queues and production-safe defaults only.
"""

from __future__ import annotations

from celery import Celery
from kombu.entity import Queue

from app.core.config import get_settings

settings = get_settings()

# DOC-04 §9 — dedicated queues so heavy OCR cannot starve interactive work.
TASK_QUEUES = ("ingestion_default", "ocr_heavy", "analytics_workflows")

celery_app = Celery(
    "synaptix",
    broker=settings.redis_url,
    backend=settings.redis_url,
)

celery_app.conf.update(
    task_default_queue="ingestion_default",
    # kombu's Queue is unannotated; it is a plain declaration helper here.
    task_queues=tuple(Queue(name) for name in TASK_QUEUES),  # type: ignore[no-untyped-call]
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    # DOC-04 §9: transient failures retry with exponential backoff, max 3.
    task_default_retry_delay=5,
    task_max_retries=3,
    result_expires=60 * 60 * 24,
)
