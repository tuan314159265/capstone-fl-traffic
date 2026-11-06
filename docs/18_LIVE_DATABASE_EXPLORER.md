# Xem database trực tiếp

Web AWS: https://3.107.21.103 → đăng nhập → **Database**.

Sơ đồ đọc metadata PostgreSQL thật, hiện gồm 14 bảng và 1 view sau khi thêm `osm_road_nodes`. Bấm vào bảng hoặc chọn trong dropdown để xem kiểu cột, nullable, PK/FK, tổng số dòng và tối đa 10 dòng. Quan sát sắp xếp theo thời gian thu giảm dần cùng khóa phân định; bảng danh mục sắp xếp theo khóa hiển thị ở `ORDER BY`. Không dùng một “top 10” ngẫu nhiên.

## Lưu dữ liệu thế nào?

| Lớp | Quan hệ | Nội dung |
| --- | --- | --- |
| Điểm | `sample_intersections`, `sample_query_points`, `data_source_assignments` | Tên, tọa độ PostGIS, điểm truy vấn và phân công nguồn |
| TomTom | `road_segments`, `traffic_observations` | Hình học đoạn đường; từng lần lấy tốc độ, tốc độ thông thoáng, thời gian đi, confidence, thời gian thu và JSON gốc |
| HERE | `here_ingestion_runs`, `here_flow_segments`, `here_flow_observations` | Lần thu và JSON gốc, hình học đoạn đường, tốc độ, confidence, data basis, jam factor; giữ riêng HERE/TomTom |
| OSM | `osm_road_snapshots`, `osm_road_edges` | Phiên bản bản đồ, thời điểm fetch, hình học và tags như tên đường/oneway/highway |
| Ghép | `traffic_integration_runs`, `traffic_source_links` | Phiên bản matcher, ánh xạ query point sang HERE/OSM, trạng thái và score |
| Đọc kết quả ghép | `traffic_multisource_latest` | View động cho 45 điểm đang hoạt động; giữ tốc độ hai nguồn riêng, cờ đủ điều kiện ghép và tuổi dữ liệu |
| Dự phòng | `provider_events` | Cấu trúc cho sự kiện Waze; hiện chưa có bản ghi/nguồn Waze hoạt động |

DB có thêm điểm lịch sử nên tổng số dòng danh mục không bằng số điểm đang thu. `traffic_multisource_latest` vẫn giữ điểm ngoài phạm vi HERE hoặc chưa khớp với `here_feature_eligible=false`; 45 dòng không có nghĩa là 45 điểm đều ghép được HERE.

View không lưu một dataset huấn luyện mới và không tự thay đổi benchmark. Nó chọn ánh xạ mới nhất, lấy TomTom làm mốc, chỉ dùng HERE có sẵn trước mốc đó theo các gate trong migration 003. Chi tiết ở [17](17_OSM_HERE_TOMTOM.md).

## Lệnh từ laptop

AWS CLI dùng cấu hình và quyền SSM hiện tại; không cần SSH, Session Manager plugin hoặc mở cổng PostgreSQL.

```bash
cd /home/tuan/Documents/School/261/DACN/capstone-fl-traffic
.venv/bin/python infra/aws/inspect_database_ssm.py --schema
.venv/bin/python infra/aws/inspect_database_ssm.py --table traffic_observations
.venv/bin/python infra/aws/inspect_database_ssm.py --table here_flow_observations
.venv/bin/python infra/aws/inspect_database_ssm.py --table traffic_multisource_latest
```

Script chỉ gọi các endpoint nội bộ đã giới hạn bảng/top 10. Payload được gzip/base64 để không bị giới hạn stdout của SSM cắt giữa JSON; không đưa DSN, key hoặc cookie vào command.

## SQL trên EC2

```bash
sudo docker exec -it capstone-traffic-db psql -U traffic_dashboard -d capstone_traffic
```

Trong `psql`:

```sql
\dt
\dv
\d+ traffic_observations
SELECT query_point_id, collected_at, current_speed_kmh, confidence
FROM traffic_observations
ORDER BY collected_at DESC, observation_id DESC LIMIT 10;

SELECT query_point_id, mapping_status,
       tomtom_speed_kmh, here_speed_kmh,
       osm_tags->>'name' AS osm_road, here_feature_eligible
FROM traffic_multisource_latest
ORDER BY tomtom_collected_at DESC NULLS LAST, query_point_id DESC LIMIT 10;
\q
```

## Vận hành

`dashboard/database_browser.py` chạy trong `dashboard_sync:8081`, không publish host port. Mỗi request mở transaction chỉ đọc, timeout truy vấn 5 giây, tối đa 3 truy vấn đồng thời; whitelist 15 quan hệ, `Identifier` để trích dẫn tên, `LIMIT 10` cố định, không nhận SQL từ browser. Role `traffic_dashboard` chỉ có SELECT trên allowlist; quyền bổ sung ở `database/maintenance/004_dashboard_browser_grants.sql`.

`web_auth` bảo vệ `/api/database/schema` và `/api/database/table` bằng cookie đăng nhập hiện tại rồi proxy đến service nội bộ. Nó không nhận DB password. Không đăng nhập trả 401; bảng ngoài allowlist hoặc tùy chọn truy vấn lạ trả 400.

Top 10 tự đọc lại mỗi 30 giây khi mở tab; schema đọc lúc mở tab/làm mới. Tổng số dòng là COUNT thật tại request đó, không phải ước lượng. JSON/text trên 1.200 byte được rút gọn và có cờ `truncated`; geometry trả type/SRID/số điểm/bounds thay vì chuỗi WKB. `provider_config` được ẩn trên trình duyệt/CLI. Giới hạn này chỉ áp dụng preview; dữ liệu gốc vẫn đầy đủ trong PostgreSQL.

Build/deploy:

```bash
cd /home/tuan/Documents/School/261/DACN/traffic-observatory-site
node_modules/.bin/vite build --config vite.aws.config.ts
cd ../capstone-fl-traffic
.venv/bin/python infra/aws/deploy_database_browser_ssm.py
```

Deploy ghi backup, giữ auth config, chỉ rebuild bridge/auth, không đổi watcher, timer hoặc quota. Assets có hash cũ được giữ cho client đang mở trang. Receipt kiểm chứng nằm ở `infra/aws/.state/database-browser-deployment.json`; screenshot QA trong `.state/database-browser/`. Không commit `.state`.
