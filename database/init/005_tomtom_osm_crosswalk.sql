-- Independent of the retired HERE integration; one source segment may use many OSM edges.
CREATE TABLE IF NOT EXISTS tomtom_osm_match_runs (
    run_id TEXT PRIMARY KEY,
    osm_snapshot_id TEXT NOT NULL REFERENCES osm_road_snapshots(snapshot_id),
    built_at TIMESTAMPTZ NOT NULL,
    imported_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    source_exported_at TIMESTAMPTZ NOT NULL,
    source_sha256 TEXT NOT NULL,
    policy JSONB NOT NULL,
    summary JSONB NOT NULL,
    CHECK (built_at >= source_exported_at),
    UNIQUE(run_id,osm_snapshot_id)
);

CREATE TABLE IF NOT EXISTS tomtom_osm_matches (
    run_id TEXT NOT NULL,
    query_point_id TEXT NOT NULL REFERENCES sample_query_points(query_point_id),
    osm_snapshot_id TEXT NOT NULL,
    tomtom_segment_id BIGINT REFERENCES road_segments(segment_id),
    tomtom_segment_key TEXT,
    source_observation_id BIGINT REFERENCES traffic_observations(observation_id),
    source_collected_at TIMESTAMPTZ,
    status TEXT NOT NULL CHECK(status IN ('source_missing','outside_osm_scope','source_geometry_unsupported',
        'osm_unmatched','partial_coverage','geometry_mismatch','review_topology','ambiguous','review_osm_direction','review_direction')),
    geometry_status TEXT NOT NULL CHECK(geometry_status IN ('not_matched','geometry_incomplete','geometry_pass')),
    direction_status TEXT NOT NULL DEFAULT 'unverified' CHECK(direction_status='unverified'),
    osm_forward_allowed BOOLEAN NOT NULL,
    osm_reverse_allowed BOOLEAN NOT NULL,
    score DOUBLE PRECISION CHECK(score BETWEEN 0 AND 1),
    metrics JSONB NOT NULL,
    alternatives JSONB NOT NULL,
    PRIMARY KEY(run_id,query_point_id),
    UNIQUE(run_id,query_point_id,osm_snapshot_id),
    FOREIGN KEY(run_id,osm_snapshot_id) REFERENCES tomtom_osm_match_runs(run_id,osm_snapshot_id)
);

CREATE TABLE IF NOT EXISTS tomtom_osm_match_edges (
    run_id TEXT NOT NULL,
    query_point_id TEXT NOT NULL,
    osm_snapshot_id TEXT NOT NULL,
    osm_edge_key TEXT NOT NULL,
    sequence INTEGER NOT NULL CHECK(sequence>=0),
    from_node_id BIGINT,
    to_node_id BIGINT,
    geometry_forward BOOLEAN,
    forward_allowed BOOLEAN NOT NULL,
    reverse_allowed BOOLEAN NOT NULL,
    covered_tomtom_m DOUBLE PRECISION NOT NULL CHECK(covered_tomtom_m>=0),
    reference_weight DOUBLE PRECISION NOT NULL CHECK(reference_weight BETWEEN 0 AND 1),
    PRIMARY KEY(run_id,query_point_id,osm_edge_key),
    UNIQUE(run_id,query_point_id,sequence),
    FOREIGN KEY(run_id,query_point_id,osm_snapshot_id)
        REFERENCES tomtom_osm_matches(run_id,query_point_id,osm_snapshot_id),
    FOREIGN KEY(osm_snapshot_id,osm_edge_key) REFERENCES osm_road_edges(snapshot_id,edge_key),
    FOREIGN KEY(osm_snapshot_id,from_node_id) REFERENCES osm_road_nodes(snapshot_id,node_id),
    FOREIGN KEY(osm_snapshot_id,to_node_id) REFERENCES osm_road_nodes(snapshot_id,node_id)
);

CREATE TABLE IF NOT EXISTS tomtom_osm_match_reviews (
    review_id BIGSERIAL PRIMARY KEY,
    run_id TEXT NOT NULL,
    query_point_id TEXT NOT NULL,
    decision TEXT NOT NULL CHECK(decision IN ('approved','rejected')),
    travel_direction TEXT NOT NULL CHECK(travel_direction IN ('forward','reverse','unknown')),
    reviewer TEXT NOT NULL CHECK(length(trim(reviewer))>=2),
    evidence TEXT NOT NULL CHECK(length(trim(evidence))>=20),
    reviewed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK(decision<>'approved' OR travel_direction<>'unknown'),
    FOREIGN KEY(run_id,query_point_id) REFERENCES tomtom_osm_matches(run_id,query_point_id)
);
CREATE INDEX IF NOT EXISTS tomtom_osm_reviews_latest_idx
    ON tomtom_osm_match_reviews(run_id,query_point_id,reviewed_at DESC,review_id DESC);

