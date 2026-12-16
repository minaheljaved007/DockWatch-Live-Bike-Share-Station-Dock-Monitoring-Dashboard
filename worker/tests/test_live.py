"""Redis integration tests for worker latest-state compare-and-set and pub/sub."""

from __future__ import annotations

import json
import os
import time
import uuid
from datetime import datetime, timedelta, timezone

import redis

from app.cleaning import CleanedStationRecord
from app.live import (
    LATEST_STATIONS_KEY,
    STATION_UPDATES_CHANNEL,
    RedisLiveState,
)


def _record(
    source: str,
    station_id: str,
    observed_at: datetime,
    bikes_available: int,
) -> CleanedStationRecord:
    return CleanedStationRecord(
        source=source,
        station_id=station_id,
        station_name="Redis integration test",
        observed_at=observed_at,
        bikes_available=bikes_available,
        ebikes_available=None,
        docks_available=8,
        ebike_range_km=None,
        occupancy_pct=round(bikes_available / (bikes_available + 8) * 100, 2),
        status_label="Balanced",
        is_active=True,
    )


def _next_message(
    pubsub: redis.client.PubSub,
    source: str,
    station_id: str,
    timeout: float,
) -> dict | None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        message = pubsub.get_message(timeout=0.1)
        if message and message.get("type") == "message":
            payload = json.loads(message["data"])
            if payload.get("source") == source and payload.get("station_id") == station_id:
                return message
    return None


def test_redis_latest_state_rejects_stale_records_and_publishes_winners() -> None:
    client = redis.Redis(
        host=os.environ.get("REDIS_TEST_HOST", "127.0.0.1"),
        port=int(os.environ.get("REDIS_TEST_PORT", "6379")),
        decode_responses=True,
        socket_connect_timeout=1,
        socket_timeout=1,
    )
    source = f"test_{uuid.uuid4().hex}"
    station_id = "station-1"
    field = f"{source}:{station_id}"
    pubsub = client.pubsub()
    live_state = RedisLiveState(client)

    try:
        assert client.ping() is True
        pubsub.subscribe(STATION_UPDATES_CHANNEL)
        deadline = time.monotonic() + 2.0
        while time.monotonic() < deadline:
            subscription = pubsub.get_message(timeout=0.1)
            if subscription and subscription.get("type") == "subscribe":
                break
        else:
            raise AssertionError("Redis pub/sub subscription was not acknowledged")

        observed_at = datetime(2026, 12, 16, 12, 0, 0, tzinfo=timezone.utc)
        first = _record(source, station_id, observed_at, bikes_available=4)
        assert live_state.update_record_if_newer(first) is True

        first_message = _next_message(pubsub, source, station_id, timeout=2.0)
        assert first_message is not None
        first_payload = json.loads(first_message["data"])
        assert first_payload == {
            "source": source,
            "station_id": station_id,
            "station_name": "Redis integration test",
            "observed_at": "2026-12-16T12:00:00.000000Z",
            "bikes_available": 4,
            "ebikes_available": None,
            "docks_available": 8,
            "ebike_range_km": None,
            "occupancy_pct": 33.33,
            "status_label": "Balanced",
            "is_active": True,
        }
        assert client.hget(LATEST_STATIONS_KEY, field) == first_message["data"]

        newer = _record(
            source,
            station_id,
            observed_at + timedelta(seconds=1),
            bikes_available=6,
        )
        assert live_state.update_record_if_newer(newer) is True
        newer_message = _next_message(pubsub, source, station_id, timeout=2.0)
        assert newer_message is not None
        newer_payload = json.loads(newer_message["data"])
        assert newer_payload["observed_at"] == "2026-12-16T12:00:01.000000Z"
        assert newer_payload["bikes_available"] == 6
        assert client.hget(LATEST_STATIONS_KEY, field) == newer_message["data"]

        older = _record(
            source,
            station_id,
            observed_at - timedelta(seconds=1),
            bikes_available=1,
        )
        assert live_state.update_record_if_newer(older) is False
        assert client.hget(LATEST_STATIONS_KEY, field) == newer_message["data"]
        assert _next_message(pubsub, source, station_id, timeout=0.25) is None
    finally:
        pubsub.close()
        client.hdel(LATEST_STATIONS_KEY, field)
        live_state.close()
