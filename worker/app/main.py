"""DockWatch worker entrypoint: consumes ingest.files and ingest.dead on one BlockingConnection."""

from __future__ import annotations

import json
import logging
import signal
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pika
import pika.exceptions
import psycopg
import redis

from app.cleaning import clean_batch, parse_utc_timestamp
from app.config import WorkerSettings, load_settings
from app.db import (
    connect_with_retry,
    ensure_connection,
    maybe_cleanup_old_readings,
    mark_batch_processing,
    process_batch,
)
from app.dead_letter import handle_dead_letter_message
from app.metrics import (
    BATCH_DURATION_SECONDS,
    BATCHES_TOTAL,
    ROWS_PROCESSED_TOTAL,
    ROWS_REJECTED_TOTAL,
    DEAD_LETTERS_TOTAL,
    start_metrics_server,
)
from app.live import RedisLiveState
from app.parsers import InvalidHeaderError, InvalidPayloadError, parse_staged_file

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [worker] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


def declare_topology(
    channel: pika.adapters.blocking_connection.BlockingChannel,
    settings: WorkerSettings,
) -> None:
    """Declare exchanges and queues with arguments identical to the ingestor publisher."""
    channel.exchange_declare(
        exchange=settings.rabbitmq_exchange,
        exchange_type="direct",
        durable=True,
    )
    channel.exchange_declare(
        exchange=settings.rabbitmq_dlx_exchange,
        exchange_type="direct",
        durable=True,
    )
    channel.queue_declare(
        queue=settings.rabbitmq_queue,
        durable=True,
        arguments={
            "x-queue-type": "quorum",
            "x-delivery-limit": settings.rabbitmq_delivery_limit,
            "x-dead-letter-exchange": settings.rabbitmq_dlx_exchange,
            "x-dead-letter-routing-key": settings.rabbitmq_dlq_routing_key,
        },
    )
    channel.queue_bind(
        queue=settings.rabbitmq_queue,
        exchange=settings.rabbitmq_exchange,
        routing_key=settings.rabbitmq_routing_key,
    )
    channel.queue_declare(
        queue=settings.rabbitmq_dlq,
        durable=True,
    )
    channel.queue_bind(
        queue=settings.rabbitmq_dlq,
        exchange=settings.rabbitmq_dlx_exchange,
        routing_key=settings.rabbitmq_dlq_routing_key,
    )


