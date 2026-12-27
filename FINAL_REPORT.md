# DockWatch Final Report

**Date:** 2026-12-27 (report cleanup and local verification audit)
**Status:** LOCAL VERIFICATION COMPLETE FOR THE MAIN STACK — AWS/AZURE DEPLOYMENT NOT DONE, 12-24 HOUR SOAK NOT PERFORMED, P-05 BROWSER RE-CHECK NOT REPEATED

## 1) Inventory: PRD Section 8 Monitoring Files

| File | Status | Details |
|------|--------|---------|
| `monitoring/prometheus/prometheus.yml` | PRESENT | Scrapes itself, workers via DNS A `worker:8000`, RabbitMQ `15692`, and Pushgateway `9091` with `honor_labels: true` |
| `monitoring/prometheus/alerts.yml` | PRESENT | 4 rules: `DockWatchWorkersDown`, `DockWatchIngestQueueBacklog`, `DockWatchFailedBatches`, `DockWatchIngestStale` |
| `monitoring/grafana/provisioning/datasources/prometheus.yml` | PRESENT | Fixed UID `prometheus`, URL `http://prometheus:9090`, `editable: false` |
| `monitoring/grafana/provisioning/dashboards/dashboards.yml` | PRESENT | File provider, path `/var/lib/grafana/dashboards` |
| `monitoring/grafana/dashboards/system_health.json` | PRESENT | 7 panels; monitoring dashboard series colors are P-04 (`#7FB3B6`, `#C6601F`, `#F4D6B0`); `Last successful ingestion` expression fixed to multiply seconds by 1000 |
| `docker-compose.yml` | PRESENT | 10 services / 11 containers, loopback bindings for infra and monitoring, named volumes, healthchecks, per-service memory limits and log rotation |
| `.env.example` | PRESENT | Monitoring and app variables with safe placeholders; `.env` remains untracked |
| `.gitignore` | PRESENT | Excludes `.env`, caches; keeps `.env.example` and `data/csv/.gitkeep` |
| `docs/DockWatch_PRD_v1.2.pdf` | PRESENT | In `docs/` |
| `ingestor/app/metrics.py` | PRESENT | Pushgateway pusher (job `dockwatch_ingestor`) |
| `worker/app/metrics.py` | PRESENT | Worker metrics (`dockwatch_worker_*`) |

**Other files:** `tests/test_monitoring.py` (6 tests), `tests/test_pipeline.py` (3 end-to-end tests), `api/tests/test_api.py` (5 tests), `worker/tests/` (43 tests; total 57), `design_report.md` (historical P-04 design report, superseded by P-05), and documentation (`README.md`, `docs/PROGRESS.md`, `docs/ERRORS.md`).

## 2) Current Verified Requirements Status

