# DockWatch

Live Bike-Share and Station Dock Monitoring Dashboard.

Team: Minahel Javed (`2025-AI-14`), Sania Ashfaq (`2025-AI-19`), SEC-A.  
Specification: [docs/DockWatch_PRD_v1.2.pdf](docs/DockWatch_PRD_v1.2.pdf)

## Overview

DockWatch collects bike-share station data every 5 minutes from two public APIs (GBFS / Lyft Bike and CityBikes / Santander Cycles) and local campus CSV files (`data/csv/`), stages raw files atomically, processes and cleans records through two RabbitMQ worker replicas into PostgreSQL and Redis; FastAPI, React, Prometheus, and Grafana remain later-phase work.

## Architecture (Current Through Phase 3)

```text
GBFS / CityBikes / data/csv
        |
        v
   [ingestor] ---> [staging_data volume] ---> [rabbitmq: ingest.files] ---> [worker x2]
        |                                                |                      |
        v                                                v                      v
  (Pushgateway in Phase 5)                     [rabbitmq: ingest.dead]     [postgres] ---> [redis]
```

### Phase 2 Responsibilities
- **Ingestor (`ingestor/`):** Runs one collection cycle on container startup and then every 5 minutes via Supercronic `v0.2.52` (`ingestor/crontab`). Fetches GBFS (`station_information` + `station_status` into one envelope), CityBikes (raw JSON + rate-limit header capture), and Campus CSV (each file processed once via persistent `.state/handled_csv_files.json` on the staging volume; originals in `data/csv/` untouched). Writes raw files atomically (`temp` + `os.replace`), removes staged files older than `STAGING_RETENTION_HOURS` (24h), publishes persistent messages `{batch_id, source, file_path, fetched_at}` with publisher confirms, and pushes metrics to Pushgateway (warning-only before Phase 5).
- **RabbitMQ Retries & Dead-Lettering:** Exchange `dockwatch.ingest` routes to quorum queue `ingest.files` (`x-delivery-limit=3`, `x-dead-letter-exchange=dockwatch.dead`, `x-dead-letter-routing-key=ingest.dead`). Workers use `prefetch_count=1` and `basic.reject(requeue=True)` on unreadable files, bad CSV headers, or DB errors (never `basic.nack`). After exceeding the delivery limit, RabbitMQ routes failed messages to `ingest.dead`. The worker shares its single `BlockingConnection` to consume `ingest.dead`, record rows in `dead_letters`, and mark `batches.status = 'failed'`.
- **Workers & PostgreSQL (`worker/`):** `deploy.replicas: ${WORKER_REPLICAS:-2}`, no `container_name`, no published host ports, read-only staging mount, and Prometheus metrics on internal `:8000`. Each file is marked `processing` before parsing. On success, one PostgreSQL transaction performs a single multi-row `INSERT ... ON CONFLICT (source, station_id, observed_at) DO UPDATE` into `station_readings`, marks the batch `done`, and upserts `fleet_totals` (counting active stations only). Hourly 7-day retention cleanup is guarded by `pg_try_advisory_lock`.
- **Redis latest state:** After PostgreSQL commits, workers atomically keep the newest cleaned record per `source:station_id` in `stations:latest` and publish winning updates on `stations:updates`. Redis operations use bounded retries; a Redis failure is logged and the already-committed RabbitMQ delivery is acknowledged.
- **FastAPI & WebSocket (Phase 3):** `api/` exposes the PRD's five REST endpoints under `/api`, plus `/api/health` for dependency status. It reads live latest state from Redis and falls back to PostgreSQL `DISTINCT ON` rows if Redis is empty or unavailable. `/ws` sends a snapshot on connect and batched Redis Pub/Sub station updates, deduplicates by `(source, station_id)`, removes dead clients, and reconnects Pub/Sub with backoff.

## Prerequisites (Windows)

- Docker Desktop for Windows (WSL2 backend) with at least 4 GB RAM allocated
- Git (with `.gitattributes` enforcing LF line endings for scripts, `crontab`, `Dockerfile`, and Python/SQL files)
- Copy `.env.example` to `.env`, set secure passwords, and ensure all required Phase 2 variables are present (including `RABBITMQ_USER` != `guest`, `RABBITMQ_EXCHANGE`, `RABBITMQ_QUEUE`, `RABBITMQ_ROUTING_KEY`, `RABBITMQ_DLX_EXCHANGE`, `RABBITMQ_DLQ`, `RABBITMQ_DLQ_ROUTING_KEY`, `STATION_LIMIT_PER_SOURCE=250`, `WORKER_REPLICAS=2`):
  ```powershell
  Copy-Item .env.example .env
  ```

## Pinned Docker Image Tags

