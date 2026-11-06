CREATE TABLE IF NOT EXISTS weather_cells (
    cell_id TEXT PRIMARY KEY,
    location GEOMETRY(Point,4326) NOT NULL,
    cell_size_degrees DOUBLE PRECISION NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS weather_point_assignments (
    config_version TEXT NOT NULL,
    query_point_id TEXT NOT NULL REFERENCES sample_query_points(query_point_id),
    cell_id TEXT NOT NULL REFERENCES weather_cells(cell_id),
    available_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY(config_version,query_point_id)
);
CREATE INDEX IF NOT EXISTS weather_assignment_asof_idx ON weather_point_assignments(query_point_id,available_at DESC);
CREATE TABLE IF NOT EXISTS weather_ingestion_runs (
    run_id UUID PRIMARY KEY,
    cell_id TEXT NOT NULL REFERENCES weather_cells(cell_id),
    slot_start TIMESTAMPTZ NOT NULL,
    collected_at TIMESTAMPTZ NOT NULL,
    http_status INTEGER,
    status TEXT NOT NULL,
    error_type TEXT,
    payload_sha256 TEXT,
    raw_payload JSONB,
    UNIQUE(run_id,cell_id)
);
CREATE TABLE IF NOT EXISTS weather_observations (
    observation_id BIGSERIAL PRIMARY KEY,
    run_id UUID NOT NULL,
    cell_id TEXT NOT NULL,
    observed_at TIMESTAMPTZ NOT NULL,
    collected_at TIMESTAMPTZ NOT NULL,
    interval_seconds INTEGER NOT NULL CHECK(interval_seconds>0),
    temperature_c DOUBLE PRECISION,
    relative_humidity_pct DOUBLE PRECISION CHECK(relative_humidity_pct BETWEEN 0 AND 100),
    precipitation_mm DOUBLE PRECISION CHECK(precipitation_mm>=0),
    rain_mm DOUBLE PRECISION CHECK(rain_mm>=0),
    wind_speed_kmh DOUBLE PRECISION CHECK(wind_speed_kmh>=0),
    weather_code INTEGER,
    model_latitude DOUBLE PRECISION NOT NULL,
    model_longitude DOUBLE PRECISION NOT NULL,
    payload_sha256 TEXT NOT NULL,
    FOREIGN KEY(run_id,cell_id) REFERENCES weather_ingestion_runs(run_id,cell_id),
    UNIQUE(cell_id,observed_at,payload_sha256)
);
CREATE INDEX IF NOT EXISTS weather_observation_asof_idx ON weather_observations(cell_id,collected_at DESC,observed_at DESC);

-- Features are available only if both source time and collection time precede the traffic anchor.
CREATE OR REPLACE VIEW traffic_weather_latest AS
SELECT q.query_point_id,t.observation_id AS tomtom_observation_id,t.collected_at AS tomtom_collected_at,
       t.current_speed_kmh AS tomtom_speed_kmh,a.config_version,a.cell_id,a.available_at AS assignment_available_at,
       w.observation_id AS weather_observation_id,w.observed_at AS weather_observed_at,
       w.collected_at AS weather_collected_at,w.interval_seconds,w.temperature_c,w.relative_humidity_pct,
       w.precipitation_mm,w.rain_mm,w.wind_speed_kmh,w.weather_code,
       extract(epoch FROM t.collected_at-w.observed_at) AS weather_age_s,
       COALESCE(w.observation_id IS NOT NULL AND t.confidence>=0.7 AND t.current_speed_kmh>=0,FALSE) AS weather_feature_eligible
FROM sample_query_points q
LEFT JOIN LATERAL (
    SELECT * FROM traffic_observations WHERE query_point_id=q.query_point_id AND provider='tomtom'
    ORDER BY collected_at DESC,observation_id DESC LIMIT 1
) t ON TRUE
LEFT JOIN LATERAL (
    SELECT * FROM weather_point_assignments WHERE query_point_id=q.query_point_id AND available_at<=t.collected_at
    ORDER BY available_at DESC,config_version DESC LIMIT 1
) a ON TRUE
LEFT JOIN LATERAL (
    SELECT * FROM weather_observations WHERE cell_id=a.cell_id
      AND collected_at<=t.collected_at AND observed_at<=t.collected_at
      AND observed_at>=t.collected_at-interval '45 minutes'
      AND collected_at>=t.collected_at-interval '45 minutes'
    ORDER BY collected_at DESC,observed_at DESC,observation_id DESC LIMIT 1
) w ON TRUE;
