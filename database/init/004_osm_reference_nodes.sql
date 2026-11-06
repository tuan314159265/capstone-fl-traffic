CREATE TABLE IF NOT EXISTS osm_road_nodes (
    snapshot_id TEXT NOT NULL REFERENCES osm_road_snapshots(snapshot_id),
    node_id BIGINT NOT NULL,
    location GEOMETRY(Point,4326) NOT NULL,
    street_count INTEGER,
    PRIMARY KEY(snapshot_id,node_id)
);
CREATE INDEX IF NOT EXISTS osm_road_nodes_location_gix ON osm_road_nodes USING GIST(location);
