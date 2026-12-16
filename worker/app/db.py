"""PostgreSQL persistence, single-transaction batch upsert, dead letters, and hourly cleanup."""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Any
from uuid import UUID

import psycopg
from psycopg import sql

from app.cleaning import CleaningResult
from app.config import WorkerSettings
from app.status import STATUS_EMPTY_ALERT, STATUS_FULL_DOCK_ALERT

logger = logging.getLogger(__name__)

CLEANUP_LOCK_ID = 724019384712
ALERT_STATUSES = {STATUS_EMPTY_ALERT, STATUS_FULL_DOCK_ALERT}


def connect_with_retry(
    settings: WorkerSettings,
    max_attempts: int = 5,
    base_backoff: float = 1.0,
) -> psycopg.Connection[Any]:
    """Open a PostgreSQL connection with retries for container startup ordering."""
    last_exc: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            return psycopg.connect(
                host=settings.postgres_host,
                port=settings.postgres_port,
                dbname=settings.postgres_db,
                user=settings.postgres_user,
                password=settings.postgres_password,
                connect_timeout=10,
            )
        except psycopg.Error as exc:
            last_exc = exc
            logger.warning(
                "PostgreSQL connection attempt %d/%d failed: %s",
                attempt,
                max_attempts,
                exc,
            )
            if attempt < max_attempts:
                time.sleep(base_backoff * (2 ** (attempt - 1)))

    raise RuntimeError(f"Unable to connect to PostgreSQL after {max_attempts} attempts.") from last_exc


def ensure_connection(
    conn: psycopg.Connection[Any] | None,
    settings: WorkerSettings,
) -> psycopg.Connection[Any]:
    """Return an open PostgreSQL connection, reconnecting if closed or broken."""
    if conn is None or conn.closed:
        return connect_with_retry(settings)
    return conn


