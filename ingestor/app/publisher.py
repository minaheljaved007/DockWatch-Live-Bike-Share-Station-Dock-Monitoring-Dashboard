"""RabbitMQ publisher with publisher confirms and PRD-exact quorum queue declarations."""

from __future__ import annotations

import json
import logging
import time
from typing import Any

import pika
import pika.exceptions

from app.config import IngestorSettings

logger = logging.getLogger(__name__)


class PublishError(RuntimeError):
    """Raised when a staged file message cannot be confirmed by RabbitMQ."""


def declare_topology(
    channel: pika.adapters.blocking_connection.BlockingChannel,
    settings: IngestorSettings,
) -> None:
    """Declare exchanges and queues with arguments identical to the worker consumers."""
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


class RabbitMQPublisher:
    """Blocking RabbitMQ publisher enabling publisher confirms for staged batch messages."""

    def __init__(self, settings: IngestorSettings) -> None:
        self._settings = settings
        self._connection: pika.BlockingConnection | None = None
        self._channel: pika.adapters.blocking_connection.BlockingChannel | None = None

    def connect(self, max_attempts: int = 3, base_backoff: float = 1.0) -> None:
        """Connect to RabbitMQ, enable publisher confirms, and declare topology."""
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

        last_exc: Exception | None = None
        for attempt in range(1, max_attempts + 1):
            try:
                connection = pika.BlockingConnection(params)
                channel = connection.channel()
                channel.confirm_delivery()
                declare_topology(channel, self._settings)
                self._connection = connection
                self._channel = channel
                return
            except pika.exceptions.AMQPError as exc:
                last_exc = exc
                logger.warning(
                    "RabbitMQ connect/declare attempt %d/%d failed: %s",
                    attempt,
                    max_attempts,
                    exc,
                )
                if attempt < max_attempts:
                    time.sleep(base_backoff * (2 ** (attempt - 1)))

        raise PublishError(f"Unable to connect to RabbitMQ after {max_attempts} attempts.") from last_exc

    def close(self) -> None:
        """Close channel and connection safely."""
        if self._connection is not None:
            try:
                if self._connection.is_open:
                    self._connection.close()
            except pika.exceptions.AMQPError:
                logger.warning("Ignored error while closing RabbitMQ connection.", exc_info=True)
            finally:
                self._connection = None
                self._channel = None

    def __enter__(self) -> "RabbitMQPublisher":
        self.connect()
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()

    def publish_batch(
        self,
        batch_id: str,
        source: str,
        file_path: str,
        fetched_at: str,
    ) -> None:
        """Publish one persistent queue message and wait for broker confirm."""
        payload = {
            "batch_id": batch_id,
            "source": source,
            "file_path": file_path,
            "fetched_at": fetched_at,
        }
        body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        properties = pika.BasicProperties(
            delivery_mode=2,
            content_type="application/json",
            message_id=batch_id,
        )

        for attempt in range(1, 3):
            if self._channel is None or not self._channel.is_open:
                self.connect()
            assert self._channel is not None
            try:
                self._channel.basic_publish(
                    exchange=self._settings.rabbitmq_exchange,
                    routing_key=self._settings.rabbitmq_routing_key,
                    body=body,
                    properties=properties,
                    mandatory=True,
                )
                return
            except (
                pika.exceptions.UnroutableError,
                pika.exceptions.NackError,
                pika.exceptions.AMQPError,
            ) as exc:
                logger.warning("RabbitMQ publish attempt %d/2 failed for %s: %s", attempt, batch_id, exc)
                self.close()
                if attempt == 2:
                    raise PublishError(
                        f"Failed to confirm publish for batch {batch_id} ({source})"
                    ) from exc
                time.sleep(1.0)
