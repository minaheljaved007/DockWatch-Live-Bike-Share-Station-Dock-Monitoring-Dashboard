"""FastAPI application startup and routing."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, WebSocket

from app.config import load_settings
from app.db import ApiDatabase
from app.redis_client import RedisState
from app.routes import router
from app.websocket import live_connections, websocket_endpoint


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = load_settings()
    app.state.settings = settings
    app.state.db = ApiDatabase(settings)
    app.state.redis = RedisState(settings.redis_host, settings.redis_port)
    await app.state.db.open()

    import asyncio
    pubsub_task = asyncio.create_task(live_connections.run_pubsub(app.state.redis))
    try:
        yield
    finally:
        pubsub_task.cancel()
        try:
            await pubsub_task
        except asyncio.CancelledError:
            pass
        await app.state.redis.close()
        await app.state.db.close()


app = FastAPI(title="DockWatch API", version="1.0.0", lifespan=lifespan)
app.include_router(router)


@app.websocket("/ws")
async def ws(websocket: WebSocket) -> None:
    await websocket_endpoint(websocket)
