"""WebSocket snapshot, Redis subscription, batched broadcasts, and reconnection."""

from __future__ import annotations

import asyncio
import json
import logging
import time

from fastapi import WebSocket, WebSocketDisconnect

from app.redis_client import STATION_UPDATES_CHANNEL

logger = logging.getLogger(__name__)


class LiveConnections:
    """Track clients and batch station updates before broadcasting them."""

    def __init__(self, batch_seconds: float = 0.25) -> None:
        self.clients: set[WebSocket] = set()
        self._pending: dict[tuple[str, str], dict] = {}
        self._batch_seconds = batch_seconds

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self.clients.add(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        self.clients.discard(websocket)

    async def queue_update(self, payload: dict) -> None:
        source = str(payload.get("source", ""))
        station_id = str(payload.get("station_id", ""))
        if not source or not station_id:
            return
        self._pending[(source, station_id)] = payload

    async def flush_pending(self) -> None:
        if not self._pending:
            return
        stations = list(self._pending.values())
        self._pending.clear()
        await self.broadcast({"type": "updates", "stations": stations})

    async def broadcast(self, payload: dict) -> None:
        dead: list[WebSocket] = []
        for websocket in tuple(self.clients):
            try:
                await websocket.send_json(payload)
            except (WebSocketDisconnect, RuntimeError, OSError, asyncio.CancelledError):
                dead.append(websocket)
        for websocket in dead:
            self.disconnect(websocket)

    async def run_pubsub(self, redis_state) -> None:
        """Subscribe with bounded reconnect backoff and flush updates in batches."""
        backoff = 0.25
        while True:
            pubsub = None
            try:
                pubsub = redis_state.client.pubsub()
                await pubsub.subscribe(STATION_UPDATES_CHANNEL)
                backoff = 0.25
                while True:
                    message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                    deadline = time.monotonic() + self._batch_seconds
                    while message is not None:
                        if message.get("type") == "message":
                            data = message.get("data")
                            try:
                                payload = json.loads(data) if isinstance(data, str) else data
                            except (json.JSONDecodeError, TypeError):
                                payload = None
                            if isinstance(payload, dict):
                                await self.queue_update(payload)
                        if time.monotonic() >= deadline:
                            break
                        message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=0.0)
                    await asyncio.sleep(self._batch_seconds)
                    await self.flush_pending()
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.warning("Redis Pub/Sub interrupted; retrying in %.2fs: %s", backoff, exc)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2.0, 5.0)
            finally:
                if pubsub is not None:
                    await pubsub.aclose()


live_connections = LiveConnections()


async def websocket_endpoint(websocket: WebSocket) -> None:
    await live_connections.connect(websocket)
    try:
        try:
            snapshot = await websocket.app.state.redis.latest()
            if not snapshot:
                snapshot = await websocket.app.state.db.stations_from_postgres()
        except Exception:
            snapshot = await websocket.app.state.db.stations_from_postgres()
        await websocket.send_json({"type": "snapshot", "stations": snapshot})

        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        live_connections.disconnect(websocket)
