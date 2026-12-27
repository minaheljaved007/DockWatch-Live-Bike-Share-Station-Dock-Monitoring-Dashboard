# DockWatch

Live Bike-Share and Station Dock Monitoring Dashboard.

Team: Minahel Javed (`2025-AI-14`), Sania Ashfaq (`2025-AI-19`).  
Specification: [docs/DockWatch_PRD_v1.2.pdf](docs/DockWatch_PRD_v1.2.pdf)

## Overview

DockWatch collects bike-share station data every 5 minutes from two public APIs (GBFS / Lyft Bike and CityBikes / Santander Cycles) and local campus CSV files (`data/csv/`), stages raw files atomically, processes and cleans records through two RabbitMQ worker replicas into PostgreSQL and Redis, serves live state through FastAPI and the React dashboard, and monitors the pipeline with Pushgateway, Prometheus, and Grafana.

## Architecture (Current Through Phase 5)

```text
GBFS / CityBikes / data/csv
        |
        v
   [ingestor] ---> [staging_data volume] ---> [rabbitmq: ingest.files] ---> [worker x2]
        |                                          |                         |
        v                                          v                         v
  [pushgateway]                              [rabbitmq: ingest.dead]   [postgres] --> [redis]
        |                                                                                |
        v                                                                                v
  [prometheus] <-- workers :8000, rabbitmq :15692, pushgateway :9091                    [api]
        |                                                                                |
        v                                                                                v
   [grafana]                                                                       [dashboard]
```

### Phase 2 Responsibilities
- **Ingestor (`ingestor/`):** Runs one collection cycle on container startup and then every 5 minutes via Supercronic `v0.2.52` (`ingestor/crontab`). Fetches GBFS (`station_information` + `station_status` into one envelope), CityBikes (raw JSON + rate-limit header capture), and Campus CSV (each file processed once via persistent `.state/handled_csv_files.json` on the staging volume; originals in `data/csv/` untouched). Writes raw files atomically (`temp` + `os.replace`), removes staged files older than `STAGING_RETENTION_HOURS` (24h), publishes persistent messages `{batch_id, source, file_path, fetched_at}` with publisher confirms, and pushes metrics to Pushgateway (warning-only before Phase 5).
- **RabbitMQ Retries & Dead-Lettering:** Exchange `dockwatch.ingest` routes to quorum queue `ingest.files` (`x-delivery-limit=3`, `x-dead-letter-exchange=dockwatch.dead`, `x-dead-letter-routing-key=ingest.dead`). Workers use `prefetch_count=1` and `basic.reject(requeue=True)` on unreadable files, bad CSV headers, or DB errors (never `basic.nack`). After exceeding the delivery limit, RabbitMQ routes failed messages to `ingest.dead`. The worker shares its single `BlockingConnection` to consume `ingest.dead`, record rows in `dead_letters`, and mark `batches.status = 'failed'`.
- **Workers & PostgreSQL (`worker/`):** `deploy.replicas: ${WORKER_REPLICAS:-2}`, no `container_name`, no published host ports, read-only staging mount, and Prometheus metrics on internal `:8000`. Each file is marked `processing` before parsing. On success, one PostgreSQL transaction performs a single multi-row `INSERT ... ON CONFLICT (source, station_id, observed_at) DO UPDATE` into `station_readings`, marks the batch `done`, and upserts `fleet_totals` (counting active stations only). Hourly 7-day retention cleanup is guarded by `pg_try_advisory_lock`.
- **Redis latest state:** After PostgreSQL commits, workers atomically keep the newest cleaned record per `source:station_id` in `stations:latest` and publish winning updates on `stations:updates`. Redis operations use bounded retries; a Redis failure is logged and the already-committed RabbitMQ delivery is acknowledged.
- **FastAPI & WebSocket (Phase 3):** `api/` exposes the PRD's five REST endpoints under `/api`, plus `/api/health` for dependency status. It reads live latest state from Redis and falls back to PostgreSQL `DISTINCT ON` rows if Redis is empty or unavailable. `/ws` sends a snapshot on connect and batched Redis Pub/Sub station updates, deduplicates by `(source, station_id)`, removes dead clients, and reconnects Pub/Sub with backoff.

### Phase 5 Monitoring Responsibilities

