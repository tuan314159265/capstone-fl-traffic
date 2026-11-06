-- HERE is a separate source; do not merge its labels/clients with TomTom implicitly.
CREATE TABLE IF NOT EXISTS here_ingestion_runs (
    run_id UUID PRIMARY KEY,
    area_id TEXT NOT NULL,
    slot_start TIMESTAMPTZ NOT NULL,
    collected_at TIMESTAMPTZ NOT NULL,
    source_updated_at TIMESTAMPTZ,
    http_status INTEGER,
    status TEXT NOT NULL,
    payload_sha256 TEXT,
    raw_payload JSONB,
    inserted_records INTEGER NOT NULL DEFAULT 0,
    duplicate_records INTEGER NOT NULL DEFAULT 0,
    rejected_records INTEGER NOT NULL DEFAULT 0,
    error_type TEXT,
    adapter_version TEXT NOT NULL DEFAULT 'here-flow-v1'
);
CREATE INDEX IF NOT EXISTS here_runs_area_time_idx ON here_ingestion_runs(area_id,collected_at DESC);

CREATE TABLE IF NOT EXISTS here_flow_segments (
    segment_key TEXT PRIMARY KEY,
    description TEXT,
    length_m DOUBLE PRECISION,
    geometry GEOMETRY(MultiLineString,4326) NOT NULL,
    first_seen_at TIMESTAMPTZ NOT NULL,
    last_seen_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS here_segments_geometry_gix ON here_flow_segments USING GIST(geometry);

CREATE TABLE IF NOT EXISTS here_flow_observations (
    observation_id BIGSERIAL PRIMARY KEY,
    run_id UUID NOT NULL REFERENCES here_ingestion_runs(run_id),
    segment_key TEXT NOT NULL REFERENCES here_flow_segments(segment_key),
    source_updated_at TIMESTAMPTZ NOT NULL,
    collected_at TIMESTAMPTZ NOT NULL,
    current_speed_kmh DOUBLE PRECISION,
    free_flow_speed_kmh DOUBLE PRECISION,
    speed_uncapped_kmh DOUBLE PRECISION,
    confidence DOUBLE PRECISION CHECK(confidence BETWEEN 0 AND 1),
    data_basis TEXT NOT NULL CHECK(data_basis IN ('real_time','historical','speed_limit','unknown')),
    jam_factor DOUBLE PRECISION CHECK(jam_factor BETWEEN 0 AND 10),
    traversability TEXT,
    item_sha256 TEXT NOT NULL,
    UNIQUE(segment_key,source_updated_at,item_sha256)
);
CREATE INDEX IF NOT EXISTS here_observations_time_idx ON here_flow_observations(collected_at DESC);
CREATE INDEX IF NOT EXISTS here_observations_segment_time_idx ON here_flow_observations(segment_key,source_updated_at DESC);