def mark_batch_processing(
    conn: psycopg.Connection[Any],
    batch_id: str,
    source: str,
    file_path: str,
) -> None:
    """Persist the processing state before parsing a staged file."""
    batch_uuid = UUID(batch_id)
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO batches (
                    batch_id, source, file_path, status, rows_processed, rows_rejected
                )
                VALUES (%s, %s, %s, 'processing', 0, 0)
                ON CONFLICT (batch_id) DO UPDATE SET
                    source = EXCLUDED.source,
                    file_path = EXCLUDED.file_path,
                    status = 'processing'
                """,
                (batch_uuid, source, file_path),
            )


def process_batch(
    conn: psycopg.Connection[Any],
    batch_id: str,
    source: str,
    file_path: str,
    recorded_at: datetime,
    cleaning_result: CleaningResult,
) -> tuple[int, int, int]:
    """Upsert station_readings, batches, and fleet_totals in a single transaction."""
    batch_uuid = UUID(batch_id)
    records = cleaning_result.records
    active_records = [rec for rec in records if rec.is_active]

    bikes_total = sum(rec.bikes_available for rec in active_records)
    docks_total = sum(rec.docks_available for rec in active_records)
    alert_count = sum(1 for rec in active_records if rec.status_label in ALERT_STATUSES)
    utc_recorded_at = (
        recorded_at.replace(tzinfo=timezone.utc)
        if recorded_at.tzinfo is None
        else recorded_at.astimezone(timezone.utc)
    )

    with conn.transaction():
        with conn.cursor() as cur:
            if records:
                row_placeholder = sql.SQL("(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)")
                values_sql = sql.SQL(", ").join([row_placeholder] * len(records))
                upsert_readings_sql = sql.SQL(
                    """
                    INSERT INTO station_readings (
                        source,
                        station_id,
                        station_name,
                        observed_at,
                        bikes_available,
                        ebikes_available,
                        docks_available,
                        ebike_range_km,
                        occupancy_pct,
                        status_label,
                        is_active
                    )
                    VALUES {values}
                    ON CONFLICT (source, station_id, observed_at) DO UPDATE SET
                        station_name = EXCLUDED.station_name,
                        bikes_available = EXCLUDED.bikes_available,
                        ebikes_available = EXCLUDED.ebikes_available,
                        docks_available = EXCLUDED.docks_available,
                        ebike_range_km = EXCLUDED.ebike_range_km,
                        occupancy_pct = EXCLUDED.occupancy_pct,
                        status_label = EXCLUDED.status_label,
                        is_active = EXCLUDED.is_active
                    """
                ).format(values=values_sql)

                params: list[Any] = []
                for rec in records:
                    params.extend(
                        (
                            rec.source,
                            rec.station_id,
                            rec.station_name,
                            rec.observed_at,
                            rec.bikes_available,
                            rec.ebikes_available,
                            rec.docks_available,
                            rec.ebike_range_km,
                            rec.occupancy_pct,
                            rec.status_label,
                            rec.is_active,
                        )
                    )
                cur.execute(upsert_readings_sql, params)

            cur.execute(
                """
                INSERT INTO batches (
                    batch_id, source, file_path, status, rows_processed, rows_rejected
                )
                VALUES (%s, %s, %s, 'done', %s, %s)
                ON CONFLICT (batch_id) DO UPDATE SET
                    source = EXCLUDED.source,
                    file_path = EXCLUDED.file_path,
                    status = 'done',
                    rows_processed = EXCLUDED.rows_processed,
                    rows_rejected = EXCLUDED.rows_rejected
                """,
                (
                    batch_uuid,
                    source,
                    file_path,
                    len(records),
                    cleaning_result.rows_rejected,
                ),
            )

            cur.execute(
                """
                INSERT INTO fleet_totals (
                    source, recorded_at, batch_id, bikes_total, docks_total, alert_count
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (batch_id) DO UPDATE SET
                    source = EXCLUDED.source,
                    recorded_at = EXCLUDED.recorded_at,
                    bikes_total = EXCLUDED.bikes_total,
                    docks_total = EXCLUDED.docks_total,
                    alert_count = EXCLUDED.alert_count
                """,
                (
                    source,
                    utc_recorded_at,
                    batch_uuid,
                    bikes_total,
                    docks_total,
                    alert_count,
                ),
            )

    return bikes_total, docks_total, alert_count


def record_dead_letter(
    conn: psycopg.Connection[Any],
    batch_id: str | None,
    payload_text: str,
    reason: str,
    source: str | None,
    file_path: str | None,
) -> None:
    """Persist a dead-lettered message and mark its batch row failed in one transaction."""
    parsed_uuid: UUID | None = None
    if batch_id:
        try:
            parsed_uuid = UUID(batch_id)
        except ValueError:
            parsed_uuid = None

    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO dead_letters (batch_id, payload, reason)
                VALUES (%s, %s, %s)
                """,
                (parsed_uuid, payload_text, reason),
            )
            if parsed_uuid is not None:
                cur.execute(
                    """
                    INSERT INTO batches (
                        batch_id, source, file_path, status, rows_processed, rows_rejected
                    )
                    VALUES (%s, %s, %s, 'failed', 0, 0)
                    ON CONFLICT (batch_id) DO UPDATE SET
                        status = 'failed'
                    """,
                    (
                        parsed_uuid,
                        source or "unknown",
                        file_path or "",
                    ),
                )


def maybe_cleanup_old_readings(
    conn: psycopg.Connection[Any],
    retention_days: int,
    last_cleanup_monotonic: float | None,
    interval_seconds: float = 3600.0,
) -> tuple[float, int]:
    """Prune station_readings older than retention_days at most hourly using pg_try_advisory_lock."""
    now = time.monotonic()
    if last_cleanup_monotonic is not None and (now - last_cleanup_monotonic) < interval_seconds:
        return last_cleanup_monotonic, 0

    with conn.cursor() as cur:
        cur.execute("SELECT pg_try_advisory_lock(%s)", (CLEANUP_LOCK_ID,))
        row = cur.fetchone()
        acquired = bool(row and row[0])
    conn.commit()

    if not acquired:
        return now, 0

    deleted = 0
    try:
        with conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    """
                    DELETE FROM station_readings
                    WHERE observed_at < NOW() - make_interval(days => %s)
                    """,
                    (retention_days,),
                )
                deleted = cur.rowcount or 0
    finally:
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT pg_advisory_unlock(%s)", (CLEANUP_LOCK_ID,))
            conn.commit()
        except psycopg.Error:
            logger.warning("Failed releasing advisory cleanup lock.", exc_info=True)

    return now, deleted