- **Pushgateway (`prom/pushgateway:v1.11.5`):** Stateless receiver for ingestor cycle metrics pushed by `ingestor/app/metrics.py` to `PUSHGATEWAY_URL=http://pushgateway:9091` under job `dockwatch_ingestor`. It has no persistent volume by design: a Pushgateway restart clears pushed metrics, and the stale-ingest alert's `absent()` branch fires as required by the PRD.
- **Prometheus (`prom/prometheus:v3.13.7`):** Scrapes itself, workers through DNS A records for `worker:8000`, RabbitMQ's Prometheus plugin at `rabbitmq:15692`, and Pushgateway with `honor_labels: true`. Loads `monitoring/prometheus/alerts.yml`; command-line retention is `7d`.
- **Grafana (`grafana/grafana:13.3.3`):** Provisioned from `monitoring/grafana/provisioning/` with fixed Prometheus datasource UID `prometheus` and `monitoring/grafana/dashboards/system_health.json`. The dashboard uses the dark theme and P-04 monitoring colors (palette P-04 "Abyssal Teal, Seafoam, Orange": `--canvas #0A0F14`, `--panel #0F3D3E`, `--border #2E6F73`, `--telemetry #7FB3B6`, `--text #EADCC8`, `--accent #C6601F`) and includes workers up (expected 2/2), `ingest.files` queue size, batches per minute, failed batches, last successful ingestion, firing alerts, and alert states. All series colors in `system_health.json` updated: `#5BC0DE` → `#7FB3B6`, `#D97706` → `#C6601F`.
- **RabbitMQ metrics:** `rabbitmq/rabbitmq.conf` already sets `prometheus.return_per_object_metrics = true` and `rabbitmq/enabled_plugins` enables `rabbitmq_management` and `rabbitmq_prometheus`. The existing endpoint exposes per-queue series, so the PRD-approved `/metrics/detailed?family=queue_coarse_metrics` fallback is not needed.

**Metrics discovered and reused (no metric names were invented):**

- Worker `:8000`: `dockwatch_worker_up`, `dockwatch_worker_batches_total{source,outcome}` (outcomes `done` and `rejected`), `dockwatch_worker_rows_processed_total{source}`, `dockwatch_worker_rows_rejected_total{source}`, `dockwatch_worker_dead_letters_total{source}`, `dockwatch_worker_batch_duration_seconds{source}`.
- Ingestor Pushgateway (`job="dockwatch_ingestor"`): `dockwatch_ingestor_cycle_duration_seconds`, `dockwatch_ingestor_files_staged{source}`, `dockwatch_ingestor_errors{source}`, `dockwatch_ingestor_last_success_timestamp_seconds`, `dockwatch_citybikes_ratelimit_remaining_hour`.
- RabbitMQ `:15692`: `rabbitmq_queue_messages_ready{vhost="/",queue="ingest.files"}` (confirmed present), plus `rabbitmq_queue_messages`, `rabbitmq_queue_messages_unacked`, `rabbitmq_queue_consumers`, and other queue series.

**Alert rules (`monitoring/prometheus/alerts.yml`):**

- `DockWatchWorkersDown`: `(count(up{job="worker"} == 1) or vector(0)) < 2`, `for: 30s`. The threshold 2 matches the default `WORKER_REPLICAS=2` (and PRD Section 8 "Worker down (below 2)"). `or vector(0)` handles absent worker series.
- `DockWatchIngestQueueBacklog`: `rabbitmq_queue_messages_ready{queue="ingest.files"} > 10`, `for: 1m`.
- `DockWatchFailedBatches`: `increase(dockwatch_worker_dead_letters_total[5m]) > 0`, immediate (`for: 0m`). Dead-lettered messages are the failed batches recorded by the worker.
- `DockWatchIngestStale`: `time() - dockwatch_ingestor_last_success_timestamp_seconds > 900 or absent(dockwatch_ingestor_last_success_timestamp_seconds)`, `for: 1m`. The `absent()` branch fires after a Pushgateway restart or when no last-success metric has been pushed.

## Prerequisites (Windows)