| Requirement | Status | Verified evidence (2026-12-27 audit unless noted) |
|-------------|--------|----------------------------------------------------|
| FR-1 GBFS/CityBikes collection | VERIFIED | Manual ingestor cycles exit 0 with `published=2, errors=0`; `/api/stations` returns 500 stations across `lyft_bay` and `santander_cycles`; fresh-clone audit observed both API HTTP 200 and ingested rows |
| FR-2 Atomic staging | IMPLEMENTED / NOT FAULT-INJECTED | Code uses temp file + `os.replace`; staged files present; no crash fault-injection in this audit |
| FR-3 Workers consume RabbitMQ files | VERIFIED | Both worker replicas running; queues have 2 consumers and 0 ready/unacked messages; worker logs show committed batches and 250 processed rows per API batch |
| FR-4 Dead-letter after delivery limit | VERIFIED | `test_pipeline_dead_letter_end_to_end` passed in 57-test run; worker logs showed bad CSV rejected/requeued then `Recorded dead letter ... reason=delivery_limit`; test cleanup left `dead_letters=0` |
| FR-5 PostgreSQL storage and fleet totals | VERIFIED | Counts `station_readings=41422`, `fleet_totals=730`, `batches=730` (all `done`), `dead_letters=0` at final inspection |
| FR-6 Redis latest state | VERIFIED | `stations:latest` HLEN = 500; workers published updates; Redis restart preserved HLEN 500 |
| FR-7 FastAPI REST + WebSocket | VERIFIED | `/`, `/terms`, `/api/health` (`ok`), `/api/summary`, `/api/stations` (500), `/api/trend?hours=24` (33 points) 200; missing station 404; `hours=25` 422; WebSocket 101 with 500-station snapshot and 181 live updates |
| FR-8 Dashboard | PARTIALLY VERIFIED | Production build from current HEAD passed (`tsc -b && vite build`); running container serves P-05 assets; API/WS verified. Full P-05 browser interaction/layout check was not repeated |
| FR-9 Pushgateway metrics | VERIFIED | Pushgateway target UP; `dockwatch_ingestor_last_success_timestamp_seconds` present and queried live through Grafana/Prometheus |
| FR-10 Grafana 7-panel dashboard | VERIFIED | UID `dockwatch-system-health` provisioned; home redirect works; 7 panels present; `Last successful ingestion` live value decoded to `2026-12-27T00:30:11Z` |
| NFR: Data visible within 60s | OBSERVED | Manual ingestor cycle published at 00:33:20, worker committed batches at 00:33:21, API/WS reflected updates |
| NFR: WebSocket auto-reconnect | PARTIAL | Server logged allowed Redis Pub/Sub reconnect warnings after restart and recovered; `/api/health` returned `ok`. Browser client reconnect was not re-tested in this audit |
| NFR: Services restart automatically | CONFIGURED | `restart: unless-stopped` on all 10 Compose services; crash-auto-restart was not separately fault-injected (manual restarts used during audit) |
| NFR: Data survives restarts | VERIFIED (container restart) | Restarting `postgres` and `redis` preserved all counts and Redis HLEN 500; full `docker compose down` + `up -d` was not repeated in this audit |
| NFR: Secrets only in `.env` | VERIFIED | `git ls-files` shows only `.env.example`; `git log --all -- .env` returned nothing; `.env` is ignored/untracked |
| NFR: UTC stored, local time shown with zone | NOT RE-AUDITED | Implemented in UI code; not part of 2026-12-27 runtime checks |

## 3) Actual Acceptance Results (2026-12-27)

### Automated suite
Command: `pytest worker/tests tests api/tests -q` (with API requirements installed in temporary host verify venv; `.env` `DASHBOARD_PORT=8088`)
Result: **57 passed, 4 warnings in 18.11s** (Pika `BlockingConnection` deprecation warnings).

### Compose, containers, logs
- `docker compose config -q`: exit 0.
- 10 services / 11 containers Up; `postgres`, `rabbitmq`, `redis`, `pushgateway`, `prometheus`, `grafana` healthy.
- All 11 containers inspected: `RestartCount=0`, `OOMKilled=false` at final inspection.
- All 11 containers have `json-file` logging with `max-size=10m`, `max-file=3`.
- Images are pinned (no `latest`): `postgres:18.7-alpine`, `rabbitmq:4.3.9-management-alpine`, `redis:8.12.2-alpine`, `prom/pushgateway:v1.11.5`, `prom/prometheus:v3.13.7`, `grafana/grafana:13.3.3`, plus pinned Python/Node/nginx build stages.

### API and WebSocket through nginx
- Base URL: `http://127.0.0.1:8088` (loopback only).
- `GET /` 200; `GET /terms` 200; served assets `index-BVBaAkhf.css` (31604 bytes) and `index-BUgGlKTl.js` (376986 bytes), containing P-05 token `#1A0F2E`, 19 `gradient` occurrences, 18 `box-shadow` occurrences.
- `GET /api/health` 200 `status=ok`, postgres `ok`, redis `ok`, live CityBikes remaining limit present.
- `GET /api/summary` 200; `GET /api/stations` 200 count 500; `GET /api/trend?hours=24` 200 with 33 points; `hours=25` 422; missing station 404.
- WebSocket `ws://127.0.0.1:8088/ws`: handshake 101, snapshot 500 stations, one `updates` frame arrived before the snapshot during connect (connect/subscribe ordering; not fixed in this audit), then 181 live `updates` frames from `lyft_bay` and `santander_cycles` during an ingestor cycle (`published=2, errors=0`).

