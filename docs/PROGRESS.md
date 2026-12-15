# DockWatch Progress Log

Tracks completed work and upcoming steps per [DockWatch_PRD_v1.2.pdf](DockWatch_PRD_v1.2.pdf).

## Finished

- **Phase 0 (Repo, Compose Infra Skeleton & Config):**
  - Initialized Git repository (`git init`), created `.gitignore`, `.gitattributes`, `.env.example`, `.env`, `README.md`, `data/csv/.gitkeep`, `docs/PROGRESS.md`, `docs/ERRORS.md`.
  - Created Phase 0 `docker-compose.yml` infra skeleton (`postgres:18-alpine`, `rabbitmq:4.3-management-alpine`, `redis:8-alpine` with healthchecks, `127.0.0.1` bindings, and log rotation).
  - Created `rabbitmq/enabled_plugins` and `rabbitmq/rabbitmq.conf`.
  - Created blank fixture placeholders in `worker/tests/fixtures/` (`gbfs_station_information.json`, `gbfs_station_status.json`, `citybikes_santander.json`) for manual live API capture.
- **Phase 1 (Database, CSV Generator, Parsers, Cleaning, Status, Unit Tests):**
  - Created `database/init.sql` (`station_readings`, `batches`, `dead_letters`, `fleet_totals`, constraints, and indexes).
  - Created `ingestor/scripts/make_test_csv.py` (campus CSV generator with miles, duplicates, missing fields, negative counts, and `--bad-header` mode).
  - Created `worker/app/__init__.py`, `config.py`, `status.py`, `parsers.py`, `cleaning.py`.
  - Created `requirements-dev.txt` and unit tests in `worker/tests/` (`conftest.py`, `test_status.py`, `test_cleaning.py`, `test_parsers.py`).

## Next

- **User manual verification for Phase 0 + Phase 1:**
  - Fetch real GBFS (`station_information.json`, `station_status.json`) and CityBikes (`santander-cycles`) responses into the blank files in `worker/tests/fixtures/` and confirm field names (`num_bikes_available` vs `num_ebikes_available`, `extra.*`).
  - Run `docker manifest inspect` to verify/pin exact Docker image patch tags in `docker-compose.yml` and `README.md`.
  - Start Phase 0 infra (`docker compose up -d`) and verify `postgres`, `rabbitmq`, `redis` are healthy and `database/init.sql` tables exist.
  - Install `requirements-dev.txt` and run `pytest worker/tests`.
- **Phase 2 (after approval):** Ingestor (`ingestor/`), RabbitMQ quorum queue (`ingest.files`) + dead-letter (`ingest.dead`), staging volume, and 2 worker replicas (`worker/app/main.py`, `db.py`, `live.py`, `dead_letter.py`, `metrics.py`).
- **Phase 3:** Redis latest state (Lua CAS) + pub/sub, FastAPI REST endpoints and `/ws` WebSocket.
- **Phase 4:** React + Vite dashboard (P-01 palette, Swiss Technical Grid, 30 anti-slop rules) and nginx reverse proxy.
- **Phase 5:** Pushgateway, Prometheus (`alerts.yml`), Grafana provisioning, and `docker stats` memory measurement.
- **Phase 6:** Final README, soak test, demo rehearsal (and optional Azure deployment if requested).