- Docker Desktop for Windows (WSL2 backend) with at least 4 GB RAM allocated
- Git (with `.gitattributes` enforcing LF line endings for scripts, `crontab`, `Dockerfile`, and Python/SQL files)
- Copy `.env.example` to `.env`, set secure passwords, and ensure all required variables are present (including `RABBITMQ_USER` != `guest`, `RABBITMQ_EXCHANGE`, `RABBITMQ_QUEUE`, `RABBITMQ_ROUTING_KEY`, `RABBITMQ_DLX_EXCHANGE`, `RABBITMQ_DLQ`, `RABBITMQ_DLQ_ROUTING_KEY`, `STATION_LIMIT_PER_SOURCE=250`, `WORKER_REPLICAS=2`, `PUSHGATEWAY_URL=http://pushgateway:9091`, `GRAFANA_ADMIN_USER`, and `GRAFANA_ADMIN_PASSWORD`). Compose refuses to start Grafana if the Grafana credentials are unset; never use the Grafana default password. Secrets stay only in `.env`:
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

Phase 5 monitoring tags were checked with `docker manifest inspect` and the Docker Hub tag API on 2026-12-17:

- `prom/pushgateway:v1.11.5` (newest exact release)
- `prom/prometheus:v3.13.7` (3.13.x LTS line)
- `grafana/grafana:13.3.3` (13.3.x line)

## Setup & Run (Through Phase 5)

> Runtime re-verified on 2026-12-27 (main stack): all 10 services / 11 containers are Up (`postgres`, `rabbitmq`, `redis`, `pushgateway`, `prometheus`, `grafana` healthy; 0 restarts, 0 OOM kills); complete automated suite **57 passed** (4 existing Pika deprecation warnings); `promtool check config` and `promtool check rules` pass with 4 rules; all 5 Prometheus targets are UP and all 4 alert rules have health `ok`; `/`, `/terms`, `/api/health`, `/api/summary`, `/api/stations` (500 stations), and `/api/trend?hours=24` (33 points) return 200; missing station returns 404 and `hours=25` returns 422; `/ws` upgrades to 101 with a 500-station snapshot and live updates during an ingestor cycle; Grafana `Last successful ingestion` renders `2026-12-27T00:30:11Z`, not `1970-01-22`; the dashboard production build from current HEAD passed and the running container serves P-05 assets. Fresh-clone first startup is **not** single-attempt reliable: the first `up --build -d` on the audit clone failed on a RabbitMQ `.erlang.cookie: eacces` error and required a second `up -d` (see Limitations).

```powershell
# 1. Verify exact image tags (PRD Rule 5)
docker manifest inspect python:3.13.12-slim
docker manifest inspect postgres:18.7-alpine
docker manifest inspect rabbitmq:4.3.9-management-alpine
docker manifest inspect redis:8.12.2-alpine
docker manifest inspect prom/pushgateway:v1.11.5
docker manifest inspect prom/prometheus:v3.13.7
docker manifest inspect grafana/grafana:13.3.3

# 2. Build and start through Phase 5
docker compose up -d --build
docker compose ps
docker compose logs -f api worker ingestor pushgateway prometheus grafana

# 3. Check dashboard and API endpoints
$port = if ($env:DASHBOARD_PORT) { $env:DASHBOARD_PORT } else { 8088 }
# If .env sets DASHBOARD_PORT, use the same value (default is 8088)
curl.exe -fsS -o NUL -w "dashboard=%{http_code}\n" http://127.0.0.1:$port/
curl.exe -fsS http://127.0.0.1:$port/api/health
curl.exe -fsS http://127.0.0.1:$port/api/stations
curl.exe -fsS http://127.0.0.1:$port/api/summary
curl.exe -fsS "http://127.0.0.1:$port/api/trend?hours=24"

# 4. Check monitoring endpoints (loopback only)
curl.exe -fsS http://127.0.0.1:9090/-/ready
curl.exe -fsS http://127.0.0.1:9091/metrics
curl.exe -fsS http://127.0.0.1:3000/api/health
# Prometheus targets: http://127.0.0.1:9090/targets
# Prometheus alerts:  http://127.0.0.1:9090/alerts
# Grafana:            http://127.0.0.1:3000 (log in with GRAFANA_ADMIN_USER / GRAFANA_ADMIN_PASSWORD from .env)
```

**Grafana access:** open `http://127.0.0.1:3000`, sign in with the credentials in `.env`, then open the provisioned `DockWatch` folder and `DockWatch System Health` dashboard. Panels: Workers up (expected 2/2), Last successful ingestion, Failed batches (5m), Firing alerts, `ingest.files` queue size, Batches per minute, and Alert states. The dashboard is provisioned read-only and cannot be edited in the UI.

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

