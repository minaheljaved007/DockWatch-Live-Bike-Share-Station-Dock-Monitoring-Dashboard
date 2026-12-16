"""Redis latest-state reads and Pub/Sub subscription helpers."""

from __future__ import annotations

import json

import redis.asyncio as redis

LATEST_STATIONS_KEY = "stations:latest"
STATION_UPDATES_CHANNEL = "stations:updates"


class RedisState:
    def __init__(self, host: str, port: int) -> None:
        self.client = redis.Redis(
            host=host,
            port=port,
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=2,
        )

    async def latest(self) -> list[dict]:
        raw_values = await self.client.hvals(LATEST_STATIONS_KEY)
        return [json.loads(raw) for raw in raw_values]

    async def close(self) -> None:
        await self.client.aclose()

    async def ping(self) -> bool:
        return bool(await self.client.ping())