CREATE OR REPLACE VIEW tomtom_osm_latest AS
WITH latest_run AS (
    SELECT * FROM tomtom_osm_match_runs ORDER BY built_at DESC,run_id DESC LIMIT 1
), joined AS (
    SELECT r.run_id,greatest(r.built_at,r.imported_at) AS mapping_available_at,r.osm_snapshot_id,s.fetched_at AS osm_available_at,
           m.query_point_id,m.tomtom_segment_id AS mapped_segment_id,m.tomtom_segment_key AS mapped_segment_key,
           m.status AS automatic_status,m.geometry_status,m.score,m.metrics,m.alternatives,
           m.osm_forward_allowed,m.osm_reverse_allowed,
           o.observation_id AS current_observation_id,o.segment_id AS current_segment_id,
           road.segment_key AS current_segment_key,o.collected_at AS tomtom_collected_at,
           o.current_speed_kmh AS tomtom_speed_kmh,o.confidence AS tomtom_confidence,
           v.review_id,v.decision,v.travel_direction,v.reviewer,v.evidence,v.reviewed_at,
           COALESCE(e.edge_count,0) AS edge_count,COALESCE(e.edges,'[]'::jsonb) AS edges,
           COALESCE(v.decision='approved' AND v.reviewed_at>=r.built_at AND v.reviewed_at<=now()
              AND m.status='review_direction' AND m.geometry_status='geometry_pass'
              AND ((v.travel_direction='forward' AND m.osm_forward_allowed)
                OR (v.travel_direction='reverse' AND m.osm_reverse_allowed))
              AND e.edge_count>0,FALSE) AS review_valid
    FROM latest_run r JOIN osm_road_snapshots s ON s.snapshot_id=r.osm_snapshot_id
    JOIN tomtom_osm_matches m ON m.run_id=r.run_id
    LEFT JOIN LATERAL (
        SELECT * FROM traffic_observations WHERE query_point_id=m.query_point_id AND provider='tomtom'
        ORDER BY collected_at DESC,observation_id DESC LIMIT 1
    ) o ON TRUE
    LEFT JOIN road_segments road ON road.segment_id=o.segment_id
    LEFT JOIN LATERAL (
        SELECT * FROM tomtom_osm_match_reviews WHERE run_id=m.run_id AND query_point_id=m.query_point_id
        ORDER BY reviewed_at DESC,review_id DESC LIMIT 1
    ) v ON TRUE
    LEFT JOIN LATERAL (
        SELECT count(*)::integer AS edge_count,jsonb_agg(jsonb_build_object(
            'osm_edge_key',me.osm_edge_key,'sequence',me.sequence,'from_node_id',me.from_node_id,
            'to_node_id',me.to_node_id,'geometry_forward',me.geometry_forward,
            'forward_allowed',me.forward_allowed,'reverse_allowed',me.reverse_allowed,
            'covered_tomtom_m',me.covered_tomtom_m,'reference_weight',me.reference_weight,'tags',oe.tags)
            ORDER BY me.sequence) AS edges
        FROM tomtom_osm_match_edges me JOIN osm_road_edges oe
          ON (oe.snapshot_id,oe.edge_key)=(me.osm_snapshot_id,me.osm_edge_key)
        WHERE me.run_id=m.run_id AND me.query_point_id=m.query_point_id
    ) e ON TRUE
)
SELECT *,
    CASE WHEN current_observation_id IS NULL THEN 'source_missing'
         WHEN current_segment_id IS DISTINCT FROM mapped_segment_id OR current_segment_key IS DISTINCT FROM mapped_segment_key
           THEN 'source_geometry_changed'
         WHEN decision='rejected' THEN 'rejected_by_review'
         WHEN review_valid THEN 'confirmed_by_review'
         ELSE automatic_status END AS status,
    CASE WHEN review_valid AND current_segment_id=mapped_segment_id AND current_segment_key=mapped_segment_key
      THEN travel_direction ELSE 'unverified' END AS direction_status,
    COALESCE(review_valid AND current_segment_id=mapped_segment_id AND current_segment_key=mapped_segment_key
        AND tomtom_confidence>=0.7 AND tomtom_speed_kmh>=0
        AND mapping_available_at<=tomtom_collected_at AND osm_available_at<=tomtom_collected_at
        AND reviewed_at<=tomtom_collected_at,FALSE) AS eligible_for_training
FROM joined;