Run Phase 3 API tests (requires the dashboard proxy; default port `8088`, or reads `DASHBOARD_PORT` from `.env`/environment):
```powershell
pytest -v api/tests/test_api.py
```

Run Phase 5 monitoring static checks (no running containers required; needs `PyYAML` from `requirements-dev.txt`):
```powershell
pytest -q tests/test_monitoring.py
```

Run the complete suite:
```powershell
pytest -v
```

## Limitations & Verified Status

- **Runtime verified 2026-12-27 (main stack):** `docker compose ps` shows all 10 services / 11 containers Up; the six services with healthchecks pass (`postgres`, `rabbitmq`, `redis`, `pushgateway`, `prometheus`, `grafana`); 0 restarts and 0 OOM kills were observed. `promtool check config` and `promtool check rules` succeed with 4 rules; all 5 Prometheus targets are UP; all 4 rules have health `ok` (inactive after the test window; `DockWatchFailedBatches` did fire during the bad-CSV dead-letter test and returned inactive after 5 minutes). `/`, `/terms`, `/api/health`, `/api/summary`, `/api/stations` (500), and `/api/trend?hours=24` (33 points) return 200; `hours=25` returns 422 and a missing station returns 404; `/ws` upgrades to 101 with a 500-station snapshot and 181 live `updates` messages during a manual ingestor cycle (`published=2, errors=0`). The complete automated suite reports **57 passed** (4 existing Pika deprecation warnings). Persistence across `docker compose restart postgres redis` retained identical counts (`station_readings=40170`, `fleet_totals=722`, `batches=722`, `dead_letters=0`, Redis `stations:latest=500`); the API briefly logged Redis/Postgres reconnect warnings after the restart, then `/api/health` returned `ok` and workers processed new batches. 7-day reading cleanup deleted an inserted 8-day-old probe row (worker log reported `Hourly retention cleanup deleted 28 old reading(s)`, including pre-existing expired rows); >24h staged-file cleanup deleted one expired probe file (`Cleaned up 1 expired staged file(s)`) while preserving `/staging/.state/handled_csv_files.json`. The end-to-end dead-letter test passed (`test_pipeline_dead_letter_end_to_end`). All 11 containers use `json-file` logging with `max-size=10m`, `max-file=3`. Grafana was recreated without deleting its volume; its `Last successful ingestion` panel (`expr: dockwatch_ingestor_last_success_timestamp_seconds * 1000`, unit `dateTimeAsIso`) returned a live millisecond value decoding to `2026-12-27T00:30:11Z`.
- **Fresh-clone caveat (2026-12-24 audit):** A fresh clone with generated `.env` built successfully, but the first `docker compose -p dockwatch_audit up --build -d` exited with RabbitMQ unhealthy after logging `Error when reading /var/lib/rabbitmq/.erlang.cookie: eacces` (RestartCount=1). A second `docker compose -p dockwatch_audit up -d` started all services, and ingestion, API, WebSocket, and monitoring were verified. The root cause of the cookie permission failure was not established; do not describe fresh-clone startup as single-attempt verified.
- **Not re-verified in the 2026-12-27 audit:** Live firing demos for `DockWatchWorkersDown`, `DockWatchIngestQueueBacklog` (loaded/healthy with `ingest.files` ready = 0; not live-saturated), and `DockWatchIngestStale`; a full `docker compose down` + `up -d` persistence cycle; main-stack campus CSV ingestion (an audit-clone manual cycle did not insert campus rows and the root cause was not established); P-05 browser layout/interaction checks at 1440/1024/390px; and a 12-24 hour soak run (not performed).
- **Browser layout verified 2026-12-19 (historical P-04 only):** Headless Chromium at 1440x1000, 1024x900, and 390x844 (CDP device-metrics override) showed zero horizontal page overflow (`scrollWidth == innerWidth`), no console errors, the header clock wrapping cleanly at 390px, all five slider ticks (`1h 6h 12h 18h 24h`) visible, the fleet bar and single-line legend inside the viewport, and the trend chart rendered with real sample-time axis labels. The in-app browser check also showed no console errors and a working chart. This check predates the approved P-05 redesign and was not repeated in the 2026-12-27 audit.
- **Implemented in earlier phases:** Phase 1 unit tests, Phase 2 Redis/worker integration, Phase 3 API/WebSocket, and Phase 4 dashboard remain covered by the passing suite.
- **Scope note:** `WORKER_REPLICAS` defaults to `2`, and `DockWatchWorkersDown` uses the PRD's "below 2" threshold. If `WORKER_REPLICAS` is changed, update the threshold in `monitoring/prometheus/alerts.yml` to match. No unapproved technologies were added.
- Dashboard access uses `${DASHBOARD_BIND_ADDRESS:-${BIND_ADDRESS:-127.0.0.1}}:${DASHBOARD_PORT:-8088}` (loopback-only by default); the local `.env` uses `DASHBOARD_PORT=8088` and the local example uses the same default. The API tests read `DASHBOARD_PORT`; set it to the active dashboard port when running them.

