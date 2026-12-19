"""PostgreSQL read queries and cold-start Redis fallback."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from psycopg_pool import AsyncConnectionPool


class ApiDatabase:
    def __init__(self, settings) -> None:
        conninfo = (
            f"host={settings.postgres_host} port={settings.postgres_port} "
            f"dbname={settings.postgres_db} user={settings.postgres_user} "
            f"password={settings.postgres_password} connect_timeout=5"
        )
        self.pool = AsyncConnectionPool(conninfo, open=False, min_size=1, max_size=5)

    async def open(self) -> None:
        await self.pool.open()

    async def close(self) -> None:
        await self.pool.close()

    async def stations_from_postgres(self, source: str | None = None) -> list[dict]:
        sql = """
            SELECT DISTINCT ON (source, station_id)
                source, station_id, station_name, observed_at, bikes_available,
                ebikes_available, docks_available, ebike_range_km, occupancy_pct,
                status_label, is_active
            FROM station_readings
            WHERE (%s::text IS NULL OR source = %s)
            ORDER BY source, station_id, observed_at DESC
        """
        async with self.pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute(sql, (source, source))
                rows = await cur.fetchall()
        return [dict(zip((
            "source", "station_id", "station_name", "observed_at", "bikes_available",
            "ebikes_available", "docks_available", "ebike_range_km", "occupancy_pct",
            "status_label", "is_active",
        ), row)) for row in rows]

    async def station_detail(self, source: str, station_id: str) -> tuple[dict | None, list[dict]]:
        async with self.pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute("""
                    SELECT source, station_id, station_name, observed_at, bikes_available,
                           ebikes_available, docks_available, ebike_range_km, occupancy_pct,
                           status_label, is_active
                    FROM station_readings
                    WHERE source = %s AND station_id = %s
                    ORDER BY observed_at DESC
                    LIMIT 1
                """, (source, station_id))
                row = await cur.fetchone()
                latest = dict(zip((
                    "source", "station_id", "station_name", "observed_at", "bikes_available",
                    "ebikes_available", "docks_available", "ebike_range_km", "occupancy_pct",
                    "status_label", "is_active",
                ), row)) if row else None

                await cur.execute("""
                    SELECT observed_at, bikes_available, docks_available, occupancy_pct,
                           status_label, is_active
                    FROM station_readings
                    WHERE source = %s AND station_id = %s
                    ORDER BY observed_at DESC
                    LIMIT 24
                """, (source, station_id))
                history_rows = await cur.fetchall()
        history = [dict(zip((
            "observed_at", "bikes_available", "docks_available", "occupancy_pct",
            "status_label", "is_active",
        ), row)) for row in history_rows]
        return latest, history

    async def summary(self) -> dict:
        async with self.pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute("""
                    SELECT DISTINCT ON (source, station_id)
                        source, station_id, bikes_available, status_label,
                        observed_at, is_active
                    FROM station_readings
                    ORDER BY source, station_id, observed_at DESC
                """)
                rows = await cur.fetchall()
                await cur.execute("""
                    SELECT created_at
                    FROM batches
                    WHERE status = 'done'
                    ORDER BY created_at DESC
                    LIMIT 1
                """)
                batch_row = await cur.fetchone()
                await cur.execute("""
                    SELECT NOW()
                """)
                now_row = await cur.fetchone()

        active = [row for row in rows if row[5]]
        bikes = sum(row[2] for row in active)
        alerts = sum(row[3] in ("Empty Alert", "Full Dock Alert") for row in active)
        last_update = max((row[4] for row in rows), default=None)
        latest_batch = batch_row[0] if batch_row else None
        latency = None
        if latest_batch:
            latency = max(0.0, (now_row[0] - latest_batch).total_seconds())
        return {
            "bikes_available": bikes,
            "alert_count": alerts,
            "last_update": last_update,
            "latest_batch_latency_seconds": latency,
        }

    async def trend(self, hours: int, source: str | None) -> list[dict]:
        async with self.pool.connection() as conn:
            async with conn.cursor() as cur:
                source_filter = "AND source = %s" if source is not None else ""
                params = (hours, source) if source is not None else (hours,)
                await cur.execute(f"""
                    WITH latest_per_bucket_source AS (
                        SELECT
                            date_bin(INTERVAL '5 minutes', recorded_at, TIMESTAMPTZ '1970-01-01') AS bucket,
                            source,
                            bikes_total,
                            ROW_NUMBER() OVER (
                                PARTITION BY date_bin(INTERVAL '5 minutes', recorded_at, TIMESTAMPTZ '1970-01-01'), source
                                ORDER BY recorded_at DESC
                            ) AS rn
                        FROM fleet_totals
                        WHERE recorded_at >= NOW() - (%s * INTERVAL '1 hour')
                          {source_filter}
                    )
                    SELECT
                        bucket,
                        {"source" if source is not None else "NULL::text"} AS source,
                        SUM(bikes_total)::integer AS bikes_total
                    FROM latest_per_bucket_source
                    WHERE rn = 1
                    GROUP BY bucket{" , source" if source is not None else ""}
                    ORDER BY bucket ASC
                """, params)
                rows = await cur.fetchall()
        return [dict(zip(("bucket", "source", "bikes_total"), row)) for row in rows]

    async def ping(self) -> bool:
        async with self.pool.connection() as conn:
            async with conn.cursor() as cur:
                await cur.execute("SELECT 1")
                await cur.fetchone()
        return True