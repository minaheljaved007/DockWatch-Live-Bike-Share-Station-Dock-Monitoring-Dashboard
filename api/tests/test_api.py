"""Focused Phase 3 API and WebSocket tests."""

from __future__ import annotations

import json

import httpx
import pytest


@pytest.mark.anyio
async def test_phase3_health_and_openapi_routes() -> None:
    async with httpx.AsyncClient(base_url="http://127.0.0.1:8001", timeout=10.0) as client:
        health = await client.get("/api/health")
        assert health.status_code == 200
        body = health.json()
        assert body["app_version"] == "1.0.0"
        assert body["postgres"]["status"] in {"ok", "degraded"}
        assert body["redis"]["status"] in {"ok", "degraded"}

        openapi = await client.get("/openapi.json")
        assert openapi.status_code == 200
        paths = openapi.json()["paths"]
        assert "/api/stations" in paths
        assert "/api/stations/{source}/{station_id}" in paths
        assert "/api/summary" in paths
        assert "/api/trend" in paths
        assert "/api/health" in paths


@pytest.mark.anyio
async def test_phase3_rest_routes_and_source_filter() -> None:
    async with httpx.AsyncClient(base_url="http://127.0.0.1:8001", timeout=10.0) as client:
        stations = await client.get("/api/stations")
        assert stations.status_code == 200
        assert isinstance(stations.json(), list)

        lyft = await client.get("/api/stations", params={"source": "lyft_bay"})
        assert lyft.status_code == 200
        assert all(row["source"] == "lyft_bay" for row in lyft.json())

        summary = await client.get("/api/summary")
        assert summary.status_code == 200
        summary_body = summary.json()
        assert set(summary_body) == {
            "bikes_available",
            "alert_count",
            "last_update",
            "latest_batch_latency_seconds",
        }

        trend = await client.get("/api/trend", params={"hours": 24})
        assert trend.status_code == 200
        assert isinstance(trend.json(), list)


@pytest.mark.anyio
async def test_phase3_station_detail_and_missing_station() -> None:
    async with httpx.AsyncClient(base_url="http://127.0.0.1:8001", timeout=10.0) as client:
        missing = await client.get("/api/stations/missing_phase3/source_phase3")
        assert missing.status_code == 404

        stations = await client.get("/api/stations", params={"source": "lyft_bay"})
        if stations.json():
            station = stations.json()[0]
            detail = await client.get(
                f"/api/stations/{station['source']}/{station['station_id']}"
            )
            assert detail.status_code == 200
            body = detail.json()
            assert set(body) == {"station", "history"}


@pytest.mark.anyio
async def test_phase3_trend_hours_validation() -> None:
    async with httpx.AsyncClient(base_url="http://127.0.0.1:8001", timeout=10.0) as client:
        invalid = await client.get("/api/trend", params={"hours": 25})
        assert invalid.status_code == 422