## Troubleshooting

- **Line endings on Windows:** `.gitattributes` forces LF (`eol=lf`) for `.sh`, `crontab`, `Dockerfile`, configs, and Python/SQL files. If Docker/Supercronic complains about `\r`, run `git add --renormalize .`.
- **Queue `PRECONDITION_FAILED`:** Publisher and worker declare identical exchange/queue arguments. Do not remove data volumes. Inspect the declared topology and address only the conflicting queue/container after identifying it.
- **CSV re-testing:** Originals in `data/csv/` are never modified and are processed once via `/staging/.state/handled_csv_files.json`. Use a new filename (e.g. `python ingestor/scripts/make_test_csv.py`) to trigger a fresh CSV ingestion.
- **Grafana `datasource not found`:** Provisioned dashboards must reference the fixed datasource UID `prometheus`. Verify `monitoring/grafana/provisioning/datasources/prometheus.yml` and `monitoring/grafana/dashboards/system_health.json`; recreate the Grafana container after provisioning changes. Provisioned dashboards are read-only by design.
- **Grafana login rejected:** Use `GRAFANA_ADMIN_USER` and `GRAFANA_ADMIN_PASSWORD` from `.env`. Compose requires both variables and refuses to start Grafana if either is missing; do not use the Grafana default password.
- **Prometheus shows no worker targets:** Confirm both worker replicas are running, `WORKER_METRICS_PORT=8000`, and `worker` resolves to multiple A records on `dockwatch_net`. Prometheus uses `dns_sd_configs` rather than a single container name so both replicas are scraped.
- **RabbitMQ per-queue metrics missing:** Confirm `rabbitmq/rabbitmq.conf` contains `prometheus.return_per_object_metrics = true` and `rabbitmq/enabled_plugins` includes `rabbitmq_prometheus`. The existing configuration exposes per-queue series on `rabbitmq:15692`; the PRD-approved fallback endpoint is `/metrics/detailed?family=queue_coarse_metrics`.
- **No ingestor metrics in Pushgateway:** Check `ingestor` logs for "Could not push ingestor metrics" warnings, confirm `PUSHGATEWAY_URL=http://pushgateway:9091`, and verify `docker compose ps` shows Pushgateway healthy. `ingestor` depends on Pushgateway being healthy, and a Pushgateway restart clears pushed metrics so the stale-ingest alert fires via `absent()`.
- **Worker alert threshold:** `DockWatchWorkersDown` is below `2` (the default `WORKER_REPLICAS`). If `WORKER_REPLICAS` is changed, update the threshold in `monitoring/prometheus/alerts.yml` and reload/recreate Prometheus.
- **Monitoring ports:** Prometheus `127.0.0.1:9090`, Pushgateway `127.0.0.1:9091`, and Grafana `127.0.0.1:3000` are loopback-only. The dashboard remains the only browser-facing DockWatch service.

## Known Limitations and API Credits

