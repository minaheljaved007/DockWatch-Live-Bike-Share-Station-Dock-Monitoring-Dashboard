"""End-to-end Phase 2 pipeline tests (imports NO application code).

Communicates directly with RabbitMQ (127.0.0.1) and PostgreSQL (127.0.0.1) while
the ingestor, rabbitmq, postgres, and worker containers are running.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import pika
import psycopg
import redis

REPO_ROOT = Path(__file__).resolve().parents[1]


def _load_env() -> dict[str, str]:
    env: dict[str, str] = {}
    env_path = REPO_ROOT / ".env"
    if env_path.exists():
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            env[key.strip()] = val.strip()
    env.update(os.environ)
    return env


def _pg_connect(env: dict[str, str]) -> psycopg.Connection:
    return psycopg.connect(
        host="127.0.0.1",
        port=int(env.get("POSTGRES_PORT", "5432")),
        dbname=env["POSTGRES_DB"],
        user=env["POSTGRES_USER"],
        password=env["POSTGRES_PASSWORD"],
        connect_timeout=10,
    )


def _redis_connect(env: dict[str, str]) -> redis.Redis:
    return redis.Redis(
        host="127.0.0.1",
        port=int(env.get("REDIS_PORT", "6379")),
        decode_responses=True,
        socket_connect_timeout=5,
        socket_timeout=5,
    )


def _wait_for_redis_station(
    client: redis.Redis,
    field: str,
    timeout_s: float = 10.0,
) -> dict[str, object]:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        raw = client.hget("stations:latest", field)
        if raw is not None:
            return json.loads(raw)
        time.sleep(0.1)
    raise AssertionError(f"Redis hash stations:latest did not contain {field!r}")


def _rmq_connect(env: dict[str, str]) -> pika.BlockingConnection:
    credentials = pika.PlainCredentials(env["RABBITMQ_USER"], env["RABBITMQ_PASSWORD"])
    params = pika.ConnectionParameters(
        host="127.0.0.1",
        port=int(env.get("RABBITMQ_PORT", "5672")),
        credentials=credentials,
        heartbeat=30,
        blocked_connection_timeout=15,
    )
    return pika.BlockingConnection(params)


def _declare_pipeline_topology(
    channel: pika.adapters.blocking_connection.BlockingChannel,
    env: dict[str, str],
) -> None:
    exchange = env["RABBITMQ_EXCHANGE"]
    dlx_exchange = env["RABBITMQ_DLX_EXCHANGE"]
    queue = env["RABBITMQ_QUEUE"]
    routing_key = env["RABBITMQ_ROUTING_KEY"]
    dlq = env["RABBITMQ_DLQ"]
    dlq_routing_key = env["RABBITMQ_DLQ_ROUTING_KEY"]
    delivery_limit = int(env.get("RABBITMQ_DELIVERY_LIMIT", "3"))

    channel.exchange_declare(exchange=exchange, exchange_type="direct", durable=True)
    channel.exchange_declare(exchange=dlx_exchange, exchange_type="direct", durable=True)
    channel.queue_declare(
        queue=queue,
        durable=True,
        arguments={
            "x-queue-type": "quorum",
            "x-delivery-limit": delivery_limit,
            "x-dead-letter-exchange": dlx_exchange,
            "x-dead-letter-routing-key": dlq_routing_key,
        },
    )
    channel.queue_bind(queue=queue, exchange=exchange, routing_key=routing_key)
    channel.queue_declare(queue=dlq, durable=True)
    channel.queue_bind(queue=dlq, exchange=dlx_exchange, routing_key=dlq_routing_key)


def _write_staged_file(container_path: str, content: str) -> None:
    subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "ingestor",
            "python",
            "-c",
            "import sys; from pathlib import Path; Path(sys.argv[1]).write_text(sys.stdin.read(), encoding='utf-8')",
            container_path,
        ],
        cwd=REPO_ROOT,
        input=content,
        text=True,
        check=True,
    )


def _remove_staged_file(container_path: str) -> None:
    subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "ingestor",
            "rm",
            "-f",
            container_path,
        ],
        cwd=REPO_ROOT,
        check=False,
    )


def _publish_batch_message(env: dict[str, str], batch_id: str, source: str, file_path: str) -> None:
    conn = _rmq_connect(env)
    try:
        ch = conn.channel()
        ch.confirm_delivery()
        _declare_pipeline_topology(ch, env)
        payload = {
            "batch_id": batch_id,
            "source": source,
            "file_path": file_path,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
        }
        ch.basic_publish(
            exchange=env["RABBITMQ_EXCHANGE"],
            routing_key=env["RABBITMQ_ROUTING_KEY"],
            body=json.dumps(payload).encode("utf-8"),
            properties=pika.BasicProperties(
                delivery_mode=2,
                content_type="application/json",
                message_id=batch_id,
            ),
            mandatory=True,
        )
    finally:
        conn.close()


def _wait_for_batch_status(
    pg_conn: psycopg.Connection,
    batch_id: str,
    expected_status: str,
    timeout_s: float = 30.0,
) -> tuple[str, int, int]:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        with pg_conn.cursor() as cur:
            cur.execute(
                "SELECT status, rows_processed, rows_rejected FROM batches WHERE batch_id = %s",
                (uuid.UUID(batch_id),),
            )
            row = cur.fetchone()
            pg_conn.commit()
            if row and row[0] == expected_status:
                return row[0], row[1], row[2]
        time.sleep(0.5)
    raise AssertionError(f"Batch {batch_id} did not reach status={expected_status!r} within {timeout_s}s")


def test_pipeline_idempotency() -> None:
    """Publishing the same staged file twice must insert once and add zero rows on rerun."""
    env = _load_env()
    staging_dir = env.get("STAGING_DIR", "/staging")
    source = env.get("CSV_SOURCE_ID", "campus_csv")
    token = uuid.uuid4().hex[:8]
    station_id = f"TEST-IDEMP-{token}"
    observed_at = "2026-12-16T00:00:00Z"
    staged_path = f"{staging_dir}/test_idemp_{token}.csv"

    csv_content = (
        "station_id,observed_at,station_name,bikes_available,docks_available,ebike_range,range_unit\n"
        f"{station_id},{observed_at},Idempotency Test Station,5,7,10.0,miles\n"
    )

    batch_1 = str(uuid.uuid4())
    batch_2 = str(uuid.uuid4())

    _write_staged_file(staged_path, csv_content)
    pg_conn = _pg_connect(env)
    redis_conn = _redis_connect(env)
    redis_field = f"{source}:{station_id}"
    try:
        _publish_batch_message(env, batch_1, source, staged_path)
        status_1, proc_1, rej_1 = _wait_for_batch_status(pg_conn, batch_1, "done")
        assert status_1 == "done"
        assert proc_1 == 1
        assert rej_1 == 0

        with pg_conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) FROM station_readings WHERE source = %s AND station_id = %s",
                (source, station_id),
            )
            count_after_first = cur.fetchone()[0]
        pg_conn.commit()
        assert count_after_first == 1

        # Worker updates the Redis latest hash only after its PostgreSQL commit.
        redis_payload = _wait_for_redis_station(redis_conn, redis_field)
        assert redis_payload == {
            "source": source,
            "station_id": station_id,
            "station_name": "Idempotency Test Station",
            "observed_at": "2026-12-16T00:00:00.000000Z",
            "bikes_available": 5,
            "ebikes_available": None,
            "docks_available": 7,
            "ebike_range_km": 16.09344,
            "occupancy_pct": 41.67,
            "status_label": "Balanced",
            "is_active": True,
        }

        # Reprocess the exact same staged file under a second batch_id
        _publish_batch_message(env, batch_2, source, staged_path)
        status_2, proc_2, rej_2 = _wait_for_batch_status(pg_conn, batch_2, "done")
        assert status_2 == "done"
        assert proc_2 == 1
        assert rej_2 == 0

        with pg_conn.cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) FROM station_readings WHERE source = %s AND station_id = %s",
                (source, station_id),
            )
            count_after_second = cur.fetchone()[0]
        pg_conn.commit()
        assert count_after_second == 1
    finally:
        try:
            with pg_conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM station_readings WHERE source = %s AND station_id = %s",
                    (source, station_id),
                )
                cur.execute(
                    "DELETE FROM fleet_totals WHERE batch_id IN (%s, %s)",
                    (uuid.UUID(batch_1), uuid.UUID(batch_2)),
                )
                cur.execute(
                    "DELETE FROM batches WHERE batch_id IN (%s, %s)",
                    (uuid.UUID(batch_1), uuid.UUID(batch_2)),
                )
            pg_conn.commit()
        finally:
            pg_conn.close()
            try:
                redis_conn.hdel("stations:latest", redis_field)
            finally:
                redis_conn.close()
                _remove_staged_file(staged_path)


def test_rabbitmq_quorum_delivery_limit_attempt_count() -> None:
    """Verify exact RabbitMQ quorum queue delivery attempts with x-delivery-limit=3 and basic_reject."""
    env = _load_env()
    delivery_limit = int(env.get("RABBITMQ_DELIVERY_LIMIT", "3"))
    token = uuid.uuid4().hex[:8]
    probe_exchange = f"test.probe.ex.{token}"
    probe_dlx = f"test.probe.dlx.{token}"
    probe_queue = f"test.probe.files.{token}"
    probe_dlq = f"test.probe.dead.{token}"

    conn = _rmq_connect(env)
    ch = conn.channel()
    ch.confirm_delivery()
    try:
        ch.exchange_declare(exchange=probe_exchange, exchange_type="direct", durable=True)
        ch.exchange_declare(exchange=probe_dlx, exchange_type="direct", durable=True)
        ch.queue_declare(
            queue=probe_queue,
            durable=True,
            arguments={
                "x-queue-type": "quorum",
                "x-delivery-limit": delivery_limit,
                "x-dead-letter-exchange": probe_dlx,
                "x-dead-letter-routing-key": probe_dlq,
            },
        )
        ch.queue_bind(queue=probe_queue, exchange=probe_exchange, routing_key=probe_queue)
        ch.queue_declare(queue=probe_dlq, durable=True)
        ch.queue_bind(queue=probe_dlq, exchange=probe_dlx, routing_key=probe_dlq)

        ch.basic_publish(
            exchange=probe_exchange,
            routing_key=probe_queue,
            body=b'{"probe":"retry-count"}',
            properties=pika.BasicProperties(delivery_mode=2),
            mandatory=True,
        )

        attempts = 0
        dlq_headers: dict | None = None
        deadline = time.monotonic() + 15.0
        while time.monotonic() < deadline:
            method, _props, _body = ch.basic_get(queue=probe_queue, auto_ack=False)
            if method is not None:
                attempts += 1
                ch.basic_reject(delivery_tag=method.delivery_tag, requeue=True)
                continue

            dlq_method, dlq_props, _dlq_body = ch.basic_get(queue=probe_dlq, auto_ack=False)
            if dlq_method is not None:
                dlq_headers = dict(dlq_props.headers or {})
                ch.basic_ack(delivery_tag=dlq_method.delivery_tag)
                break

            time.sleep(0.1)

        assert dlq_headers is not None, "Message did not arrive in dead-letter queue"
        # Quorum queue x-delivery-limit=3 yields 1 initial delivery + 3 redeliveries = 4 total deliveries
        assert attempts == delivery_limit + 1
    finally:
        for q in (probe_queue, probe_dlq):
            try:
                ch.queue_delete(queue=q)
            except pika.exceptions.AMQPError:
                pass
        for ex in (probe_exchange, probe_dlx):
            try:
                ch.exchange_delete(exchange=ex)
            except pika.exceptions.AMQPError:
                pass
        conn.close()


def test_pipeline_dead_letter_end_to_end() -> None:
    """Broken CSV file is retried by workers, dead-lettered to ingest.dead, stored in dead_letters, and marked failed."""
    env = _load_env()
    staging_dir = env.get("STAGING_DIR", "/staging")
    source = env.get("CSV_SOURCE_ID", "campus_csv")
    token = uuid.uuid4().hex[:8]
    staged_path = f"{staging_dir}/test_dlq_{token}.csv"
    batch_id = str(uuid.uuid4())

    broken_csv = "wrong_col_1,wrong_col_2\nbad,row\n"
    _write_staged_file(staged_path, broken_csv)

    pg_conn = _pg_connect(env)
    try:
        _publish_batch_message(env, batch_id, source, staged_path)
        status, _, _ = _wait_for_batch_status(pg_conn, batch_id, "failed", timeout_s=30.0)
        assert status == "failed"

        deadline = time.monotonic() + 10.0
        dl_row = None
        while time.monotonic() < deadline:
            with pg_conn.cursor() as cur:
                cur.execute(
                    "SELECT batch_id, payload, reason FROM dead_letters WHERE batch_id = %s",
                    (uuid.UUID(batch_id),),
                )
                dl_row = cur.fetchone()
            pg_conn.commit()
            if dl_row is not None:
                break
            time.sleep(0.25)

        assert dl_row is not None, f"No dead_letters row found for batch {batch_id}"
        assert str(dl_row[0]) == batch_id
        assert staged_path in dl_row[1]
        assert dl_row[2]
    finally:
        with pg_conn.cursor() as cur:
            cur.execute("DELETE FROM dead_letters WHERE batch_id = %s", (uuid.UUID(batch_id),))
            cur.execute("DELETE FROM batches WHERE batch_id = %s", (uuid.UUID(batch_id),))
        pg_conn.commit()
        pg_conn.close()
        _remove_staged_file(staged_path)
