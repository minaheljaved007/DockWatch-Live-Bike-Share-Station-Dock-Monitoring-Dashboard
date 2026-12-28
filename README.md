<div align="center">

# 🚲 DockWatch

### Live Bike-Share & Station Dock Monitoring Dashboard

*From raw station feeds to a live dashboard: ingested, queued, cleaned, stored and monitored.*

![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![RabbitMQ](https://img.shields.io/badge/RabbitMQ-4.3-FF6600?logo=rabbitmq&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-18-4169E1?logo=postgresql&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-8-DC382D?logo=redis&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)
![Grafana](https://img.shields.io/badge/Grafana-13-F46800?logo=grafana&logoColor=white)

[Overview](#what-dockwatch-does) • [Tech stack](#tech-stack) • [Architecture](#how-the-services-work-together) • [Quick start](#install-and-run) • [Tests](#run-the-tests) • [Demo](#demo-script) • [Troubleshooting](#troubleshooting)

</div>

---

## What DockWatch does

DockWatch shows how many bikes and free docks are available at bike-share stations. Every **5 minutes** it collects data from three sources, processes it through a message queue and two workers, and pushes changes to a live web dashboard.

| Source | ID | Type |
|---|---|---|
| Lyft Bike (GBFS) | `lyft_bay` | Public API |
| Santander Cycles (CityBikes) | `santander_cycles` | Public API |
| Campus stations (`data/csv/`) | `campus_csv` | Local CSV files |

**On the dashboard**

- Live connection state with WebSocket updates
- Bikes available, dock alerts, last update and a clickable fleet status bar
- Available-bikes trend for the last 1 to 24 hours
- Station search, plus filters by source and status
- Sortable station table with a **TABLE / JSON** view
- Station inspector with recent readings
- Link to the Grafana system health dashboard, and a `/terms` page

**Station status rules**

| Status | Rule (checked in this order) |
|---|---|
| `OFFLINE` | Station is inactive |
| `Empty Alert` | No bikes available |
| `Full Dock Alert` | No docks available |
| `Low Bikes` | Occupancy ≤ 20% |
| `Nearly Full` | Occupancy ≥ 80% |
| `Balanced` | Everything else |

---

## Tech stack

| Layer | Technology | Image / version |
|---|---|---|
| Ingestor | Python, Supercronic 0.2.52 | `python:3.13.12-slim` |
| Message broker | RabbitMQ (quorum queue) | `rabbitmq:4.3.9-management-alpine` |
| Workers | Python (2 replicas) | `python:3.13.12-slim` |
| Database | PostgreSQL | `postgres:18.7-alpine` |
| Live state | Redis (append-only file) | `redis:8.12.2-alpine` |
| API | FastAPI 0.115.12, Uvicorn 0.34.2 | `python:3.13.12-slim` |
| Dashboard build | React 19.2, TypeScript 5.9, Vite 8.4, Chart.js 4.5 | `node:24.11.1-slim` |
| Dashboard server | nginx | `nginx:1.29.3-alpine` |
| Metrics | Pushgateway | `prom/pushgateway:v1.11.5` |
| Alerts | Prometheus | `prom/prometheus:v3.13.7` |
| Monitoring UI | Grafana | `grafana/grafana:13.3.3` |
| Orchestration | Docker Compose | |
| Testing | pytest 9.1.1 | |

---

## How the services work together

```mermaid
flowchart LR
    subgraph Sources
        A["GBFS API"]
        B["CityBikes API"]
        C["Campus CSV"]
    end

    A --> I["Ingestor"]
    B --> I
    C --> I

    I -->|raw files| S[("Staging volume")]
    I -->|batch message| Q["RabbitMQ<br/>ingest.files"]
    Q --> W["Worker x2"]
    S --> W
    Q -.->|after retry limit| D["ingest.dead"]
    D -.-> W

    W --> P[("PostgreSQL")]
    W --> R[("Redis")]

    P --> F["FastAPI"]
    R --> F
    F -->|REST + WebSocket| N["nginx + React dashboard"]

    I -->|cycle metrics| G["Pushgateway"]
    G --> M["Prometheus"]
    W --> M
    Q --> M
    M --> H["Grafana"]
```

1. **Collect.** The ingestor runs once at startup and then every 5 minutes. API requests are retried up to 3 times. API sources are capped at 250 stations each.
2. **Stage.** Raw files are written atomically to a shared volume and removed after 24 hours. Each CSV filename is processed once, and the original file is never changed.
3. **Queue.** One message per file is published to `ingest.files` with publisher confirms.
4. **Process.** A worker takes one message at a time, rejects invalid rows, converts times to UTC and miles to km, removes duplicates and assigns a status.
5. **Store.** PostgreSQL saves readings, batches, fleet totals and dead letters. Readings are kept for 7 days.
6. **Publish live.** Redis keeps only the newest record per station and publishes each change. The message is acknowledged after the database commit and the Redis update attempt.
7. **Serve.** FastAPI reads live state from Redis (PostgreSQL is the fallback) and sends a snapshot, then batched updates, over WebSocket.
8. **Monitor.** Prometheus collects metrics and evaluates alerts. Grafana displays them.

**Failure handling:** a file that cannot be processed is retried. After the delivery limit (3) it moves to `ingest.dead`, is recorded in the `dead_letters` table and its batch is marked `failed`.

The full stack is **10 services in 11 containers** (the worker runs twice).

---

## Install and run

### Prerequisites

- Docker Desktop (WSL2 backend on Windows) with at least 4 GB RAM
- Git
- Python 3, only for running tests and generating sample CSV files

### Quick start (PowerShell)

```powershell
git clone https://github.com/minaheljaved007/DockWatch-Live-Bike-Share-Station-Dock-Monitoring-Dashboard.git
cd DockWatch-Live-Bike-Share-Station-Dock-Monitoring-Dashboard

Copy-Item .env.example .env
notepad .env        # set POSTGRES_PASSWORD, RABBITMQ_PASSWORD, GRAFANA_ADMIN_PASSWORD

docker compose up -d --build
docker compose ps
```

> On a fresh clone, RabbitMQ can fail its first start. If it does, run `docker compose up -d` once more.

### Where to open it

| Service | Address | Login |
|---|---|---|
| Dashboard | http://127.0.0.1:8088 | none |
| Grafana | http://127.0.0.1:3000 | `GRAFANA_ADMIN_USER` / `GRAFANA_ADMIN_PASSWORD` |
| Prometheus | http://127.0.0.1:9090 | none |
| Pushgateway | http://127.0.0.1:9091 | none |
| RabbitMQ management | http://127.0.0.1:15672 | `RABBITMQ_USER` / `RABBITMQ_PASSWORD` |

PostgreSQL (`5432`), Redis (`6379`) and RabbitMQ (`5672`) are also published. All ports are bound to `127.0.0.1` by default.

### Everyday commands

```powershell
docker compose logs -f ingestor worker              # follow the pipeline
docker compose exec ingestor python -m app.main     # run one ingestion cycle now
docker compose down                                 # stop, keep data
docker compose down -v                              # stop and DELETE all data
```

<details>
<summary><b>Environment variables</b> (from <code>.env.example</code>)</summary>

<br>

| Variable(s) | Default / example | Purpose |
|---|---|---|
| `APP_VERSION`, `APP_ENV` | `1.0.0`, `DEV` | Shown by the API and dashboard |
| `BIND_ADDRESS`, `DASHBOARD_BIND_ADDRESS` | `127.0.0.1` | Dashboard bind address |
| `DASHBOARD_PORT` | `8088` | Dashboard port |
| `STATION_LIMIT_PER_SOURCE` | `250` | Station cap per API source (`0` = no cap) |
| `WORKER_REPLICAS`, `WORKER_METRICS_PORT` | `2`, `8000` | Worker count and metrics port |
| `GBFS_SOURCE_ID`, `GBFS_STATION_INFO_URL`, `GBFS_STATION_STATUS_URL` | see file | GBFS source |
| `CITYBIKES_SOURCE_ID`, `CITYBIKES_NETWORK_ID`, `CITYBIKES_API_URL` | see file | CityBikes source |
| `CSV_SOURCE_ID`, `CSV_INPUT_DIR` | `campus_csv`, `/data/csv` | CSV source |
| `STAGING_DIR`, `STAGING_RETENTION_HOURS` | `/staging`, `24` | Raw file staging |
| `DATA_RETENTION_DAYS` | `7` | Reading retention |
| `HTTP_TIMEOUT_SECONDS` | `15` | API request timeout |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_HOST`, `POSTGRES_PORT` | see file | Database |
| `RABBITMQ_USER`, `RABBITMQ_PASSWORD`, `RABBITMQ_HOST`, `RABBITMQ_PORT`, `RABBITMQ_MGMT_PORT` | see file | Broker (user must not be `guest`) |
| `RABBITMQ_EXCHANGE`, `RABBITMQ_QUEUE`, `RABBITMQ_ROUTING_KEY` | see file | Ingest queue |
| `RABBITMQ_DLX_EXCHANGE`, `RABBITMQ_DLQ`, `RABBITMQ_DLQ_ROUTING_KEY`, `RABBITMQ_DELIVERY_LIMIT` | see file, `3` | Dead-lettering |
| `REDIS_HOST`, `REDIS_PORT` | `redis`, `6379` | Live state |
| `PUSHGATEWAY_URL` | `http://pushgateway:9091` | Ingestor metrics |
| `GRAFANA_URL`, `GRAFANA_ADMIN_USER`, `GRAFANA_ADMIN_PASSWORD` | see file | Grafana link and login |

Never commit `.env`.

</details>

---

## Monitoring and alerts

The **DockWatch System Health** dashboard is loaded automatically in Grafana. Its panels are: workers up, last successful ingestion, failed batches (5m), firing alerts, `ingest.files` queue size, batches per minute and alert states.

| Alert | Fires when | Wait | Severity |
|---|---|---|---|
| `DockWatchWorkersDown` | Fewer than 2 workers are up | 30 s | critical |
| `DockWatchIngestQueueBacklog` | More than 10 messages ready in `ingest.files` | 1 min | warning |
| `DockWatchFailedBatches` | A message was dead-lettered in the last 5 minutes | none | critical |
| `DockWatchIngestStale` | No successful ingestion for 15 minutes, or the metric is missing | 1 min | critical |

---

## API

All routes are served through the dashboard address.

| Method | Route | Returns |
|---|---|---|
| GET | `/api/stations?source=&status=` | Latest record per station |
| GET | `/api/stations/{source}/{station_id}` | One station with its history |
| GET | `/api/summary` | Fleet summary |
| GET | `/api/trend?hours=1..24&source=` | Bike totals in 5-minute buckets |
| GET | `/api/health` | PostgreSQL and Redis status, CityBikes rate limit |
| WS | `/ws` | Snapshot, then live station updates |

---

## Run the tests

Install the test dependencies:

```powershell
pip install -r requirements-dev.txt -r api/requirements.txt
```

**Without containers** (49 tests: parsing, cleaning, status rules, monitoring configuration, WebSocket burst):

```powershell
pytest -v worker/tests/test_cleaning.py worker/tests/test_parsers.py worker/tests/test_status.py tests/test_monitoring.py api/tests/test_api.py::test_ws_burst
```

**Full suite** (57 tests, needs the stack running):

```powershell
docker compose up -d --build
pytest -v
```

The end-to-end tests create a dead letter on purpose, so the failed-batches alert can fire for a few minutes afterwards.

The last full run recorded in the project (27 December 2026) reported **57 passed**.

---

## Demo script

1. **Dashboard.** Open it, show the alerts, filters and station inspector.
2. **Bad rows.** Add a sample CSV and run a cycle. The worker log should show `processed=6 rejected=8 dups_removed=1`.
   ```powershell
   python ingestor/scripts/make_test_csv.py
   docker compose exec ingestor python -m app.main
   docker compose logs --since 2m worker
   ```
3. **Wrong header (dead letter).** Grafana's failed batches panel and alert should react.
   ```powershell
   python ingestor/scripts/make_test_csv.py --bad-header
   docker compose exec ingestor python -m app.main
   ```
4. **Stop one worker.** Find its name, stop it and watch *Workers up* drop to 1.
   ```powershell
   docker compose ps
   docker stop <worker-container-name>
   ```
5. **Restart it.** The count returns to 2.
   ```powershell
   docker start <worker-container-name>
   ```

---

## Troubleshooting

| Problem | What to do |
|---|---|
| RabbitMQ is unhealthy on first start (`.erlang.cookie: eacces`) | Run `docker compose up -d` again |
| Compose says a variable `must be set in .env` | Set the database, RabbitMQ and Grafana credentials in `.env` |
| Ingestor or worker rejects `RABBITMQ_USER` | Use any user other than `guest` |
| Dashboard port is already in use | Change `DASHBOARD_PORT`, then `docker compose up -d` |
| Dashboard shows no data | Check `docker compose logs ingestor worker`, then run a cycle manually |
| Scripts fail with `\r` errors on Windows | Run `git add --renormalize .` |
| Queue error `PRECONDITION_FAILED` | An existing queue has different arguments. Identify that queue; do not delete data volumes |
| `docker compose stop worker` stops both workers | Stop one container with `docker stop <name>` |
| A CSV file is not processed again | Each filename is processed once; use a new filename |
| Stale-ingest alert after restarting Pushgateway | Expected, as pushed metrics are cleared. It clears after a successful cycle |
| Grafana *Alert states* shows `No data` | Normal when no alert is pending or firing |
| Prometheus shows no worker targets | Check both workers are running and `WORKER_METRICS_PORT=8000` |

---

## Project structure

```text
.
├── api/                  FastAPI REST and WebSocket, API tests
├── dashboard/            React + TypeScript app, nginx config
├── ingestor/             Collectors, staging, publisher, schedule, CSV generator
├── worker/               Parsing, cleaning, status, database, Redis, tests
├── database/init.sql     PostgreSQL schema
├── monitoring/           Prometheus and Grafana configuration
├── rabbitmq/             Broker plugins and configuration
├── data/csv/             Campus CSV input folder
├── tests/                Pipeline and monitoring tests
├── docs/                 PRD, progress log, error log
├── docker-compose.yml
└── .env.example
```

---

## Build phases

| Phase | Delivered |
|---|---|
| 0 | Project setup |
| 1 | Database schema, CSV generator, parsers, cleaning, status rules, unit tests |
| 2 | Ingestor, RabbitMQ, staging, two workers, dead-letter queue |
| 3 | Redis live state, FastAPI, WebSocket |
| 4 | React/Vite dashboard and nginx |
| 5 | Pushgateway, Prometheus alerts, Grafana |
| 6 | Verification and documentation |

---

## Known limitations and future work

- DockWatch runs **locally**; it has not been deployed to a cloud platform.
- Changing `WORKER_REPLICAS` also requires updating the workers-down alert, the Grafana panel and its test.
- Pushgateway has no persistent storage.
- Not re-verified in the 27 December 2026 audit: live firing of the workers-down, backlog and stale-ingest alerts, campus CSV ingestion on the main stack, and data persistence across a full `down` / `up`.
- A 12 to 24 hour soak test has not been performed.
- **Future enhancement:** deployment on AWS.

---

## Team

**SEC-A**

| Member | Roll no. | Responsibilities |
|---|---|---|
| Minahel Javed | 2025-AI-14 | Ingestor service, API routes, database schema, pipeline unit tests |
| Sania Ashfaq | 2025-AI-19 | Worker service, RabbitMQ integration, Redis live state, dashboard UI/UX, end-to-end tests, documentation |

## Documentation

[PRD v1.2](docs/DockWatch_PRD_v1.2.pdf) • [Progress log](docs/PROGRESS.md) • [Error log](docs/ERRORS.md) • [Final report](FINAL_REPORT.md) • [Design report](design_report.md) • [Simple summary](SIMPLE_SUMMARY.md)

## Data credits

Station data is provided by **Lyft Bike** (formerly Bay Wheels) through GBFS and by **Santander Cycles** through the CityBikes API. Campus CSV files are local test data only.
