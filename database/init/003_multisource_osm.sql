CREATE TABLE IF NOT EXISTS osm_road_snapshots (
    snapshot_id TEXT PRIMARY KEY,
    fetched_at TIMESTAMPTZ NOT NULL,
    osm_base_at TIMESTAMPTZ,
    metadata JSONB NOT NULL
);
CREATE TABLE IF NOT EXISTS osm_road_edges (
    snapshot_id TEXT NOT NULL REFERENCES osm_road_snapshots(snapshot_id),
    edge_key TEXT NOT NULL,
    tags JSONB NOT NULL,
    directed_edges JSONB NOT NULL,
    geometry GEOMETRY(LineString,4326) NOT NULL,
    PRIMARY KEY(snapshot_id,edge_key)
);
CREATE INDEX IF NOT EXISTS osm_road_edges_geometry_gix ON osm_road_edges USING GIST(geometry);

CREATE TABLE IF NOT EXISTS traffic_integration_runs (
    integration_id TEXT PRIMARY KEY,
    osm_snapshot_id TEXT NOT NULL REFERENCES osm_road_snapshots(snapshot_id),
    built_at TIMESTAMPTZ NOT NULL,
    method TEXT NOT NULL,
    source_geometry_sha256 TEXT NOT NULL,
    audit JSONB NOT NULL
);
CREATE TABLE IF NOT EXISTS traffic_source_links (
    integration_id TEXT NOT NULL REFERENCES traffic_integration_runs(integration_id),
    query_point_id TEXT NOT NULL REFERENCES sample_query_points(query_point_id),
    tomtom_segment_key TEXT NOT NULL,
    here_segment_key TEXT REFERENCES here_flow_segments(segment_key),
    osm_snapshot_id TEXT NOT NULL,
    osm_edge_key TEXT,
    status TEXT NOT NULL,
    spatial_score DOUBLE PRECISION,
    direction_resolved BOOLEAN NOT NULL,
    metrics JSONB NOT NULL,
    PRIMARY KEY(integration_id,query_point_id),
    FOREIGN KEY(osm_snapshot_id,osm_edge_key) REFERENCES osm_road_edges(snapshot_id,edge_key)
);

-- This is one row per original TomTom query point, never one row per expanded
-- OSM edge. Unmatched/ambiguous rows remain visible with here_feature_eligible=false.
CREATE OR REPLACE VIEW traffic_multisource_latest AS
WITH current_integration AS (
    SELECT * FROM traffic_integration_runs ORDER BY built_at DESC,integration_id LIMIT 1
)
SELECT l.query_point_id,i.integration_id,i.built_at AS mapping_available_at,
       l.status AS mapping_status,l.spatial_score,l.direction_resolved,l.metrics,
       l.osm_snapshot_id,l.osm_edge_key,s.fetched_at AS osm_available_at,e.tags AS osm_tags,
       l.tomtom_segment_key AS mapped_tomtom_segment_key,t.segment_key AS current_tomtom_segment_key,
       t.observation_id AS tomtom_observation_id,t.collected_at AS tomtom_collected_at,
       t.current_speed_kmh AS tomtom_speed_kmh,t.confidence AS tomtom_confidence,
       l.here_segment_key,h.observation_id AS here_observation_id,h.collected_at AS here_collected_at,
       h.source_updated_at AS here_source_updated_at,h.current_speed_kmh AS here_speed_kmh,
       h.confidence AS here_confidence,h.data_basis AS here_data_basis,
       extract(epoch FROM t.collected_at-h.collected_at) AS here_availability_lag_s,
       extract(epoch FROM t.collected_at-h.source_updated_at) AS here_source_age_s,
       COALESCE(l.status='matched_oneway' AND l.direction_resolved
           AND t.segment_key=l.tomtom_segment_key AND t.confidence>=0.7
           AND t.current_speed_kmh IS NOT NULL AND t.current_speed_kmh>=0
           AND h.observation_id IS NOT NULL AND i.built_at<=t.collected_at
           AND s.fetched_at<=t.collected_at,FALSE) AS here_feature_eligible,
       CASE WHEN l.status<>'matched_oneway' THEN l.status
            WHEN t.segment_key IS DISTINCT FROM l.tomtom_segment_key THEN 'tomtom_geometry_changed'
            WHEN t.confidence IS NULL OR t.confidence<0.7 THEN 'tomtom_quality_low'
            WHEN i.built_at>t.collected_at OR s.fetched_at>t.collected_at THEN 'mapping_not_yet_available'
            WHEN h.observation_id IS NULL THEN 'no_recent_nonconflicting_realtime_here'
            ELSE 'ready' END AS integration_readiness
FROM current_integration i
JOIN traffic_source_links l USING(integration_id)
JOIN osm_road_snapshots s ON s.snapshot_id=l.osm_snapshot_id
LEFT JOIN osm_road_edges e ON (e.snapshot_id,e.edge_key)=(l.osm_snapshot_id,l.osm_edge_key)
LEFT JOIN LATERAL (
    SELECT o.observation_id,o.collected_at,o.current_speed_kmh,o.confidence,r.segment_key
    FROM traffic_observations o JOIN road_segments r USING(segment_id)
    WHERE o.query_point_id=l.query_point_id AND o.provider='tomtom'
    ORDER BY o.collected_at DESC,o.observation_id DESC LIMIT 1
) t ON TRUE
LEFT JOIN LATERAL (
    SELECT o.* FROM here_flow_observations o
    WHERE o.segment_key=l.here_segment_key AND o.data_basis='real_time'
      AND o.current_speed_kmh IS NOT NULL
      AND o.collected_at<=t.collected_at
      AND o.collected_at>=t.collected_at-interval '20 minutes'
      AND o.source_updated_at<=t.collected_at
      AND o.source_updated_at>=t.collected_at-interval '20 minutes'
      AND NOT EXISTS (
          SELECT 1 FROM here_flow_observations conflict
          WHERE conflict.segment_key=o.segment_key AND conflict.source_updated_at=o.source_updated_at
            AND conflict.current_speed_kmh IS DISTINCT FROM o.current_speed_kmh
      )
    ORDER BY o.collected_at DESC,o.observation_id DESC LIMIT 1
) h ON TRUE;
