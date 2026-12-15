"""Worker configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class WorkerSettings:
    """Configuration settings for the DockWatch worker service."""

    station_limit_per_source: int
    gbfs_source_id: str
    citybikes_source_id: str
    csv_source_id: str
    postgres_host: str
    postgres_port: int
    postgres_db: str
    postgres_user: str
    postgres_password: str
    rabbitmq_host: str
    rabbitmq_port: int
    rabbitmq_user: str
    rabbitmq_password: str
    redis_host: str
    redis_port: int
    data_retention_days: int


def load_settings() -> WorkerSettings:
    """Load worker settings from environment variables with safe defaults."""
    return WorkerSettings(
        station_limit_per_source=int(os.getenv("STATION_LIMIT_PER_SOURCE", "250")),
        gbfs_source_id=os.getenv("GBFS_SOURCE_ID", "lyft_bay"),
        citybikes_source_id=os.getenv("CITYBIKES_SOURCE_ID", "santander_cycles"),
        csv_source_id=os.getenv("CSV_SOURCE_ID", "campus_csv"),
        postgres_host=os.getenv("POSTGRES_HOST", "postgres"),
        postgres_port=int(os.getenv("POSTGRES_PORT", "5432")),
        postgres_db=os.getenv("POSTGRES_DB", "dockwatch"),
        postgres_user=os.getenv("POSTGRES_USER", "dockwatch"),
        postgres_password=os.getenv("POSTGRES_PASSWORD", ""),
        rabbitmq_host=os.getenv("RABBITMQ_HOST", "rabbitmq"),
        rabbitmq_port=int(os.getenv("RABBITMQ_PORT", "5672")),
        rabbitmq_user=os.getenv("RABBITMQ_USER", "dockwatch"),
        rabbitmq_password=os.getenv("RABBITMQ_PASSWORD", ""),
        redis_host=os.getenv("REDIS_HOST", "redis"),
        redis_port=int(os.getenv("REDIS_PORT", "6379")),
        data_retention_days=int(os.getenv("DATA_RETENTION_DAYS", "7")),
    )
