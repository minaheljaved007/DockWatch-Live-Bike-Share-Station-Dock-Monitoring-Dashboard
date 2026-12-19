"""DockWatch REST endpoints."""

from __future__ import annotations

import asyncio
import urllib.request

from fastapi import APIRouter, HTTPException, Query, Request

router = APIRouter(prefix="/api")


def _fetch_citybikes_remaining_limit(base_url: str) -> int | None:
    try:
        with urllib.request.urlopen(base_url.rstrip("/") + "/metrics", timeout=2) as response:
            metrics = response.read().decode("utf-8", "replace")
    except Exception:
        return None
    metric_name = "dockwatch_citybikes_ratelimit_remaining_hour"
    for line in metrics.splitlines():
        if line.startswith(metric_name):
            try:
                return int(float(line.rsplit(" ", 1)[1]))
            except (IndexError, ValueError):
                return None
    return None


@router.get("/stations")
async def stations(
    request: Request,
    source: str | None = Query(default=None),
    status: str | None = Query(default=None),
):
    app = request.app
    if app.state.redis is not None:
        try:
            rows = await app.state.redis.latest()
            if rows:
                if source:
                    rows = [row for row in rows if row["source"] == source]
                if status:
                    rows = [row for row in rows if row["status_label"] == status]
                return sorted(rows, key=lambda row: (row["source"], row["station_id"]))
        except Exception:
            pass
    rows = await app.state.db.stations_from_postgres(source)
    if status:
        rows = [row for row in rows if row["status_label"] == status]
    return sorted(rows, key=lambda row: (row["source"], row["station_id"]))


@router.get("/stations/{source}/{station_id}")
async def station_detail(request: Request, source: str, station_id: str):
    latest, history = await request.app.state.db.station_detail(source, station_id)
    if latest is None:
        raise HTTPException(status_code=404, detail="Station not found")
    return {"station": latest, "history": history}


@router.get("/summary")
async def summary(request: Request):
    return await request.app.state.db.summary()


@router.get("/trend")
async def trend(
    request: Request,
    hours: int = Query(default=24, ge=1, le=24),
    source: str | None = Query(default=None),
):
    return await request.app.state.db.trend(hours, source)


@router.get("/health")
async def health(request: Request):
    postgres_status = "ok"
    postgres_detail = None
    redis_status = "ok"
    redis_detail = None
    try:
        await request.app.state.db.ping()
    except Exception as exc:
        postgres_status = "degraded"
        postgres_detail = str(exc)
    try:
        await request.app.state.redis.ping()
    except Exception as exc:
        redis_status = "degraded"
        redis_detail = str(exc)

    status = "ok" if postgres_status == "ok" and redis_status == "ok" else "degraded"
    remaining_limit = await asyncio.to_thread(
        _fetch_citybikes_remaining_limit,
        request.app.state.settings.pushgateway_url,
    )
    return {
        "status": status,
        "app_version": request.app.state.settings.app_version,
        "environment": request.app.state.settings.app_env,
        "postgres": {"status": postgres_status, "detail": postgres_detail},
        "redis": {"status": redis_status, "detail": redis_detail},
        "citybikes_remaining_limit": remaining_limit,
    }