### Prometheus, Pushgateway, Grafana
- `promtool check config /etc/prometheus/prometheus.yml`: SUCCESS (1 rule file found).
- `promtool check rules /etc/prometheus/alerts.yml`: SUCCESS (4 rules found).
- Targets UP: `prometheus`, `pushgateway`, `rabbitmq`, two `worker` replicas (5/5).
- All 4 alert rules health `ok`; final states all `inactive`. `DockWatchFailedBatches` fired during the bad-CSV dead-letter test and cleared after its 5-minute window. `DockWatchWorkersDown`, `DockWatchIngestQueueBacklog`, and `DockWatchIngestStale` were not live-fired in this audit; the backlog rule was not live-saturated (`ingest.files` ready = 0).
- Prometheus runtime retention reports `1w`; `startTime` `2026-12-26T21:45:50Z`.
- Grafana container recreated on `2026-12-27T00:22:24Z` with `docker compose up -d --force-recreate grafana` (no volume deletion), healthy, restarts 0.
- Grafana `/api/health` 200 `database=ok`, version `13.3.3`.
- Provisioned dashboard UID `dockwatch-system-health` version 2, folder `DockWatch`; `/api/dashboards/home` returns redirect `/d/default-home-dashboard/dockwatch-system-health`.
- Panel `Last successful ingestion`: expression `dockwatch_ingestor_last_success_timestamp_seconds * 1000`, unit `dateTimeAsIso`; `/api/ds/query` returned `1798331411100.3748` ms = `2026-12-27T00:30:11.100375+00:00`, age 75.3s at check. The previous `1970-01-22` display was caused by interpreting Unix seconds as milliseconds.

### Memory snapshot (not a soak)
`docker stats --no-stream`: grafana 258.4MiB/768MiB; rabbitmq 137.1MiB/384MiB; postgres 45.4MiB/256MiB (startup had shown 153.1MiB); prometheus 117.2MiB/192MiB; api 48.59MiB/192MiB; worker-1 35.46MiB/128MiB; worker-2 35.49MiB/128MiB; redis 6.93MiB/128MiB; pushgateway 18.3MiB/64MiB; dashboard 8.05MiB/64MiB; ingestor 9.87MiB/128MiB.

## 4) Trend Data Fix (Historical + Current Check)

- Original issue: `/api/trend` returned inflated values due to summing multiple batches from the same source within one 5-minute bucket.
- Fix in `api/app/db.py`: select the latest batch per (5-minute bucket, source) with `ROW_NUMBER() ... PARTITION BY bucket, source ORDER BY recorded_at DESC`, then sum across sources; use `TIMESTAMPTZ '1970-01-01'` as the `date_bin` anchor.
- Response shape remains `list[dict]` with `bucket`, `source`, `bikes_total`.
- Current audit verified `GET /api/trend?hours=24` returns 200 with 33 points and latest point `{'bucket': '2026-12-27T00:30:00+00:00', 'source': None, 'bikes_total': 4387}` (at the time of that check). Exact independent-SQL bucket comparison was last recorded on 2026-12-19 and was not repeated on 2026-12-27.

## 5) Persistence, Retention, Dead-Letter, Cleanup

### Persistence
- Before `docker compose restart postgres redis`: `station_readings=40170`, `fleet_totals=722`, `batches=722`, `dead_letters=0`, Redis `stations:latest=500`.
- After both became healthy: identical counts (40170 / 722 / 722 / 0) and Redis HLEN 500.
- `/api/health` immediately after restart returned `degraded` with `terminating connection due to administrator command` for PostgreSQL; next check after ~3s returned `ok` with postgres/redis ok. API logs showed expected Redis Pub/Sub reconnect retries. Workers processed new batches after restart.
- Full `docker compose down` + `up -d` cycle was not repeated in this audit.

### Retention cleanup
- Inserted probe row: `station_readings` with `station_id='retention_probe_20261227'`, `observed_at = NOW() - interval '8 days'`.
- Created expired staged file `/staging/retention_probe_old.json` with mtime 25 hours old.
- Restarted both workers and ran `docker compose exec -T ingestor python -m app.main` (exit 0, `published=2, errors=0`).
- Results: probe row count `0`; worker log `Hourly retention cleanup deleted 28 old reading(s)` (probe plus pre-existing expired rows); ingestor log `Cleaned up 1 expired staged file(s)`; `/staging/.state/handled_csv_files.json` preserved.

### Dead-letter
- `test_pipeline_dead_letter_end_to_end` passed; worker logs showed invalid CSV rejected with requeue, then dead-letter recorded (`delivery_limit`) and batch marked failed; test cleanup removed test rows/file and final DB showed `dead_letters=0`, all batches `done`.

### Not verified
- Main-stack campus CSV ingestion; an audit-clone manual cycle did not insert campus rows and the root cause was not established.
- Live firing demos for workers-down, queue-backlog, and stale-ingest alerts.
- 12-24 hour soak.
- Browser layout/interaction of P-05 at 1440/1024/390px.

