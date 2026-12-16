"""Dead-letter consumer handler sharing the worker's single RabbitMQ BlockingConnection."""

from __future__ import annotations

import json
import logging
from typing import Any, Callable

import pika
import psycopg

from app.db import record_dead_letter
from app.metrics import DEAD_LETTERS_TOTAL

logger = logging.getLogger(__name__)


def _decode_header_value(value: Any) -> Any:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    if isinstance(value, list):
        return [_decode_header_value(item) for item in value]
    if isinstance(value, dict):
        return {_decode_header_value(k): _decode_header_value(v) for k, v in value.items()}
    return value


def extract_dead_letter_info(
    properties: pika.BasicProperties | None,
    body_text: str,
) -> tuple[str | None, str | None, str | None, str]:
    """Extract batch metadata and RabbitMQ death/delivery headers for dead_letters."""
    batch_id: str | None = None
    source: str | None = None
    file_path: str | None = None

    try:
        parsed = json.loads(body_text)
        if isinstance(parsed, dict):
            batch_id = parsed.get("batch_id")
            source = parsed.get("source")
            file_path = parsed.get("file_path")
    except json.JSONDecodeError:
        pass

    headers = _decode_header_value(properties.headers) if (properties and properties.headers) else {}
    reason_parts: list[str] = []
    if isinstance(headers, dict):
        if "x-first-death-reason" in headers:
            reason_parts.append(f"reason={headers['x-first-death-reason']}")
        if "x-delivery-count" in headers:
            reason_parts.append(f"x-delivery-count={headers['x-delivery-count']}")
        if "x-death" in headers and isinstance(headers["x-death"], list) and headers["x-death"]:
            first_death = headers["x-death"][0]
            if isinstance(first_death, dict) and "count" in first_death:
                reason_parts.append(f"x-death-count={first_death['count']}")

    reason = "; ".join(reason_parts) if reason_parts else "Exceeded delivery limit"
    return (
        str(batch_id) if batch_id is not None else None,
        str(source) if source is not None else None,
        str(file_path) if file_path is not None else None,
        reason,
    )


def handle_dead_letter_message(
    channel: pika.adapters.blocking_connection.BlockingChannel,
    method: pika.spec.Basic.Deliver,
    properties: pika.BasicProperties,
    body: bytes,
    get_db_conn: Callable[[], psycopg.Connection[Any]],
    reset_db_conn: Callable[[], None],
) -> None:
    """Persist a dead-lettered message to PostgreSQL and ack only after commit."""
    body_text = body.decode("utf-8", errors="replace")
    batch_id, source, file_path, reason = extract_dead_letter_info(properties, body_text)

    try:
        conn = get_db_conn()
        record_dead_letter(
            conn=conn,
            batch_id=batch_id,
            payload_text=body_text,
            reason=reason,
            source=source,
            file_path=file_path,
        )
    except Exception:
        logger.exception("Database failure while recording dead letter for batch %s", batch_id)
        reset_db_conn()
        channel.basic_reject(delivery_tag=method.delivery_tag, requeue=True)
        return

    DEAD_LETTERS_TOTAL.labels(source=source or "unknown").inc()
    channel.basic_ack(delivery_tag=method.delivery_tag)
    logger.warning(
        "Recorded dead letter batch_id=%s source=%s (%s)",
        batch_id,
        source,
        reason,
    )
