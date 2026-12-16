"""Pydantic response models for the DockWatch API."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class Station(BaseModel):
    source: str
    station_id: str
    station_name: str | None
    observed_at: datetime
    bikes_available: int
    ebikes_available: int | None
    docks_available: int
    ebike_range_km: float | None
    occupancy_pct: float | None
    status_label: str
    is_active: bool


class Summary(BaseModel):
    bikes_available: int
    alert_count: int
    last_update: datetime | None
    latest_batch_latency_seconds: float | None


class TrendPoint(BaseModel):
    bucket: datetime
    source: str | None = None
    bikes_total: int


class HealthDependency(BaseModel):
    status: Literal["ok", "degraded"]
    detail: str | None = None


class Health(BaseModel):
    status: Literal["ok", "degraded"]
    app_version: str
    environment: str
    postgres: HealthDependency
    redis: HealthDependency
    citybikes_remaining_limit: int | None = None