## 6) Clean-Clone Audit (2026-12-24, Corrected)

- Created a fresh clone at `C:\Users\UA\AppData\Local\Temp\opencode\dockwatch-aws-audit-20261224` from local main at `c1e0a63`; created `.env` from `.env.example` only, with generated 32-character passwords and `DASHBOARD_PORT=55728`.
- `docker compose -p dockwatch_audit up --build -d` built successfully, but RabbitMQ first boot logged `Error when reading /var/lib/rabbitmq/.erlang.cookie: eacces`, restarted once (`RestartCount=1`), and Compose exited with `dependency failed to start: container dockwatch_audit-rabbitmq-1 is unhealthy`.
- Retrying `docker compose -p dockwatch_audit up -d` started all remaining services. The stack reached 11 running containers (6 healthy), and startup ingestion, Postgres/Redis data flow, API routes through nginx, Prometheus targets/rules, Grafana health, and WebSocket live updates were verified.
- Root cause of the RabbitMQ cookie `eacces` was not established. The fresh-clone audit volumes `dockwatch_audit_*` remain and were not deleted.
- Earlier claims that fresh-clone startup succeeded on the first attempt were removed/corrected in README and PROGRESS.

## 7) UI Status

- The approved P-05 Deep Plum redesign (`c1e0a63`, approved 2026-12-23) supersedes the historical P-04 palette and anti-slop "no gradients/no shadows" state.
- Production build from current HEAD passed via Docker (`tsc -b && vite build`), and the running main dashboard container serves P-05 assets (`index-BVBaAkhf.css`, `index-BUgGlKTl.js`). The CSS contains the P-05 token `#1A0F2E`, 19 gradient occurrences, and 18 `box-shadow` occurrences.
- The earlier 2026-12-19 headless browser check at 1440/1024/390px was for P-04 and is historical only; P-05 browser layout/interaction checks were not performed in this audit.
- `design_report.md` is marked historical and superseded by P-05.

## 8) Documentation Cleanup (2026-12-27)

Corrected or removed unverified/stale claims in:
- `README.md`: replaced 2026-12-19 "55 passed"/first-attempt clean-clone claims with current verified status and explicit not-re-verified list; corrected dashboard default port to 8088 and local `.env` port; updated soak baseline to 2026-12-27 measured snapshot; qualified historical P-04 browser checks; noted AWS/Azure not done.
- `FINAL_REPORT.md`: replaced stale "awaiting manual verification", P-04-only audit, 55-passed, pending trend/clean-clone, and "no commits/uncommitted" claims with current verified status, corrected clean-clone result, and explicit unverified list.
- `SIMPLE_SUMMARY.md`: rewritten to reflect current P-05/local-verification status and actual 57-test result.
- `docs/PROGRESS.md`: added 2026-12-27 current verification status; corrected clean-clone claim, README contents claim, historical 55-passed/no-commit notes, and P-05 verification status.
- `design_report.md`: added historical/superseded banner.
- `docs/ERRORS.md`: added historical-context note and entries for the Grafana timestamp bug/fix, clean-clone RabbitMQ first-boot failure, and report-claim cleanup.

No application code, tests, or runtime configuration were changed during report cleanup.

## 9) Soak Baseline (Snapshot 2026-12-27, Not a 12-24h Soak)

- Container memory: see Section 3 and README table.
- `docker system df`: Images 3.753GB (10 active); Containers 11 active; Local Volumes 730.3MB (6 active; 18 total including retained audit volumes); Build Cache 992.7MB.
- DB: `station_readings=41422`, `fleet_totals=730`, `batches=730`, `dead_letters=0`.
- Queues: `ingest.files` ready=0, unacked=0, consumers=2; `ingest.dead` ready=0, unacked=0, consumers=2.
- Restarts: 0 restarts / 0 OOM kills across all 11 containers at inspection.
- Prometheus retention: 7d (`1w` reported at runtime).

Post-soak checklist remains unchecked; 12-24 hour soak was not performed.

## Final Status

```
LOCAL VERIFICATION COMPLETE (main stack, 2026-12-27)
NOT DONE: 12-24h soak, P-05 browser re-check, AWS/Azure deployment
```

- Git HEAD at audit end: `b251aa2`; report cleanup edits are uncommitted in the working tree.
- The Grafana timestamp fix is in `monitoring/grafana/dashboards/system_health.json` (committed in `a001c84`) and was verified live after recreating Grafana without deleting volumes.
