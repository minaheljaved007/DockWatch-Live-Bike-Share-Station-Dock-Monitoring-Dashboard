# DockWatch

Live Bike-Share and Station Dock Monitoring Dashboard.

Team: Minahel Javed (`2025-AI-14`), Sania Ashfaq (`2025-AI-19`), SEC-A.  
Specification: [docs/DockWatch_PRD_v1.2.pdf](docs/DockWatch_PRD_v1.2.pdf)

## Overview

DockWatch collects bike-share station data every 5 minutes from two public APIs (GBFS / Lyft Bike and CityBikes / Santander Cycles) and local campus CSV files (`data/csv/`), stages raw files, processes and cleans records through RabbitMQ workers into PostgreSQL and Redis, serves live updates over REST and WebSocket via FastAPI, displays a React + Vite dashboard behind nginx, and monitors system health with Pushgateway, Prometheus, and Grafana.

## Prerequisites (Windows)

- Docker Desktop for Windows (WSL2 backend) with at least 4 GB RAM allocated
- Git (with `.gitattributes` enforcing LF line endings for scripts and container configs in this Windows folder)
- Copy `.env.example` to `.env` and replace all placeholder passwords before starting services:
  ```powershell
  Copy-Item .env.example .env
  ```

## Pinned Docker Image Tags

Exact patch tags will be verified with `docker manifest inspect` and recorded here during Phase 0:

- `python` (3.13-slim): *pending verification*
- `node` (24 LTS build stage): *pending verification*
- `nginx` (stable-alpine): *pending verification*
- `postgres` (18-alpine): *pending verification*
- `rabbitmq` (4.3-management-alpine): *pending verification*
- `redis` (8-alpine): *pending verification*
- `prom/prometheus` (3.13.x LTS): *pending verification*
- `prom/pushgateway` (newest exact release): *pending verification*
- `grafana/grafana` (13.3.x): *pending verification*

## Setup & Run

> Status: Repository initialized. Services (`docker-compose.yml`, `ingestor/`, `worker/`, `api/`, `dashboard/`, `database/`, `rabbitmq/`, `monitoring/`) are not yet implemented.

Once built, the full stack starts with:

```powershell
docker compose up -d --build
```

## Tests

- Unit tests (`worker/tests/`) and end-to-end pipeline tests (`tests/test_pipeline.py`) will be documented here as each phase is completed.

## Troubleshooting

- **Line endings on Windows:** `.gitattributes` forces LF (`eol=lf`) for `.sh`, `crontab`, `Dockerfile`, configs, and Python/SQL files so Linux containers do not fail with `\r` errors. If an existing file has CRLF, run `git add --renormalize .` or convert it to LF.
- **Data directory:** Local campus CSV inputs go into `data/csv/` (ignored by git except `.gitkeep`).

## Demo Script (Planned)

1. Open the live dashboard, inspect alert counts and filters.
2. Drop a campus CSV containing bad rows and confirm rejected row counting.
3. Drop a CSV with a wrong header and confirm dead-letter handling after 3 retries.
4. Stop one worker replica (`workers 1/2`), verify Grafana/Prometheus alert firing, then restart the worker.