class WorkerRunner:
    """Single-connection, prefetch-1 worker handling staged files and dead letters."""

    def __init__(self, settings: WorkerSettings) -> None:
        self._settings = settings
        self._live_state = RedisLiveState(
            redis.Redis(
                host=settings.redis_host,
                port=settings.redis_port,
                decode_responses=True,
                socket_connect_timeout=1,
                socket_timeout=1,
            )
        )
        self._db_conn: psycopg.Connection[Any] | None = None
        self._rmq_conn: pika.BlockingConnection | None = None
        self._rmq_channel: pika.adapters.blocking_connection.BlockingChannel | None = None
        self._last_cleanup_monotonic: float | None = None
        self._stopping = False

    def get_db_conn(self) -> psycopg.Connection[Any]:
        self._db_conn = ensure_connection(self._db_conn, self._settings)
        return self._db_conn

    def reset_db_conn(self) -> None:
        if self._db_conn is not None:
            try:
                self._db_conn.close()
            except psycopg.Error:
                pass
            finally:
                self._db_conn = None

    def request_stop(self, signum: int, _frame: Any) -> None:
        logger.info("Received signal %d; stopping worker gracefully", signum)
        self._stopping = True
        if self._rmq_conn is not None and self._rmq_conn.is_open:
            try:
                self._rmq_conn.add_callback_threadsafe(self._stop_consuming)
            except Exception:
                pass

    def _stop_consuming(self) -> None:
        if self._rmq_channel is not None and self._rmq_channel.is_open:
            self._rmq_channel.stop_consuming()

    def _handle_ingest_message(
        self,
        channel: pika.adapters.blocking_connection.BlockingChannel,
        method: pika.spec.Basic.Deliver,
        _properties: pika.BasicProperties,
        body: bytes,
    ) -> None:
        started = time.monotonic()
        source = "unknown"

        try:
            message = json.loads(body.decode("utf-8"))
            if not isinstance(message, dict):
                raise ValueError("Queue message body must be a JSON object.")
            batch_id = str(message["batch_id"]).strip()
            source = str(message["source"]).strip()
            file_path_str = str(message["file_path"]).strip()
            fetched_at_raw = message.get("fetched_at")
            if not batch_id or not source or not file_path_str:
                raise ValueError("Queue message missing batch_id, source, or file_path.")
            recorded_at = (
                parse_utc_timestamp(fetched_at_raw)
                if fetched_at_raw is not None
                else datetime.now(timezone.utc)
            )
        except Exception:
            logger.exception("Malformed queue message; rejecting with requeue=True")
            BATCHES_TOTAL.labels(source=source, outcome="rejected").inc()
            channel.basic_reject(delivery_tag=method.delivery_tag, requeue=True)
            return

        file_path = Path(file_path_str)
        try:
            mark_batch_processing(
                conn=self.get_db_conn(),
                batch_id=batch_id,
                source=source,
                file_path=file_path_str,
            )
        except Exception:
            logger.exception("Database error while marking batch %s as processing", batch_id)
            self.reset_db_conn()
            BATCHES_TOTAL.labels(source=source, outcome="rejected").inc()
            channel.basic_reject(delivery_tag=method.delivery_tag, requeue=True)
            return

        try:
            raw_records = parse_staged_file(
                file_path=file_path,
                source=source,
                station_limit=self._settings.station_limit_per_source,
            )
        except (
            OSError,
            UnicodeDecodeError,
            json.JSONDecodeError,
            InvalidHeaderError,
            InvalidPayloadError,
        ):
            logger.exception(
                "Unreadable or invalid file for batch %s (%s); rejecting with requeue=True",
                batch_id,
                file_path,
            )
            BATCHES_TOTAL.labels(source=source, outcome="rejected").inc()
            channel.basic_reject(delivery_tag=method.delivery_tag, requeue=True)
            return

        cleaning_result = clean_batch(raw_records)

        try:
            conn = self.get_db_conn()
            process_batch(
                conn=conn,
                batch_id=batch_id,
                source=source,
                file_path=file_path_str,
                recorded_at=recorded_at,
                cleaning_result=cleaning_result,
            )
        except Exception:
            logger.exception(
                "Database error while committing batch %s (%s); rejecting with requeue=True",
                batch_id,
                source,
            )
            self.reset_db_conn()
            BATCHES_TOTAL.labels(source=source, outcome="rejected").inc()
            channel.basic_reject(delivery_tag=method.delivery_tag, requeue=True)
            return

        # PostgreSQL is committed. Update Redis before acking; Redis failures are
        # bounded and logged so a committed batch is not dead-lettered as failed.
        redis_updated, redis_failed = self._live_state.update_records(cleaning_result.records)
        if redis_failed:
            logger.warning(
                "Batch %s committed to PostgreSQL; Redis updates failed for %d station(s) "
                "after retries (updated=%d)",
                batch_id,
                redis_failed,
                redis_updated,
            )

        # Acknowledge ONLY after the database commit and Redis update attempt
        channel.basic_ack(delivery_tag=method.delivery_tag)

        elapsed = time.monotonic() - started
        BATCH_DURATION_SECONDS.labels(source=source).observe(elapsed)
        BATCHES_TOTAL.labels(source=source, outcome="done").inc()
        ROWS_PROCESSED_TOTAL.labels(source=source).inc(len(cleaning_result.records))
        if cleaning_result.rows_rejected:
            ROWS_REJECTED_TOTAL.labels(source=source).inc(cleaning_result.rows_rejected)

        logger.info(
            "Committed batch %s (%s): processed=%d rejected=%d dups_removed=%d in %.3fs",
            batch_id,
            source,
            len(cleaning_result.records),
            cleaning_result.rows_rejected,
            cleaning_result.duplicates_removed,
            elapsed,
        )

        try:
            self._last_cleanup_monotonic, deleted = maybe_cleanup_old_readings(
                conn=self.get_db_conn(),
                retention_days=self._settings.data_retention_days,
                last_cleanup_monotonic=self._last_cleanup_monotonic,
            )
            if deleted:
                logger.info("Hourly retention cleanup deleted %d old reading(s)", deleted)
        except Exception:
            logger.warning("Retention cleanup failed; will retry on later cycle.", exc_info=True)
            self.reset_db_conn()

    def _handle_dlq_message(
        self,
        channel: pika.adapters.blocking_connection.BlockingChannel,
        method: pika.spec.Basic.Deliver,
        properties: pika.BasicProperties,
        body: bytes,
    ) -> None:
        handle_dead_letter_message(
            channel=channel,
            method=method,
            properties=properties,
            body=body,
            get_db_conn=self.get_db_conn,
            reset_db_conn=self.reset_db_conn,
        )

    def run(self) -> None:
        """Connect to PostgreSQL and RabbitMQ and consume ingest + dead-letter queues."""
        start_metrics_server(self._settings.metrics_port)
        for source in (
            self._settings.gbfs_source_id,
            self._settings.citybikes_source_id,
            self._settings.csv_source_id,
        ):
            DEAD_LETTERS_TOTAL.labels(source=source).inc(0)
        self._db_conn = connect_with_retry(self._settings)

        credentials = pika.PlainCredentials(
            self._settings.rabbitmq_user,
            self._settings.rabbitmq_password,
        )
        params = pika.ConnectionParameters(
            host=self._settings.rabbitmq_host,
            port=self._settings.rabbitmq_port,
            credentials=credentials,
            heartbeat=60,
            blocked_connection_timeout=30,
        )

        while not self._stopping:
            try:
                connection = pika.BlockingConnection(params)
                self._rmq_conn = connection
                channel = connection.channel()
                self._rmq_channel = channel
                declare_topology(channel, self._settings)
                channel.basic_qos(prefetch_count=1)
                channel.basic_consume(
                    queue=self._settings.rabbitmq_queue,
                    on_message_callback=self._handle_ingest_message,
                    auto_ack=False,
                )
                channel.basic_consume(
                    queue=self._settings.rabbitmq_dlq,
                    on_message_callback=self._handle_dlq_message,
                    auto_ack=False,
                )
                logger.info(
                    "Worker consuming %s and %s (prefetch=1, station_limit=%d)",
                    self._settings.rabbitmq_queue,
                    self._settings.rabbitmq_dlq,
                    self._settings.station_limit_per_source,
                )
                channel.start_consuming()
            except pika.exceptions.AMQPError as exc:
                if self._stopping:
                    break
                logger.warning("RabbitMQ connection lost (%s); reconnecting in 3s...", exc)
                time.sleep(3.0)
            finally:
                if self._rmq_conn is not None and self._rmq_conn.is_open:
                    try:
                        self._rmq_conn.close()
                    except pika.exceptions.AMQPError:
                        pass
                self._rmq_channel = None
                self._rmq_conn = None

        self.reset_db_conn()
        self._live_state.close()


def main() -> None:
    settings = load_settings()
    runner = WorkerRunner(settings)
    signal.signal(signal.SIGINT, runner.request_stop)
    signal.signal(signal.SIGTERM, runner.request_stop)
    runner.run()


if __name__ == "__main__":
    main()
