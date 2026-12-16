"""Redis latest-station state and pub/sub updates for committed worker readings."""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Iterable
from datetime import datetime, timezone
from typing import Any, Callable

import redis
from redis.exceptions import RedisError

from app.cleaning import CleanedStationRecord

logger = logging.getLogger(__name__)

LATEST_STATIONS_KEY = "stations:latest"
STATION_UPDATES_CHANNEL = "stations:updates"
REDIS_ATTEMPTS = 3
REDIS_RETRY_BASE_SECONDS = 0.1

# observed_at is emitted in fixed-width UTC form so lexicographic Lua string
# comparison is equivalent to chronological comparison.
COMPARE_AND_SET_LUA = """
local current_payload = redis.call('HGET', KEYS[1], ARGV[1])
if current_payload then
    local current = cjson.decode(current_payload)
    local current_observed_at = current['observed_at']
    if current_observed_at and current_observed_at >= ARGV[2] then
        return 0
    end
end
redis.call('HSET', KEYS[1], ARGV[1], ARGV[3])
redis.call('PUBLISH', KEYS[2], ARGV[3])
return 1
"""


def _format_observed_at(value: datetime) -> str:
    """Return a fixed-width ISO-8601 UTC value suitable for Lua comparison."""
    if value.tzinfo is None:
        utc_value = value.replace(tzinfo=timezone.utc)
    else:
        utc_value = value.astimezone(timezone.utc)
    return utc_value.isoformat(timespec="microseconds").replace("+00:00", "Z")


def serialize_record(record: CleanedStationRecord) -> str:
    """Serialize only the existing cleaned/database station fields."""
    payload: dict[str, Any] = {
        "source": record.source,
        "station_id": record.station_id,
        "station_name": record.station_name,
        "observed_at": _format_observed_at(record.observed_at),
        "bikes_available": record.bikes_available,
        "ebikes_available": record.ebikes_available,
        "docks_available": record.docks_available,
        "ebike_range_km": record.ebike_range_km,
        "occupancy_pct": record.occupancy_pct,
        "status_label": record.status_label,
        "is_active": record.is_active,
    }
    return json.dumps(payload, separators=(",", ":"), ensure_ascii=False)


class RedisLiveState:
    """Apply committed station readings using atomic Redis compare-and-set."""

    def __init__(self, client: redis.Redis) -> None:
        self._client = client

    def _retry(self, operation: Callable[[], Any]) -> Any:
        for attempt in range(1, REDIS_ATTEMPTS + 1):
            try:
                return operation()
            except RedisError:
                if attempt == REDIS_ATTEMPTS:
                    raise
                time.sleep(REDIS_RETRY_BASE_SECONDS * (2 ** (attempt - 1)))
        raise AssertionError("Unreachable retry state")

    def update_record_if_newer(self, record: CleanedStationRecord) -> bool:
        """Store and publish a record only when it is newer than the current value."""
        payload = serialize_record(record)
        field = f"{record.source}:{record.station_id}"
        observed_at = _format_observed_at(record.observed_at)

        result = self._retry(
            lambda: self._client.eval(
                COMPARE_AND_SET_LUA,
                2,
                LATEST_STATIONS_KEY,
                STATION_UPDATES_CHANNEL,
                field,
                observed_at,
                payload,
            )
        )
        return bool(result)

    def update_records(self, records: Iterable[CleanedStationRecord]) -> tuple[int, int]:
        """Update a batch, stopping further Redis calls after a connection failure.

        PostgreSQL has already committed when this method is called. A Redis outage
        is logged and reported to the caller but must not turn a committed batch
        into a RabbitMQ dead letter.
        """
        record_list = list(records)
        updated = 0
        failed = 0
        for index, record in enumerate(record_list):
            try:
                if self.update_record_if_newer(record):
                    updated += 1
            except RedisError:
                failed = len(record_list) - index
                logger.exception(
                    "Redis update failed after PostgreSQL commit; skipping remaining %d station update(s)",
                    failed,
                )
                break
        return updated, failed

    def close(self) -> None:
        """Close the Redis client and its connection pool."""
        self._client.close()
