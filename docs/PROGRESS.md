# DockWatch Progress Log

Tracks completed work and upcoming steps per [DockWatch_PRD_v1.2.pdf](DockWatch_PRD_v1.2.pdf).

## Finished

- **Phase 0 (Repo, Compose Infra Skeleton & Config):**
  - Initialized Git repository (`git init`), created `.gitignore`, `.gitattributes`, `.env.example`, `.env`, `README.md`, `data/csv/.gitkeep`, `docs/PROGRESS.md`, `docs/ERRORS.md`.
  - Created Phase 0 `docker-compose.yml` infra skeleton (now pinned to `postgres:18.7-alpine`, `rabbitmq:4.3.9-management-alpine`, and `redis:8.12.2-alpine`; healthchecks, `127.0.0.1` bindings, and log rotation).
  - Created `rabbitmq/enabled_plugins` and `rabbitmq/rabbitmq.conf`.
  - Created fixture files in `worker/tests/fixtures/` (`gbfs_station_information.json`, `gbfs_station_status.json`, `citybikes_santander.json`).
- **Phase 1 (Database, CSV Generator, Parsers, Cleaning, Status, Unit Tests):**
  - Created `database/init.sql` (`station_readings`, `batches`, `dead_letters`, `fleet_totals`, constraints, and indexes).
  - Created `ingestor/scripts/make_test_csv.py` (campus CSV generator with miles, duplicates, missing fields, negative counts, and `--bad-header` mode).
  - Created `worker/app/__init__.py`, `config.py`, `status.py`, `parsers.py`, `cleaning.py`.
  - Created `requirements-dev.txt` and unit tests in `worker/tests/` (`conftest.py`, `test_status.py`, `test_cleaning.py`, `test_parsers.py`).
  - Verified all 42 Phase 1 unit tests pass against real GBFS, CityBikes, and CSV fixtures.
