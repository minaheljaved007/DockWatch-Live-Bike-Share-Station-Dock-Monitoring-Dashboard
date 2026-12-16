"""Worker configuration loaded strictly from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass

REQUIRED_ENV_VARS = (
    "STATION_LIMIT_PER_SOURCE",
    "GBFS_SOURCE_ID",
    "CITYBIKES_SOURCE_ID",
    "CSV_SOURCE_ID",
    "STAGING_DIR",
    "POSTGRES_HOST",
    "POSTGRES_PORT",
    "POSTGRES_DB",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "RABBITMQ_HOST",
    "RABBITMQ_PORT",
    "RABBITMQ_USER",
    "RABBITMQ_PASSWORD",
    "RABBITMQ_EXCHANGE",
    "RABBITMQ_QUEUE",
    "RABBITMQ_ROUTING_KEY",
    "RABBITMQ_DLX_EXCHANGE",
    "RABBITMQ_DLQ",
    "RABBITMQ_DLQ_ROUTING_KEY",
    "REDIS_HOST",
    "REDIS_PORT",
)


@dataclass(frozen=True)
class WorkerSettings:
    """Validated settings for the DockWatch worker service."""

    station_limit_per_source: int
    gbfs_source_id: str
    citybikes_source_id: str
    csv_source_id: str
    staging_dir: str
    postgres_host: str
    postgres_port: int
    postgres_db: str
    postgres_user: str
    postgres_password: str
    rabbitmq_host: str
    rabbitmq_port: int
    rabbitmq_user: str
    rabbitmq_password: str
    rabbitmq_exchange: str
    rabbitmq_queue: str
    rabbitmq_routing_key: str
    rabbitmq_dlx_exchange: str
    rabbitmq_dlq: str
    rabbitmq_dlq_routing_key: str
    rabbitmq_delivery_limit: int
    redis_host: str
    redis_port: int
    data_retention_days: int
    metrics_port: int


def _parse_int(name: str, raw: str, minimum: int = 1) -> int:
    try:
        value = int(raw, 10)
    except ValueError as exc:
        raise ValueError(f"Environment variable {name} must be an integer, got {raw!r}.") from exc
    if value < minimum:
        raise ValueError(f"Environment variable {name} must be >= {minimum}, got {value}.")
    return value


def load_settings() -> WorkerSettings:
    """Load worker settings from os.environ and raise ValueError on missing/invalid values."""
    missing = [name for name in REQUIRED_ENV_VARS if not os.environ.get(name, "").strip()]
    if missing:
        raise ValueError(
            f"Missing required environment variable(s) for worker: {', '.join(missing)}"
        )

    rabbitmq_user = os.environ["RABBITMQ_USER"].strip()
    if rabbitmq_user.lower() == "guest":
        raise ValueError("RABBITMQ_USER must not be 'guest' (guest is restricted to localhost).")

    return WorkerSettings(
        station_limit_per_source=_parse_int(
            "STATION_LIMIT_PER_SOURCE",
            os.environ["STATION_LIMIT_PER_SOURCE"].strip(),
            minimum=0,
        ),
        gbfs_source_id=os.environ["GBFS_SOURCE_ID"].strip(),
        citybikes_source_id=os.environ["CITYBIKES_SOURCE_ID"].strip(),
        csv_source_id=os.environ["CSV_SOURCE_ID"].strip(),
        staging_dir=os.environ["STAGING_DIR"].strip(),
        postgres_host=os.environ["POSTGRES_HOST"].strip(),
        postgres_port=_parse_int("POSTGRES_PORT", os.environ["POSTGRES_PORT"].strip()),
        postgres_db=os.environ["POSTGRES_DB"].strip(),
        postgres_user=os.environ["POSTGRES_USER"].strip(),
        postgres_password=os.environ["POSTGRES_PASSWORD"],
        rabbitmq_host=os.environ["RABBITMQ_HOST"].strip(),
        rabbitmq_port=_parse_int("RABBITMQ_PORT", os.environ["RABBITMQ_PORT"].strip()),
        rabbitmq_user=rabbitmq_user,
        rabbitmq_password=os.environ["RABBITMQ_PASSWORD"],
        rabbitmq_exchange=os.environ["RABBITMQ_EXCHANGE"].strip(),
        rabbitmq_queue=os.environ["RABBITMQ_QUEUE"].strip(),
        rabbitmq_routing_key=os.environ["RABBITMQ_ROUTING_KEY"].strip(),
        rabbitmq_dlx_exchange=os.environ["RABBITMQ_DLX_EXCHANGE"].strip(),
        rabbitmq_dlq=os.environ["RABBITMQ_DLQ"].strip(),
        rabbitmq_dlq_routing_key=os.environ["RABBITMQ_DLQ_ROUTING_KEY"].strip(),
        rabbitmq_delivery_limit=_parse_int(
            "RABBITMQ_DELIVERY_LIMIT",
            os.environ.get("RABBITMQ_DELIVERY_LIMIT", "3").strip(),
        ),
        redis_host=os.environ["REDIS_HOST"].strip(),
        redis_port=_parse_int("REDIS_PORT", os.environ["REDIS_PORT"].strip()),
        data_retention_days=_parse_int(
            "DATA_RETENTION_DAYS",
            os.environ.get("DATA_RETENTION_DAYS", "7").strip(),
        ),
        metrics_port=_parse_int(
            "WORKER_METRICS_PORT",
            os.environ.get("WORKER_METRICS_PORT", "8000").strip(),
        ),
    )