- **API credits:** Data provided by Lyft Bike (formerly Bay Wheels) via GBFS, and Santander Cycles via CityBikes API. Campus CSV files are local test data only.
- **Known limitations:**
  - The dashboard binds to loopback by default (`127.0.0.1:8088`); a public cloud port mapping would require changing `DASHBOARD_BIND_ADDRESS` (not done or verified). Host port 8080 may conflict with other services on Windows; the default is now 8088.
  - Prometheus alert rules are visible in Prometheus (`/alerts`, `/api/v1/rules`) and Grafana; the Grafana-managed rules endpoint returns `{}` because rules are provisioned in Prometheus.
  - Trend data is aggregated as the latest batch per 5-minute bucket per source; `/api/trend?hours=24` returned 200 with 33 points on 2026-12-27. The exact SQL cross-check against independent SQL was last recorded on 2026-12-19 and was not repeated in the 2026-12-27 audit.
  - `WORKER_REPLICAS` default of 2 sets the workers-down alert threshold; changing replicas requires updating the alert rule.
  - Pushgateway has no persistence volume; restarting Pushgateway clears pushed metrics and triggers the stale-ingest `absent()` alert.
  - At 390px the fleet legend stays one line and scrolls horizontally inside its box; the header clock wraps to its own row (historical P-04 browser observation; not re-verified after the P-05 redesign).
  - No 12-24 hour soak test and no AWS/Azure deployment have been performed or verified.

## Soak Baseline (Task 10)

Measured snapshot on 2026-12-27 around 00:38 UTC (not a 12-24 hour soak):

| Metric | Value | Command |
|--------|-------|---------|
| Container memory (`docker stats --no-stream`) | grafana 258.4MiB/768MiB; rabbitmq 137.1MiB/384MiB; postgres 45.4MiB/256MiB (startup had shown 153.1MiB); prometheus 117.2MiB/192MiB; api 48.59MiB/192MiB; worker-1 35.46MiB/128MiB; worker-2 35.49MiB/128MiB; redis 6.93MiB/128MiB; pushgateway 18.3MiB/64MiB; dashboard 8.05MiB/64MiB; ingestor 9.87MiB/128MiB | `docker stats --no-stream` |
| `docker system df` | Images 3.753GB (10 active); Containers 11 active (192.5kB); Local Volumes 730.3MB (6 active; 18 total including retained audit volumes); Build Cache 992.7MB | `docker system df` |
| Volume names | Active main stack: `bonus_project_{postgres,rabbitmq,redis,staging,prometheus,grafana}_data`; retained audit volumes: `dockwatch_audit_*` | `docker volume ls` |
| Row counts: station_readings | 41422 | `docker compose exec -T postgres psql -U dockwatch -d dockwatch -At -c "SELECT count(*) FROM station_readings;"` |
| Row counts: fleet_totals | 730 | same psql method |
| Row counts: batches | 730 (all `done`) | same psql method |
| Row counts: dead_letters | 0 | same psql method |
| Queue depth: ingest.files | ready = 0, unacked = 0, consumers = 2 (ingest.dead also 0/0/2) | `rabbitmqctl -q list_queues name messages_ready messages_unacknowledged consumers` |
| Restart counts per container | 0 restarts, 0 OOM kills across all 11 containers at inspection (manual restarts performed during audit were postgres, redis, and both workers) | `docker inspect --format "{{.Name}} restart={{.RestartCount}} oom={{.State.OOMKilled}}" ...` |
| Prometheus retention setting | 7d (`--storage.tsdb.retention.time=7d`; runtime reports `1w`) | `promtool check config` and runtime info API |
| Per-service memory limits | postgres 256m; rabbitmq 384m; redis 128m; ingestor 128m; api 192m; dashboard 64m; worker 128m (each replica); pushgateway 64m; prometheus 192m; grafana 768m | `docker compose config` |

**Post-soak check list** (after 12-24 hour run, compare against baseline; not performed):
- [ ] No unexpected container restarts
- [ ] Memory usage within expected bounds
- [ ] Row counts stable or growing as expected
- [ ] Queue depth within normal range
- [ ] dead_letters count matches expected failures
- [ ] Prometheus retention still 7d
- [ ] Dashboard still loads and shows live data
- [ ] API endpoints still respond 200

## Azure Deployment

Azure deployment was not completed for this phase. The infrastructure is designed for Docker Desktop on Windows (WSL2 backend) and may be adapted for Azure Container Apps or Azure Kubernetes Service with appropriate network and volume configuration changes. Consult the Azure documentation for platform-specific adjustments. AWS deployment was also not performed or verified; before any public cloud deployment, the loopback-only dashboard binding and the fresh-clone RabbitMQ first-start failure must be reviewed.

## Ownership Split

- **Minahel Javed** (`2025-AI-14`): Ingestor service, API routes, database schema, Pipeline unit tests
- **Sania Ashfaq** (`2025-AI-19`): Worker service, RabbitMQ integration, Redis live state, Dashboard UI/UX, End-to-end tests, Documentation