- **Phase 2 (Collection, Queue & Workers — Implemented and Runtime Verified 2026-12-16):**
  - Updated `.env.example`, `ingestor/app/config.py`, and `worker/app/config.py` with strict environment validation and RabbitMQ/worker/ingestor settings.
  - Created `ingestor/app/__init__.py`, `ingestor/app/sources/__init__.py`, `staging.py`, `publisher.py`, `sources/gbfs.py`, `sources/citybikes.py`, `sources/csv_source.py`, `metrics.py`, `main.py`, `Dockerfile`, `requirements.txt`, `crontab`, `.dockerignore`.
  - Created `worker/app/db.py`, `worker/app/metrics.py`, `worker/app/dead_letter.py`, `worker/app/main.py`, `worker/Dockerfile`, `worker/requirements.txt`, `worker/.dockerignore`.
  - Updated `docker-compose.yml` with `ingestor`, `worker` (`deploy.replicas: ${WORKER_REPLICAS:-2}`), and `staging_data` volume.
  - Created `tests/test_pipeline.py` and updated `requirements-dev.txt` (`pytest`, `pika`, `psycopg[binary]`).
  - Recovery: the first Compose startup failed because Docker reported existing container-name conflicts for `ingestor` and `worker-2`. Removed only the non-running `ingestor`/`worker` service containers with `docker compose rm -f ingestor worker` (no volumes removed), then `docker compose up -d --build` completed successfully.
  - Added explicit `processing` batch state before parsing in `worker/app/db.py` and `worker/app/main.py`; successful readings, `done` status, and fleet totals remain in the batch transaction.
  - Pinned images after successful `docker manifest inspect`: `python:3.13.12-slim`, `postgres:18.7-alpine`, `rabbitmq:4.3.9-management-alpine`, and `redis:8.12.2-alpine`. Pinned worker requirements to the versions installed and verified in the worker image.
  - Live run fetched both GBFS feeds and CityBikes successfully; each API batch processed 250 records with 0 rejected. Both worker replicas consumed RabbitMQ. A temporary campus CSV smoke input was staged and processed as `done` (1 row, 0 rejected); its exact test row, batch, staged file, handled marker, and input file were then cleaned up. Supercronic ran scheduled cycles at 15:10, 15:15, and 15:20 UTC. `docker compose ps` showed all six Phase 2/infra containers Up after 11 minutes; inspected restart counts were 0.
  - The quorum delivery-limit test passed on RabbitMQ 4.3.9. Official 4.3 docs confirm `basic.reject` increments the quorum delivery count and `basic.nack` does not: [quorum queues](https://www.rabbitmq.com/docs/4.3/quorum-queues), [negative acknowledgements](https://www.rabbitmq.com/docs/4.3/nack), and the [4.3.9 release page](https://github.com/rabbitmq/rabbitmq-server/releases/tag/v4.3.9).
  - Ran the complete host-based test suite twice: both runs **45 passed** (4 Pika `BlockingConnection` deprecation warnings each run).
  - Recovery files changed: `AGENTS.md`, `.env.example`, `README.md`, `docker-compose.yml`, `ingestor/Dockerfile`, `worker/Dockerfile`, `worker/requirements.txt`, `worker/app/db.py`, `worker/app/main.py`, `docs/PROGRESS.md`, and `docs/ERRORS.md`. No tests or `.env` were changed during this recovery.
  - Completed the Phase 2 Redis worker integration: `worker/app/live.py` serializes only existing cleaned-record fields, uses Lua compare-and-set on fixed-width UTC timestamps, and publishes winning updates; `worker/app/main.py` runs Redis updates after the PostgreSQL commit, logs bounded-retry failures, and still acknowledges the committed delivery. Added the pinned Redis dependency, worker health dependency, Redis integration coverage, and a Redis assertion in the pipeline test. Updated `README.md` and this log.
  - Verification after rebuilding the worker image: `worker/tests` **43 passed**; full suite **46 passed** with 4 existing Pika deprecation warnings. Compose showed both workers and Redis running/healthy. Test-created DB rows, staged file, and Redis hash field are removed by pipeline-test cleanup.
- **Phase 3 (Redis, FastAPI & WebSocket — Implemented and Runtime Verified 2026-12-16):**
  - Created `api/Dockerfile`, `api/requirements.txt`, `api/app/{__init__,main,config,routes,websocket,db,redis_client,schemas}.py`, and focused tests in `api/tests/test_api.py`.
  - Added the `api` Compose service with PostgreSQL and Redis health dependencies, loopback host port `127.0.0.1:8001`, restart policy, and log rotation. Pinned `python:3.13.12-slim`, `fastapi==0.115.12`, `uvicorn[standard]==0.34.2`, `httpx==0.28.1`, `psycopg[binary,pool]==3.3.10`, and `redis==6.4.0`.
  - Implemented PRD Section 7 routes: `/api/stations`, `/api/stations/{source}/{station_id}`, `/api/summary`, `/api/trend`, and `/api/health`; `/api/stations` falls back to PostgreSQL `DISTINCT ON` latest rows when Redis is empty or unreadable.
  - Implemented `/ws` snapshots and Redis Pub/Sub live updates. Updates are deduplicated by `(source, station_id)` and batched before broadcast. Dead clients are removed and Pub/Sub reconnects with exponential backoff after interruption.
  - Verified live Docker API health, REST routes, two simultaneous WebSocket snapshots, batched live updates to both clients, Redis-empty PostgreSQL fallback, and restoration of `stations:latest`.
  - Verification: focused Phase 3 tests **4 passed**; worker unit tests **43 passed**; pipeline tests **3 passed**; complete suite **50 passed** with 4 Pika deprecation warnings. `docker compose config -q` and `git diff --check` passed.

## Next

- **Phase 3:** Complete; waiting for review.
- **Phase 4:** React + Vite dashboard (P-01 palette, Swiss Technical Grid, 30 anti-slop rules) and nginx reverse proxy.
- **Phase 5:** Pushgateway, Prometheus (`alerts.yml`), Grafana provisioning, and `docker stats` memory measurement.
- **Phase 6:** Final README, soak test, demo rehearsal (and optional Azure deployment if requested).
