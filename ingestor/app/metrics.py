"""Pushgateway metrics helper for the DockWatch ingestor (warning-only until Phase 5)."""

from __future__ import annotations

import logging

from prometheus_client import CollectorRegistry, Gauge, pushadd_to_gateway

logger = logging.getLogger(__name__)

PUSHGATEWAY_JOB = "dockwatch_ingestor"


def push_ingestor_metrics(
    pushgateway_url: str,
    duration_seconds: float,
    files_by_source: dict[str, int],
    errors_by_source: dict[str, int],
    last_success_timestamp: float | None,
    citybikes_remaining_hour: int | None = None,
) -> None:
    """Push cycle metrics to Pushgateway; log a warning if Pushgateway is unreachable."""
    registry = CollectorRegistry()

    duration_gauge = Gauge(
        "dockwatch_ingestor_cycle_duration_seconds",
        "Duration of the most recent DockWatch ingestion cycle in seconds.",
        registry=registry,
    )
    duration_gauge.set(duration_seconds)

    files_gauge = Gauge(
        "dockwatch_ingestor_files_staged",
        "Number of files staged and published in the latest ingestion cycle by source.",
        labelnames=("source",),
        registry=registry,
    )
    for source, count in files_by_source.items():
        files_gauge.labels(source=source).set(count)

    errors_gauge = Gauge(
        "dockwatch_ingestor_errors",
        "Number of errors in the latest ingestion cycle by source.",
        labelnames=("source",),
        registry=registry,
    )
    for source, count in errors_by_source.items():
        errors_gauge.labels(source=source).set(count)

    if last_success_timestamp is not None:
        last_success_gauge = Gauge(
            "dockwatch_ingestor_last_success_timestamp_seconds",
            "Unix timestamp of the last successful DockWatch ingestion cycle.",
            registry=registry,
        )
        last_success_gauge.set(last_success_timestamp)

    if citybikes_remaining_hour is not None:
        ratelimit_gauge = Gauge(
            "dockwatch_citybikes_ratelimit_remaining_hour",
            "Remaining hourly requests reported by CityBikes x-ratelimit-remaining-hour header.",
            registry=registry,
        )
        ratelimit_gauge.set(citybikes_remaining_hour)

    try:
        # Use pushadd_to_gateway so a failed cycle that omits last_success_timestamp
        # preserves the previously recorded success timestamp in Pushgateway.
        pushadd_to_gateway(pushgateway_url, job=PUSHGATEWAY_JOB, registry=registry, timeout=5)
    except Exception as exc:
        logger.warning(
            "Could not push ingestor metrics to Pushgateway at %s (expected before Phase 5): %s",
            pushgateway_url,
            exc,
        )
