-- DockWatch PostgreSQL Schema (runs on empty volume initialization)

CREATE TABLE IF NOT EXISTS station_readings (
    id BIGSERIAL PRIMARY KEY,
    source TEXT NOT NULL,
    station_id TEXT NOT NULL,
    station_name TEXT,
    observed_at TIMESTAMPTZ NOT NULL,
    bikes_available INTEGER NOT NULL CHECK (bikes_available >= 0),
    ebikes_available INTEGER CHECK (ebikes_available IS NULL OR ebikes_available >= 0),
    docks_available INTEGER NOT NULL CHECK (docks_available >= 0),
    ebike_range_km DOUBLE PRECISION CHECK (ebike_range_km IS NULL OR ebike_range_km >= 0),
    occupancy_pct DOUBLE PRECISION CHECK (occupancy_pct IS NULL OR (occupancy_pct >= 0 AND occupancy_pct <= 100)),
    status_label TEXT NOT NULL CHECK (
        status_label IN (
            'Empty Alert',
            'Full Dock Alert',
            'Low Bikes',
            'Nearly Full',
            'Balanced',
            'OFFLINE'
        )
    ),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    CONSTRAINT uq_station_readings_source_station_time UNIQUE (source, station_id, observed_at)
);

-- Latest-per-station lookup index (used by API fallback when Redis is cold)
CREATE INDEX IF NOT EXISTS idx_station_readings_latest
    ON station_readings (source, station_id, observed_at DESC);

-- Retention cleanup index (7-day pruning)
CREATE INDEX IF NOT EXISTS idx_station_readings_observed_at
    ON station_readings (observed_at);

CREATE TABLE IF NOT EXISTS batches (
    batch_id UUID PRIMARY KEY,
    source TEXT NOT NULL,
    file_path TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('processing', 'done', 'failed')),
    rows_processed INTEGER NOT NULL DEFAULT 0 CHECK (rows_processed >= 0),
    rows_rejected INTEGER NOT NULL DEFAULT 0 CHECK (rows_rejected >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_batches_created_at
    ON batches (created_at DESC);

CREATE TABLE IF NOT EXISTS dead_letters (
    id BIGSERIAL PRIMARY KEY,
    batch_id UUID,
    payload TEXT NOT NULL,
    reason TEXT NOT NULL,
    failed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_dead_letters_failed_at
    ON dead_letters (failed_at DESC);

CREATE TABLE IF NOT EXISTS fleet_totals (
    id BIGSERIAL PRIMARY KEY,
    source TEXT NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL,
    batch_id UUID NOT NULL UNIQUE,
    bikes_total INTEGER NOT NULL CHECK (bikes_total >= 0),
    docks_total INTEGER NOT NULL CHECK (docks_total >= 0),
    alert_count INTEGER NOT NULL CHECK (alert_count >= 0)
);

CREATE INDEX IF NOT EXISTS idx_fleet_totals_recorded_at
    ON fleet_totals (recorded_at DESC, source);
