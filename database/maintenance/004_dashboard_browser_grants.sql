-- The existing dashboard login can only read the explicit explorer relations.
-- Do not grant broad access to all current/future public tables.
GRANT SELECT ON sample_intersections, sample_query_points, data_source_assignments,
  road_segments, traffic_observations, provider_events, here_ingestion_runs,
  here_flow_segments, here_flow_observations, osm_road_snapshots, osm_road_edges,
  traffic_integration_runs, traffic_source_links, traffic_multisource_latest, osm_road_nodes,
  tomtom_osm_match_runs,tomtom_osm_matches,tomtom_osm_match_edges,tomtom_osm_match_reviews,tomtom_osm_latest,
  weather_cells,weather_point_assignments,weather_ingestion_runs,weather_observations,traffic_weather_latest
TO traffic_dashboard;
