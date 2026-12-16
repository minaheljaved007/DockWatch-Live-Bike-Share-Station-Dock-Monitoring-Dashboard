"""Ingestor configuration loaded strictly from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass

REQUIRED_ENV_VARS = (
    "GBFS_SOURCE_ID",
    "GBFS_STATION_INFO_URL",
    "GBFS_STATION_STATUS_URL",
    "CITYBIKES_SOURCE_ID",
    "CITYBIKES_NETWORK_ID",
    "CITYBIKES_API_URL",
    "CSV_SOURCE_ID",
    "CSV_INPUT_DIR",
    "STAGING_DIR",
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
)


@dataclass(frozen=True)
class IngestorSettings:
    """Validated settings for the DockWatch ingestor service."""

    gbfs_source_id: str
    gbfs_station_info_url: str
    gbfs_station_status_url: str
    citybikes_source_id: str
    citybikes_network_id: str
    citybikes_api_url: str
    csv_source_id: str
    csv_input_dir: str
    staging_dir: str
    staging_retention_hours: int
    http_timeout_seconds: int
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
    pushgateway_url: str


def _parse_positive_int(name: str, raw: str) -> int:
    try:
        value = int(raw, 10)
    except ValueError as exc:
        raise ValueError(f"Environment variable {name} must be an integer, got {raw!r}.") from exc
    if value <= 0:
        raise ValueError(f"Environment variable {name} must be > 0, got {value}.")
    return value


def load_settings() -> IngestorSettings:
    """Load ingestor settings from os.environ and raise ValueError on missing/invalid values."""
    missing = [name for name in REQUIRED_ENV_VARS if not os.environ.get(name, "").strip()]
    if missing:
        raise ValueError(
            f"Missing required environment variable(s) for ingestor: {', '.join(missing)}"
        )

    rabbitmq_user = os.environ["RABBITMQ_USER"].strip()
    if rabbitmq_user.lower() == "guest":
        raise ValueError("RABBITMQ_USER must not be 'guest' (guest is restricted to localhost).")

    return IngestorSettings(
        gbfs_source_id=os.environ["GBFS_SOURCE_ID"].strip(),
        gbfs_station_info_url=os.environ["GBFS_STATION_INFO_URL"].strip(),
        gbfs_station_status_url=os.environ["GBFS_STATION_STATUS_URL"].strip(),
        citybikes_source_id=os.environ["CITYBIKES_SOURCE_ID"].strip(),
        citybikes_network_id=os.environ["CITYBIKES_NETWORK_ID"].strip(),
        citybikes_api_url=os.environ["CITYBIKES_API_URL"].strip(),
        csv_source_id=os.environ["CSV_SOURCE_ID"].strip(),
        csv_input_dir=os.environ["CSV_INPUT_DIR"].strip(),
        staging_dir=os.environ["STAGING_DIR"].strip(),
        staging_retention_hours=_parse_positive_int(
            "STAGING_RETENTION_HOURS",
            os.environ.get("STAGING_RETENTION_HOURS", "24").strip(),
        ),
        http_timeout_seconds=_parse_positive_int(
            "HTTP_TIMEOUT_SECONDS",
            os.environ.get("HTTP_TIMEOUT_SECONDS", "15").strip(),
        ),
        rabbitmq_host=os.environ["RABBITMQ_HOST"].strip(),
        rabbitmq_port=_parse_positive_int("RABBITMQ_PORT", os.environ["RABBITMQ_PORT"].strip()),
        rabbitmq_user=rabbitmq_user,
        rabbitmq_password=os.environ["RABBITMQ_PASSWORD"],
        rabbitmq_exchange=os.environ["RABBITMQ_EXCHANGE"].strip(),
        rabbitmq_queue=os.environ["RABBITMQ_QUEUE"].strip(),
        rabbitmq_routing_key=os.environ["RABBITMQ_ROUTING_KEY"].strip(),
        rabbitmq_dlx_exchange=os.environ["RABBITMQ_DLX_EXCHANGE"].strip(),
        rabbitmq_dlq=os.environ["RABBITMQ_DLQ"].strip(),
        rabbitmq_dlq_routing_key=os.environ["RABBITMQ_DLQ_ROUTING_KEY"].strip(),
        rabbitmq_delivery_limit=_parse_positive_int(
            "RABBITMQ_DELIVERY_LIMIT",
            os.environ.get("RABBITMQ_DELIVERY_LIMIT", "3").strip(),
        ),
        pushgateway_url=os.environ.get("PUSHGATEWAY_URL", "http://pushgateway:9091").strip(),
    )
