"""Focused API integration tests through the Nginx dashboard proxy."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import time
from pathlib import Path

import httpx
import pytest


def _load_dashboard_port() -> str:
    if os.environ.get("DASHBOARD_PORT"):
        return os.environ["DASHBOARD_PORT"]
    env_path = Path(__file__).resolve().parents[2] / ".env"
    if env_path.exists():
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if line.startswith("DASHBOARD_PORT="):
                value = line.split("=", 1)[1].strip()
                if value:
                    return value
    return "8088"


DASHBOARD_PORT = _load_dashboard_port()
DASHBOARD_BASE_URL = f"http://127.0.0.1:{DASHBOARD_PORT}"


@pytest.mark.anyio
async def test_phase3_health_and_openapi_routes() -> None:
    async with httpx.AsyncClient(base_url=DASHBOARD_BASE_URL, timeout=10.0) as client:
        health = await client.get("/api/health")
        assert health.status_code == 200
        body = health.json()
        assert body["app_version"] == "1.0.0"
        assert body["postgres"]["status"] in {"ok", "degraded"}
        assert body["redis"]["status"] in {"ok", "degraded"}



@pytest.mark.anyio
async def test_phase3_rest_routes_and_source_filter() -> None:
    async with httpx.AsyncClient(base_url=DASHBOARD_BASE_URL, timeout=10.0) as client:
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
    async with httpx.AsyncClient(base_url=DASHBOARD_BASE_URL, timeout=10.0) as client:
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
    async with httpx.AsyncClient(base_url=DASHBOARD_BASE_URL, timeout=10.0) as client:
        invalid = await client.get("/api/trend", params={"hours": 25})
        assert invalid.status_code == 422


@pytest.mark.anyio
async def test_ws_burst() -> None:
    """500 Redis pub/sub updates must be drained and broadcast within 5 seconds."""
    import sys

    api_dir = str(Path(__file__).resolve().parents[1])
    saved_app_modules = {
        name: mod
        for name, mod in list(sys.modules.items())
        if name == "app" or name.startswith("app.")
    }
    for name in saved_app_modules:
        sys.modules.pop(name, None)
    sys.path.insert(0, api_dir)
    try:
        spec = importlib.util.spec_from_file_location(
            "dockwatch_api_ws_test",
            Path(__file__).resolve().parents[1] / "app" / "websocket.py",
        )
        assert spec and spec.loader
        ws_mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ws_mod)
    finally:
        sys.path.remove(api_dir)
        for name in [n for n in list(sys.modules) if n == "app" or n.startswith("app.")]:
            sys.modules.pop(name, None)
        sys.modules.update(saved_app_modules)

    messages = [
        {
            "type": "message",
            "data": json.dumps(
                {
                    "source": "lyft_bay",
                    "station_id": f"BURST-{i}",
                    "bikes_available": i % 10,
                }
            ),
        }
        for i in range(500)
    ]

    class FakePubSub:
        def __init__(self) -> None:
            self._items = list(messages)

        async def subscribe(self, _channel: str) -> None:
            return None

        async def get_message(self, ignore_subscribe_messages: bool = True, timeout: float = 0.0):
            if self._items:
                return self._items.pop(0)
            await asyncio.sleep(0.01)
            return None

        async def aclose(self) -> None:
            return None

    class FakeRedisClient:
        def pubsub(self) -> FakePubSub:
            return FakePubSub()

    class FakeRedisState:
        client = FakeRedisClient()

    received: dict[str, dict] = {}
    done = asyncio.Event()

    class FakeWebSocket:
        async def send_json(self, payload: dict) -> None:
            for station in payload.get("stations", []):
                received[station["station_id"]] = station
            if len(received) >= 500:
                done.set()

    manager = ws_mod.LiveConnections(batch_seconds=0.25)
    manager.clients.add(FakeWebSocket())

    started = time.monotonic()
    task = asyncio.create_task(manager.run_pubsub(FakeRedisState()))
    try:
        await asyncio.wait_for(done.wait(), timeout=5.0)
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    elapsed = time.monotonic() - started
    assert len(received) == 500
    assert elapsed < 5.0
