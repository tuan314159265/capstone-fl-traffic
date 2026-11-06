# Schema PostgreSQL/PostGIS hiện tại

Đối chiếu database AWS lúc `2026-11-05T13:37:54.702759+00:00`: **14 bảng, 1 view, 14 ràng buộc FK**. HERE đã dừng thu, các bảng lịch sử vẫn được giữ.

Các cột PK trong cùng bảng tạo khóa chính ghép. `PK, FK` là cột vừa thuộc PK vừa thuộc FK. Nhãn FK hai cột của `traffic_source_links` trỏ đến cặp khóa trong `osm_road_edges`; không phải hai FK độc lập. `tomtom_segment_key` trong bảng links là tham chiếu logic, chưa có SQL FK. `osm_road_edges.directed_edges` lưu danh sách u/v/k bằng JSONB, chưa có SQL FK nối từng u/v đến `osm_road_nodes`.

Đường liền là quan hệ định danh; đường chấm là quan hệ không định danh theo cú pháp Mermaid ER. Cả hai đều biểu diễn FK thực trong sơ đồ này. View không có PK/FK vật lý, nên được vẽ riêng một entity; sơ đồ phía dưới thể hiện các nguồn view đọc.

```mermaid
erDiagram
    direction LR

    sample_intersections {
        text intersection_id PK "NOT NULL"
        text name "NOT NULL"
        text city "NOT NULL"
        char country_code "NOT NULL"
        text assigned_provider "NOT NULL"
        geometry location "geometry(Point,4326); NOT NULL"
        timestamptz created_at "NOT NULL"
    }

    sample_query_points {
        text query_point_id PK "NOT NULL"
        text intersection_id FK "NOT NULL"
        text approach_label "NOT NULL"
        geometry location "geometry(Point,4326); NOT NULL"
        timestamptz created_at "NOT NULL"
    }

    data_source_assignments {
        text intersection_id PK, FK "NOT NULL"
        text provider "NOT NULL"
        text acquisition_mode "NOT NULL"
        text access_status "NOT NULL"
        jsonb provider_config "NOT NULL"
        timestamptz updated_at "NOT NULL"
    }

    road_segments {
        bigint segment_id PK "NOT NULL"
        text provider "NOT NULL"
        text segment_key "NOT NULL"
        text functional_road_class
        geometry geometry "geometry(LineString,4326); NOT NULL"
        timestamptz first_seen_at "NOT NULL"
        timestamptz last_seen_at "NOT NULL"
    }

    traffic_observations {
        bigint observation_id PK "NOT NULL"
        text query_point_id FK "NOT NULL"
        bigint segment_id FK "NOT NULL"
        text provider "NOT NULL"
        timestamptz source_updated_at
        timestamptz collected_at "NOT NULL"
        float8 current_speed_kmh
        float8 free_flow_speed_kmh
        float8 current_travel_time_s
        float8 free_flow_travel_time_s
        float8 confidence
        bool road_closed
        jsonb raw_response "NOT NULL"
    }

    provider_events {
        bigint event_id PK "NOT NULL"
        text intersection_id FK
        text provider "NOT NULL"
        text provider_event_id
        text event_type "NOT NULL"
        timestamptz observed_at
        timestamptz collected_at "NOT NULL"
        geometry geometry "geometry(Geometry,4326)"
        float8 speed_kmh
        float8 regular_speed_kmh
        float8 reliability
        float8 confidence
        jsonb raw_payload "NOT NULL"
    }

    here_ingestion_runs {
        uuid run_id PK "NOT NULL"
        text area_id "NOT NULL"
        timestamptz slot_start "NOT NULL"
        timestamptz collected_at "NOT NULL"
        timestamptz source_updated_at
        int http_status
        text status "NOT NULL"
        text payload_sha256
        jsonb raw_payload
        int inserted_records "NOT NULL"
        int duplicate_records "NOT NULL"
        int rejected_records "NOT NULL"
        text error_type
        text adapter_version "NOT NULL"
    }

    here_flow_segments {
        text segment_key PK "NOT NULL"
        text description
        float8 length_m
        geometry geometry "geometry(MultiLineString,4326); NOT NULL"
        timestamptz first_seen_at "NOT NULL"
        timestamptz last_seen_at "NOT NULL"
    }

    here_flow_observations {
        bigint observation_id PK "NOT NULL"
        uuid run_id FK "NOT NULL"
        text segment_key FK "NOT NULL"
        timestamptz source_updated_at "NOT NULL"
        timestamptz collected_at "NOT NULL"
        float8 current_speed_kmh
        float8 free_flow_speed_kmh
        float8 speed_uncapped_kmh
        float8 confidence
        text data_basis "NOT NULL"
        float8 jam_factor
        text traversability
        text item_sha256 "NOT NULL"
    }

    osm_road_snapshots {
        text snapshot_id PK "NOT NULL"
        timestamptz fetched_at "NOT NULL"
        timestamptz osm_base_at
        jsonb metadata "NOT NULL"
    }

    osm_road_edges {
        text snapshot_id PK, FK "NOT NULL"
        text edge_key PK "NOT NULL"
        jsonb tags "NOT NULL"
        jsonb directed_edges "NOT NULL"
        geometry geometry "geometry(LineString,4326); NOT NULL"
    }

    osm_road_nodes {
        text snapshot_id PK, FK "NOT NULL"
        bigint node_id PK "NOT NULL"
        geometry location "geometry(Point,4326); NOT NULL"
        int street_count
    }

    traffic_integration_runs {
        text integration_id PK "NOT NULL"
        text osm_snapshot_id FK "NOT NULL"
        timestamptz built_at "NOT NULL"
        text method "NOT NULL"
        text source_geometry_sha256 "NOT NULL"
        jsonb audit "NOT NULL"
    }

    traffic_source_links {
        text integration_id PK, FK "NOT NULL"
        text query_point_id PK, FK "NOT NULL"
        text tomtom_segment_key "NOT NULL; Logical reference - no SQL FK"
        text here_segment_key FK
        text osm_snapshot_id FK "NOT NULL"
        text osm_edge_key FK
        text status "NOT NULL"
        float8 spatial_score
        bool direction_resolved "NOT NULL"
        jsonb metrics "NOT NULL"
    }

    %% SQL VIEW: no physical PK or FK
    traffic_multisource_latest {
        text query_point_id "VIEW - no physical FK"
        text integration_id
        timestamptz mapping_available_at
        text mapping_status
        float8 spatial_score
        bool direction_resolved
        jsonb metrics
        text osm_snapshot_id
        text osm_edge_key
        timestamptz osm_available_at
        jsonb osm_tags
        text mapped_tomtom_segment_key
        text current_tomtom_segment_key
        bigint tomtom_observation_id
        timestamptz tomtom_collected_at
        float8 tomtom_speed_kmh
        float8 tomtom_confidence
        text here_segment_key
        bigint here_observation_id
        timestamptz here_collected_at
        timestamptz here_source_updated_at
        float8 here_speed_kmh
        float8 here_confidence
        text here_data_basis
        numeric here_availability_lag_s
        numeric here_source_age_s
        bool here_feature_eligible
        text integration_readiness
    }

    sample_intersections ||--o| data_source_assignments : "intersection_id"
    here_ingestion_runs ||..o{ here_flow_observations : "run_id"
    here_flow_segments ||..o{ here_flow_observations : "segment_key"
    osm_road_snapshots ||--o{ osm_road_edges : "snapshot_id"
    osm_road_snapshots ||--o{ osm_road_nodes : "snapshot_id"
    sample_intersections |o..o{ provider_events : "intersection_id"
    sample_intersections ||..o{ sample_query_points : "intersection_id"
    osm_road_snapshots ||..o{ traffic_integration_runs : "osm_snapshot_id"
    sample_query_points ||..o{ traffic_observations : "query_point_id"
    road_segments ||..o{ traffic_observations : "segment_id"
    here_flow_segments |o..o{ traffic_source_links : "here_segment_key"
    traffic_integration_runs ||--o{ traffic_source_links : "integration_id"
    osm_road_edges |o..o{ traffic_source_links : "osm_snapshot_id, osm_edge_key"
    sample_query_points ||--o{ traffic_source_links : "query_point_id"
```

Luồng đọc của view (không phải FK):

```mermaid
flowchart LR
    IR[traffic_integration_runs] --> V["traffic_multisource_latest · VIEW"]
    SL[traffic_source_links] --> V
    OS[osm_road_snapshots] --> V
    OE[osm_road_edges] --> V
    TT[traffic_observations] --> V
    RS[road_segments] --> V
    HF[here_flow_observations] --> V
```

Sơ đồ thể hiện cột, PK/FK và NOT NULL; không thay thế SQL DDL về DEFAULT, CHECK, UNIQUE ghép hoặc index. Các migration tại `database/init/001_schema.sql` đến `004_osm_reference_nodes.sql` là định nghĩa đầy đủ.
