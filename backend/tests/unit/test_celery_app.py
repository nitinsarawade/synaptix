"""Celery topology tests (DOC-04 §9)."""

from __future__ import annotations

from app.workers.celery_app import TASK_QUEUES, celery_app


def test_documented_queues_are_declared() -> None:
    assert TASK_QUEUES == ("ingestion_default", "ocr_heavy", "analytics_workflows")
    configured = {queue.name for queue in celery_app.conf.task_queues}
    assert configured == set(TASK_QUEUES)


def test_default_queue_and_retry_policy() -> None:
    assert celery_app.conf.task_default_queue == "ingestion_default"
    assert celery_app.conf.task_max_retries == 3
    assert celery_app.conf.task_acks_late is True


def test_serialisation_is_json_only() -> None:
    assert celery_app.conf.task_serializer == "json"
    assert celery_app.conf.accept_content == ["json"]