Phase 2 image tags were checked with `docker manifest inspect` on 2026-12-16:

- `python:3.13.12-slim` (ingestor and worker)
- `postgres:18.7-alpine`
- `rabbitmq:4.3.9-management-alpine`
- `redis:8.12.2-alpine`
- `node:24.11.1-slim` (dashboard build stage, verified)
- `nginx:1.29.3-alpine` (dashboard runtime, verified)
- `vite@8.4.4` and `@vitejs/plugin-react@6.3.1` (verified compatible peer range `^8.0.0`)

Images for later phases remain pending until those services are implemented: Node 24 LTS, nginx stable-alpine, Prometheus 3.13.x, Pushgateway, and Grafana 13.3.x. Verify and pin their exact tags before adding those services.

## Setup & Run (Through Phase 4)

> Phase 4 runtime was re-verified on 2026-12-17: clean Vite 8 build passes, nginx serves `/` and `/terms` with SPA fallback, `/api` and `/ws` proxy work, dashboard live-updates, Section 8 and 10.1 checks pass, worker/pipeline tests (46) and full suite (50) pass. Phase 5 monitoring remains pending.

```powershell
# 1. Verify exact image tags (PRD Rule 5)
docker manifest inspect python:3.13.12-slim
docker manifest inspect postgres:18.7-alpine
docker manifest inspect rabbitmq:4.3.9-management-alpine
docker manifest inspect redis:8.12.2-alpine

# 2. Build and start through Phase 4
docker compose up -d --build
docker compose ps
docker compose logs -f api worker ingestor

# 3. Check dashboard and API endpoints
$port = if ($env:DASHBOARD_PORT) { $env:DASHBOARD_PORT } else { 8080 }
# If .env sets DASHBOARD_PORT, use the same value (the local verification used 55726)
curl.exe -fsS -o NUL -w "dashboard=%{http_code}\n" http://127.0.0.1:$port/
curl.exe -fsS http://127.0.0.1:$port/api/health
curl.exe -fsS http://127.0.0.1:$port/api/stations
curl.exe -fsS http://127.0.0.1:$port/api/summary
curl.exe -fsS "http://127.0.0.1:$port/api/trend?hours=24"
```

## Tests

Install test dependencies on the host:
```powershell
pip install -r requirements-dev.txt
```

Run Phase 1 unit tests (from `worker/`):
```powershell
cd worker
pytest -v
```

Run Phase 2 end-to-end pipeline tests (requires `docker compose up -d --build` running with `postgres`, `rabbitmq`, and `redis` bound or available internally):
```powershell
pytest -v tests/test_pipeline.py
```

Run Phase 3 API tests (requires the dashboard proxy; default port `8080`, or set `DASHBOARD_PORT`):
```powershell
pytest -v api/tests/test_api.py
```

Run the complete suite:
```powershell
pytest -v
```

## Limitations & Pending Verification

- Pushgateway (`PUSHGATEWAY_URL`) is not deployed until Phase 5; `ingestor` logs a warning when Pushgateway is unreachable.
- Redis (`redis:8.12.2-alpine`) and Phase 3 FastAPI live-state integration are implemented and runtime-verified. The Phase 4 dashboard is implemented and runtime-verified. Phase 5 monitoring containers remain pending.
- Phase 4 verification was re-verified after fixes on 2026-12-17: clean build, nginx `/` and `/terms` plus try_files fallback, Section 8 file audit, all 10 Section 10.1 checklist items, P-01-only styling, no Tailwind/Recharts/ECharts/Google Fonts, worker/pipeline tests (46 passed), full suite (50 passed), and Compose startup. Dashboard access uses `${DASHBOARD_PORT:-8080}` (local this environment used `55726` because 8080 was occupied). Compose currently defines the 7 Phase 4 services; the 3 monitoring services and final 10-service health check are Phase 5. The footer `System health` link will be added in Phase 5 when Grafana exists. Rerun `docker compose up -d --build` and the complete tests after any changes; no soak test has been performed.

## Troubleshooting

- **Line endings on Windows:** `.gitattributes` forces LF (`eol=lf`) for `.sh`, `crontab`, `Dockerfile`, configs, and Python/SQL files. If Docker/Supercronic complains about `\r`, run `git add --renormalize .`.
- **Queue `PRECONDITION_FAILED`:** Publisher and worker declare identical exchange/queue arguments. Do not remove data volumes. Inspect the declared topology and address only the conflicting queue/container after identifying it.
- **CSV re-testing:** Originals in `data/csv/` are never modified and are processed once via `/staging/.state/handled_csv_files.json`. Use a new filename (e.g. `python ingestor/scripts/make_test_csv.py`) to trigger a fresh CSV ingestion.
