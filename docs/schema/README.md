# Schema PostgreSQL/PostGIS hiện tại

Đối chiếu database AWS lúc `2026-11-06T09:42:15.506531+00:00`: **22 bảng, 3 view, 28 ràng buộc FK**. Có 91 điểm lịch sử, 90 điểm đang thu. HERE đã dừng; giữ dữ liệu lịch sử. Thêm crosswalk TomTom–OSM có phiên bản và Open-Meteo ngày 06/11.

Các cột PK trong cùng bảng tạo khóa chính ghép. Nhãn FK nhiều cột biểu diễn một FK ghép đến đúng snapshot/cạnh/node, không phải các FK độc lập. `tomtom_segment_key` trong bảng links cũ là tham chiếu logic; `osm_road_edges.directed_edges` lưu u/v/k bằng JSONB. Bảng crosswalk mới có FK node/cạnh riêng. View không có PK/FK vật lý.

Đường liền/chấm dùng ngữ nghĩa quan hệ định danh/không định danh của Mermaid ER. Luồng đọc view được vẽ riêng, không giả thành ràng buộc SQL.

```mermaid
erDiagram
    direction LR

    sample_intersections {
        text intersection_id PK "text; NOT NULL"
        text name "text; NOT NULL"
        text city "text; NOT NULL"
        character country_code "character(2); NOT NULL"
        text assigned_provider "text; NOT NULL"
        geometry location "geometry(Point,4326); NOT NULL"
        timestamp_with_time_zone created_at "timestamp with time zone; NOT NULL"
    }

    sample_query_points {
        text query_point_id PK "text; NOT NULL"
        text intersection_id FK "text; NOT NULL"
        text approach_label "text; NOT NULL"
        geometry location "geometry(Point,4326); NOT NULL"
        timestamp_with_time_zone created_at "timestamp with time zone; NOT NULL"
    }

    data_source_assignments {
        text intersection_id PK, FK "text; NOT NULL"
        text provider "text; NOT NULL"
        text acquisition_mode "text; NOT NULL"
        text access_status "text; NOT NULL"
        jsonb provider_config "jsonb; NOT NULL"
        timestamp_with_time_zone updated_at "timestamp with time zone; NOT NULL"
    }

    road_segments {
        bigint segment_id PK "bigint; NOT NULL"
        text provider "text; NOT NULL"
        text segment_key "text; NOT NULL"
        text functional_road_class "text"
        geometry geometry "geometry(LineString,4326); NOT NULL"
        timestamp_with_time_zone first_seen_at "timestamp with time zone; NOT NULL"
        timestamp_with_time_zone last_seen_at "timestamp with time zone; NOT NULL"
    }

    traffic_observations {
        bigint observation_id PK "bigint; NOT NULL"
        text query_point_id FK "text; NOT NULL"
        bigint segment_id FK "bigint; NOT NULL"
        text provider "text; NOT NULL"
        timestamp_with_time_zone source_updated_at "timestamp with time zone"
        timestamp_with_time_zone collected_at "timestamp with time zone; NOT NULL"
        double_precision current_speed_kmh "double precision"
        double_precision free_flow_speed_kmh "double precision"
        double_precision current_travel_time_s "double precision"
        double_precision free_flow_travel_time_s "double precision"
        double_precision confidence "double precision"
        boolean road_closed "boolean"
        jsonb raw_response "jsonb; NOT NULL"
    }

    provider_events {
        bigint event_id PK "bigint; NOT NULL"
        text intersection_id FK "text"
        text provider "text; NOT NULL"
        text provider_event_id "text"
        text event_type "text; NOT NULL"
        timestamp_with_time_zone observed_at "timestamp with time zone"
        timestamp_with_time_zone collected_at "timestamp with time zone; NOT NULL"
        geometry geometry "geometry(Geometry,4326)"
        double_precision speed_kmh "double precision"
        double_precision regular_speed_kmh "double precision"
        double_precision reliability "double precision"
        double_precision confidence "double precision"
        jsonb raw_payload "jsonb; NOT NULL"
    }

    here_ingestion_runs {
        uuid run_id PK "uuid; NOT NULL"
        text area_id "text; NOT NULL"
        timestamp_with_time_zone slot_start "timestamp with time zone; NOT NULL"
        timestamp_with_time_zone collected_at "timestamp with time zone; NOT NULL"
        timestamp_with_time_zone source_updated_at "timestamp with time zone"
        integer http_status "integer"
        text status "text; NOT NULL"
        text payload_sha256 "text"
        jsonb raw_payload "jsonb"
        integer inserted_records "integer; NOT NULL"
        integer duplicate_records "integer; NOT NULL"
        integer rejected_records "integer; NOT NULL"
        text error_type "text"
        text adapter_version "text; NOT NULL"
    }

    here_flow_segments {
        text segment_key PK "text; NOT NULL"
        text description "text"
        double_precision length_m "double precision"
        geometry geometry "geometry(MultiLineString,4326); NOT NULL"
        timestamp_with_time_zone first_seen_at "timestamp with time zone; NOT NULL"
        timestamp_with_time_zone last_seen_at "timestamp with time zone; NOT NULL"
    }

    here_flow_observations {
        bigint observation_id PK "bigint; NOT NULL"
        uuid run_id FK "uuid; NOT NULL"
        text segment_key FK "text; NOT NULL"
        timestamp_with_time_zone source_updated_at "timestamp with time zone; NOT NULL"
        timestamp_with_time_zone collected_at "timestamp with time zone; NOT NULL"
        double_precision current_speed_kmh "double precision"
        double_precision free_flow_speed_kmh "double precision"
        double_precision speed_uncapped_kmh "double precision"
        double_precision confidence "double precision"
        text data_basis "text; NOT NULL"
        double_precision jam_factor "double precision"
        text traversability "text"
        text item_sha256 "text; NOT NULL"
    }

    osm_road_snapshots {
        text snapshot_id PK "text; NOT NULL"
        timestamp_with_time_zone fetched_at "timestamp with time zone; NOT NULL"
        timestamp_with_time_zone osm_base_at "timestamp with time zone"
        jsonb metadata "jsonb; NOT NULL"
    }

    osm_road_edges {
        text snapshot_id PK, FK "text; NOT NULL"
        text edge_key PK "text; NOT NULL"
        jsonb tags "jsonb; NOT NULL"
        jsonb directed_edges "jsonb; NOT NULL"
        geometry geometry "geometry(LineString,4326); NOT NULL"
    }

    osm_road_nodes {
        text snapshot_id PK, FK "text; NOT NULL"
        bigint node_id PK "bigint; NOT NULL"
        geometry location "geometry(Point,4326); NOT NULL"
        integer street_count "integer"
    }

    traffic_integration_runs {
        text integration_id PK "text; NOT NULL"
        text osm_snapshot_id FK "text; NOT NULL"
        timestamp_with_time_zone built_at "timestamp with time zone; NOT NULL"
        text method "text; NOT NULL"
        text source_geometry_sha256 "text; NOT NULL"
        jsonb audit "jsonb; NOT NULL"
    }

    traffic_source_links {
        text integration_id PK, FK "text; NOT NULL"
        text query_point_id PK, FK "text; NOT NULL"
        text tomtom_segment_key "text; NOT NULL"
        text here_segment_key FK "text"
        text osm_snapshot_id FK "text; NOT NULL"
        text osm_edge_key FK "text"
        text status "text; NOT NULL"
        double_precision spatial_score "double precision"
        boolean direction_resolved "boolean; NOT NULL"
        jsonb metrics "jsonb; NOT NULL"
    }

    traffic_multisource_latest {
        text query_point_id "VIEW; text"
        text integration_id "VIEW; text"
        timestamp_with_time_zone mapping_available_at "VIEW; timestamp with time zone"
        text mapping_status "VIEW; text"
        double_precision spatial_score "VIEW; double precision"
        boolean direction_resolved "VIEW; boolean"
        jsonb metrics "VIEW; jsonb"
        text osm_snapshot_id "VIEW; text"
        text osm_edge_key "VIEW; text"
        timestamp_with_time_zone osm_available_at "VIEW; timestamp with time zone"
        jsonb osm_tags "VIEW; jsonb"
        text mapped_tomtom_segment_key "VIEW; text"
        text current_tomtom_segment_key "VIEW; text"
        bigint tomtom_observation_id "VIEW; bigint"
        timestamp_with_time_zone tomtom_collected_at "VIEW; timestamp with time zone"
        double_precision tomtom_speed_kmh "VIEW; double precision"
        double_precision tomtom_confidence "VIEW; double precision"
        text here_segment_key "VIEW; text"
        bigint here_observation_id "VIEW; bigint"
        timestamp_with_time_zone here_collected_at "VIEW; timestamp with time zone"
        timestamp_with_time_zone here_source_updated_at "VIEW; timestamp with time zone"
        double_precision here_speed_kmh "VIEW; double precision"
        double_precision here_confidence "VIEW; double precision"
        text here_data_basis "VIEW; text"
        numeric here_availability_lag_s "VIEW; numeric"
        numeric here_source_age_s "VIEW; numeric"
        boolean here_feature_eligible "VIEW; boolean"
        text integration_readiness "VIEW; text"
    }

    tomtom_osm_match_runs {
        text run_id PK "text; NOT NULL"
        text osm_snapshot_id FK "text; NOT NULL"
        timestamp_with_time_zone built_at "timestamp with time zone; NOT NULL"
        timestamp_with_time_zone imported_at "timestamp with time zone; NOT NULL"
        timestamp_with_time_zone source_exported_at "timestamp with time zone; NOT NULL"
        text source_sha256 "text; NOT NULL"
        jsonb policy "jsonb; NOT NULL"
        jsonb summary "jsonb; NOT NULL"
    }

    tomtom_osm_matches {
        text run_id PK, FK "text; NOT NULL"
        text query_point_id PK, FK "text; NOT NULL"
        text osm_snapshot_id FK "text; NOT NULL"
        bigint tomtom_segment_id FK "bigint"
        text tomtom_segment_key "text"
        bigint source_observation_id FK "bigint"
        timestamp_with_time_zone source_collected_at "timestamp with time zone"
        text status "text; NOT NULL"
        text geometry_status "text; NOT NULL"
        text direction_status "text; NOT NULL"
        boolean osm_forward_allowed "boolean; NOT NULL"
        boolean osm_reverse_allowed "boolean; NOT NULL"
        double_precision score "double precision"
        jsonb metrics "jsonb; NOT NULL"
        jsonb alternatives "jsonb; NOT NULL"
    }

    tomtom_osm_match_edges {
        text run_id PK, FK "text; NOT NULL"
        text query_point_id PK, FK "text; NOT NULL"
        text osm_snapshot_id FK "text; NOT NULL"
        text osm_edge_key PK, FK "text; NOT NULL"
        integer sequence "integer; NOT NULL"
        bigint from_node_id FK "bigint"
        bigint to_node_id FK "bigint"
        boolean geometry_forward "boolean"
        boolean forward_allowed "boolean; NOT NULL"
        boolean reverse_allowed "boolean; NOT NULL"
        double_precision covered_tomtom_m "double precision; NOT NULL"
        double_precision reference_weight "double precision; NOT NULL"
    }

    tomtom_osm_match_reviews {
        bigint review_id PK "bigint; NOT NULL"
        text run_id FK "text; NOT NULL"
        text query_point_id FK "text; NOT NULL"
        text decision "text; NOT NULL"
        text travel_direction "text; NOT NULL"
        text reviewer "text; NOT NULL"
        text evidence "text; NOT NULL"
        timestamp_with_time_zone reviewed_at "timestamp with time zone; NOT NULL"
    }

    tomtom_osm_latest {
        text run_id "VIEW; text"
        timestamp_with_time_zone mapping_available_at "VIEW; timestamp with time zone"
        text osm_snapshot_id "VIEW; text"
        timestamp_with_time_zone osm_available_at "VIEW; timestamp with time zone"
        text query_point_id "VIEW; text"
        bigint mapped_segment_id "VIEW; bigint"
        text mapped_segment_key "VIEW; text"
        text automatic_status "VIEW; text"
        text geometry_status "VIEW; text"
        double_precision score "VIEW; double precision"
        jsonb metrics "VIEW; jsonb"
        jsonb alternatives "VIEW; jsonb"
        boolean osm_forward_allowed "VIEW; boolean"
        boolean osm_reverse_allowed "VIEW; boolean"
        bigint current_observation_id "VIEW; bigint"
        bigint current_segment_id "VIEW; bigint"
        text current_segment_key "VIEW; text"
        timestamp_with_time_zone tomtom_collected_at "VIEW; timestamp with time zone"
        double_precision tomtom_speed_kmh "VIEW; double precision"
        double_precision tomtom_confidence "VIEW; double precision"
        bigint review_id "VIEW; bigint"
        text decision "VIEW; text"
        text travel_direction "VIEW; text"
        text reviewer "VIEW; text"
        text evidence "VIEW; text"
        timestamp_with_time_zone reviewed_at "VIEW; timestamp with time zone"
        integer edge_count "VIEW; integer"
        jsonb edges "VIEW; jsonb"
        boolean review_valid "VIEW; boolean"
        text status "VIEW; text"
        text direction_status "VIEW; text"
        boolean eligible_for_training "VIEW; boolean"
    }

    weather_cells {
        text cell_id PK "text; NOT NULL"
        geometry location "geometry(Point,4326); NOT NULL"
        double_precision cell_size_degrees "double precision; NOT NULL"
        timestamp_with_time_zone created_at "timestamp with time zone; NOT NULL"
    }

    weather_point_assignments {
        text config_version PK "text; NOT NULL"
        text query_point_id PK, FK "text; NOT NULL"
        text cell_id FK "text; NOT NULL"
        timestamp_with_time_zone available_at "timestamp with time zone; NOT NULL"
    }

    weather_ingestion_runs {
        uuid run_id PK "uuid; NOT NULL"
        text cell_id FK "text; NOT NULL"
        timestamp_with_time_zone slot_start "timestamp with time zone; NOT NULL"
        timestamp_with_time_zone collected_at "timestamp with time zone; NOT NULL"
        integer http_status "integer"
        text status "text; NOT NULL"
        text error_type "text"
        text payload_sha256 "text"
        jsonb raw_payload "jsonb"
    }

    weather_observations {
        bigint observation_id PK "bigint; NOT NULL"
        uuid run_id FK "uuid; NOT NULL"
        text cell_id FK "text; NOT NULL"
        timestamp_with_time_zone observed_at "timestamp with time zone; NOT NULL"
        timestamp_with_time_zone collected_at "timestamp with time zone; NOT NULL"
        integer interval_seconds "integer; NOT NULL"
        double_precision temperature_c "double precision"
        double_precision relative_humidity_pct "double precision"
        double_precision precipitation_mm "double precision"
        double_precision rain_mm "double precision"
        double_precision wind_speed_kmh "double precision"
        integer weather_code "integer"
        double_precision model_latitude "double precision; NOT NULL"
        double_precision model_longitude "double precision; NOT NULL"
        text payload_sha256 "text; NOT NULL"
    }

    traffic_weather_latest {
        text query_point_id "VIEW; text"
        bigint tomtom_observation_id "VIEW; bigint"
        timestamp_with_time_zone tomtom_collected_at "VIEW; timestamp with time zone"
        double_precision tomtom_speed_kmh "VIEW; double precision"
        text config_version "VIEW; text"
        text cell_id "VIEW; text"
        timestamp_with_time_zone assignment_available_at "VIEW; timestamp with time zone"
        bigint weather_observation_id "VIEW; bigint"
        timestamp_with_time_zone weather_observed_at "VIEW; timestamp with time zone"
        timestamp_with_time_zone weather_collected_at "VIEW; timestamp with time zone"
        integer interval_seconds "VIEW; integer"
        double_precision temperature_c "VIEW; double precision"
        double_precision relative_humidity_pct "VIEW; double precision"
        double_precision precipitation_mm "VIEW; double precision"
        double_precision rain_mm "VIEW; double precision"
        double_precision wind_speed_kmh "VIEW; double precision"
        integer weather_code "VIEW; integer"
        numeric weather_age_s "VIEW; numeric"
        boolean weather_feature_eligible "VIEW; boolean"
    }

    sample_intersections ||--o| data_source_assignments : "intersection_id"
    here_ingestion_runs ||..o{ here_flow_observations : "run_id"
    here_flow_segments ||..o{ here_flow_observations : "segment_key"
    osm_road_snapshots ||--o{ osm_road_edges : "snapshot_id"
    osm_road_snapshots ||--o{ osm_road_nodes : "snapshot_id"
    sample_intersections |o..o{ provider_events : "intersection_id"
    sample_intersections ||..o{ sample_query_points : "intersection_id"
    osm_road_nodes |o..o{ tomtom_osm_match_edges : "osm_snapshot_id, from_node_id"
    osm_road_edges ||..o{ tomtom_osm_match_edges : "osm_snapshot_id, osm_edge_key"
    osm_road_nodes |o..o{ tomtom_osm_match_edges : "osm_snapshot_id, to_node_id"
    tomtom_osm_matches ||..o{ tomtom_osm_match_edges : "run_id, query_point_id, osm_snapshot_id"
    tomtom_osm_matches ||..o{ tomtom_osm_match_reviews : "run_id, query_point_id"
    osm_road_snapshots ||..o{ tomtom_osm_match_runs : "osm_snapshot_id"
    sample_query_points ||--o{ tomtom_osm_matches : "query_point_id"
    tomtom_osm_match_runs ||..o{ tomtom_osm_matches : "run_id, osm_snapshot_id"
    traffic_observations |o..o{ tomtom_osm_matches : "source_observation_id"
    road_segments |o..o{ tomtom_osm_matches : "tomtom_segment_id"
    osm_road_snapshots ||..o{ traffic_integration_runs : "osm_snapshot_id"
    sample_query_points ||..o{ traffic_observations : "query_point_id"
    road_segments ||..o{ traffic_observations : "segment_id"
    here_flow_segments |o..o{ traffic_source_links : "here_segment_key"
    traffic_integration_runs ||--o{ traffic_source_links : "integration_id"
    osm_road_edges |o..o{ traffic_source_links : "osm_snapshot_id, osm_edge_key"
    sample_query_points ||--o{ traffic_source_links : "query_point_id"
    weather_cells ||..o{ weather_ingestion_runs : "cell_id"
    weather_ingestion_runs ||..o{ weather_observations : "run_id, cell_id"
    weather_cells ||..o{ weather_point_assignments : "cell_id"
    sample_query_points ||--o{ weather_point_assignments : "query_point_id"
```

Luồng đọc của view:

```mermaid
flowchart LR
    traffic_source_links --> traffic_multisource_latest
    traffic_observations --> traffic_multisource_latest
    here_flow_observations --> traffic_multisource_latest
    osm_road_edges --> traffic_multisource_latest
    tomtom_osm_matches --> tomtom_osm_latest
    tomtom_osm_match_edges --> tomtom_osm_latest
    tomtom_osm_match_reviews --> tomtom_osm_latest
    traffic_observations --> tomtom_osm_latest
    weather_observations --> traffic_weather_latest
    weather_point_assignments --> traffic_weather_latest
    traffic_observations --> traffic_weather_latest
```

Sơ đồ không thay thế DDL về DEFAULT, CHECK, UNIQUE và index. Định nghĩa đầy đủ trong `database/init/001_schema.sql` đến `006_open_meteo.sql`. Web tab Database lấy schema trực tiếp và xem tối đa 10 dòng mỗi bảng. Các view latest phục vụ trạng thái hiện tại; exporter train lịch sử phải join as-of tại từng mốc, không áp ngược review hoặc thời tiết hiện tại về quá khứ.
