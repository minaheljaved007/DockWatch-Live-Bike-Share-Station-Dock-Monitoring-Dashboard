"""Prometheus metrics server and counters for DockWatch worker processes."""

from __future__ import annotations

import logging

from prometheus_client import Counter, Gauge, Histogram, start_http_server

logger = logging.getLogger(__name__)

WORKER_UP = Gauge(
    "dockwatch_worker_up",
    "Set to 1 while the DockWatch worker consumer is running.",
)

BATCHES_TOTAL = Counter(
    "dockwatch_worker_batches_total",
    "Total batches handled by the worker by source and outcome.",
    labelnames=("source", "outcome"),
)

ROWS_PROCESSED_TOTAL = Counter(
    "dockwatch_worker_rows_processed_total",
    "Total valid cleaned rows persisted by the worker.",
    labelnames=("source",),
)

ROWS_REJECTED_TOTAL = Counter(
    "dockwatch_worker_rows_rejected_total",
    "Total invalid rows skipped and counted by the worker.",
    labelnames=("source",),
)

DEAD_LETTERS_TOTAL = Counter(
    "dockwatch_worker_dead_letters_total",
    "Total dead-lettered messages recorded by the worker.",
    labelnames=("source",),
)

BATCH_DURATION_SECONDS = Histogram(
    "dockwatch_worker_batch_duration_seconds",
    "Time spent processing a single staged file batch in seconds.",
    labelnames=("source",),
)


def start_metrics_server(port: int) -> None:
    """Start Prometheus HTTP /metrics endpoint on the configured port."""
    start_http_server(port)
    WORKER_UP.set(1)
    logger.info("Worker Prometheus metrics server listening on :%d", port)
