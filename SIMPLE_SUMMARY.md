# DockWatch - Simple Summary (Updated 2026-12-27)

## Quick Overview
DockWatch is a bike-share monitoring dashboard that collects data from public bike APIs, processes it through RabbitMQ workers into PostgreSQL and Redis, and shows live state in a React dashboard with Pushgateway, Prometheus, and Grafana monitoring.

## Current Status: Local verification complete for the main stack

**What was actually verified on 2026-12-27 (main stack `bonus_project`):**
- 10 services / 11 containers Up; `postgres`, `rabbitmq`, `redis`, `pushgateway`, `prometheus`, and `grafana` healthy; 0 restarts and 0 OOM kills at inspection.
- Complete automated suite: **57 passed, 4 warnings** (Pika `BlockingConnection` deprecation warnings).
- API through nginx (`127.0.0.1:8088`): `/`, `/terms`, `/api/health` (`ok`), `/api/summary`, `/api/stations` (500), and `/api/trend?hours=24` (33 points) return 200; missing station returns 404; `hours=25` returns 422.
- WebSocket `/ws`: handshake 101, 500-station snapshot, 181 live `updates` frames during a manual ingestor cycle (`published=2, errors=0`) from `lyft_bay` and `santander_cycles`.
- Prometheus: 5/5 targets UP; `promtool check config` and `promtool check rules` pass with 4 rules; all 4 rules health `ok` (inactive at final check; `DockWatchFailedBatches` fired during the dead-letter test and cleared after the 5-minute window).
- Grafana 13.3.3: recreated without deleting its volume, healthy; dashboard UID `dockwatch-system-health` provisioned; home redirects to `/d/default-home-dashboard/dockwatch-system-health`; `Last successful ingestion` panel (`dockwatch_ingestor_last_success_timestamp_seconds * 1000`, unit `dateTimeAsIso`) renders a live value decoding to `2026-12-27T00:30:11Z` (not `1970-01-22`).
- Dashboard: production build from current HEAD passed (`tsc -b && vite build`); running container serves P-05 assets (`index-BVBaAkhf.css`, `index-BUgGlKTl.js`) with P-05 token/gradients/shadows. P-05 browser layout/interaction was not re-checked in this audit.
- Persistence: restarting `postgres` and `redis` preserved `station_readings=40170`, `fleet_totals=722`, `batches=722`, `dead_letters=0`, Redis `stations:latest=500`; API briefly logged connection warnings then returned `ok`; workers processed new batches.
- Retention: 7-day cleanup removed an inserted 8-day-old probe row (worker log reported 28 expired readings including pre-existing rows); >24h staged-file cleanup removed one expired probe file while preserving `/staging/.state/handled_csv_files.json`.
- Dead-letter flow: `test_pipeline_dead_letter_end_to_end` passed; bad CSV was dead-lettered and cleanup left `dead_letters=0`.
- All 11 containers have `json-file` log rotation (`max-size=10m`, `max-file=3`); images are pinned; `.env` is not tracked in Git.

**Not verified in this audit:**
- P-05 browser layout/interaction at 1440/1024/390px (the earlier 2026-12-19 browser check was for P-04).
- Full `docker compose down` + `up -d` persistence cycle.
- Live firing demonstrations for `DockWatchWorkersDown`, `DockWatchIngestQueueBacklog`, and `DockWatchIngestStale`.
- Main-stack campus CSV ingestion (an audit-clone manual cycle did not insert campus rows and the root cause was not established).
- 12-24 hour soak test.
- AWS/Azure deployment.

## Current UI: P-05 Deep Plum
The approved 2026-12-23 redesign replaced the historical P-04 palette with P-05 Deep Plum, Magenta, Rose, Coral, and semantic accents, and added gradients, elevation shadows, hover effects, and a live-dot pulse. The production build from current HEAD passed and the running container serves the P-05 assets. Earlier P-04 reports (`FINAL_REPORT.md` historical sections, `design_report.md`) are superseded and marked historical.

## Fresh-Clone Caveat (2026-12-24 audit)
A fresh clone with a generated `.env` built successfully, but the first `docker compose -p dockwatch_audit up --build -d` exited with RabbitMQ unhealthy after `Error when reading /var/lib/rabbitmq/.erlang.cookie: eacces` (one restart). A second `docker compose -p dockwatch_audit up -d` started all services, and ingestion/API/WebSocket/monitoring were verified. Root cause of the cookie `eacces` was not established. Do not treat fresh-clone startup as reliable on the first attempt.

## How to Check Locally

1. Start the stack:
   ```powershell
   docker compose up -d --build
   ```
2. Open the dashboard: `http://127.0.0.1:8088/` (or `DASHBOARD_PORT` from `.env`; loopback-only by default).
3. Check API health: `http://127.0.0.1:8088/api/health`.
4. Check Grafana: `http://127.0.0.1:3000` using credentials from `.env`; open `DockWatch System Health` and confirm `Last successful ingestion` shows the current date.
5. Run the suite (host test environment needs `requirements-dev.txt` plus API requirements):
   ```powershell
   pytest worker/tests tests api/tests -q
   ```

## Final Status
**PHASES 1-6 IMPLEMENTED AND LOCALLY VERIFIED (main stack, 2026-12-27). Not done: 12-24h soak, P-05 browser re-check, AWS/Azure deployment. Git HEAD `b251aa2`; report cleanup edits are in the working tree.**
