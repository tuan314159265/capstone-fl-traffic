# Ghép OSM, HERE và TomTom — 04/11/2026

> **Cập nhật 05/11:** lớp ghép đã có trong DB, nhưng chưa xác nhận quyền dùng HERE cho ML/AI. Chưa đưa HERE vào train; xem [kiểm tra chính sách và giá HERE](19_HERE_POLICY_AND_ACCOUNT_BUDGETS.md).

## Watcher audit

Snapshot export lúc **14:13:26 UTC / 21:13 Việt Nam** ngày 04/11:

- 122/122 HERE ingestion runs succeeded, 35.556 observations, 0 rejected, 0 pending raw batches.
- 121 slot định kỳ đã đến hạn từ sau lượt chạy tay đầu tiên, không thiếu slot nào. Lượt đầu chạy tay được phân biệt để không gọi nó là một lần thu đúng lịch.
- 294 geometry keys tích lũy; batch mới nhất có 291 keys. 49 nhóm cùng geometry/time có nhiều payload, không mặc định là 49 nhóm có tốc độ xung đột.
- Độ trễ nguồn ở lượt cuối 113 giây, lớn nhất trong snapshot khoảng 121 giây.
- Budget 123/3.200 attempted requests tháng UTC, gồm probe trước watcher. HERE timer và TomTom timer active.

Artifacts tại `data/raw/multisource/20261104_integration/`, gồm frozen sources, OSM reference, geometry mapping, audit, CSV, hình PNG/SVG và deployment receipt. Export SSM kiểm tra SHA-256 sau khi ráp các chunk.

## Lớp OSM và spatial matching

Hai lần thử tải mới qua Overpass bị timeout. Đã replay **snapshot OSM thật ngày 02/11** trong bbox 106.692–106.704 E, 10.768–10.778 N, giữ ngày fetch/base timestamp; không gán ngày build mới thành ngày bản đồ được lấy.

Reference drive graph sau lọc có 240 node, 462 cạnh có hướng và 360 cạnh hình học vật lý. Gộp bản sao ngược chiều của đường hai chiều bằng geometry/way ID/grade metadata; giữ node endpoints và tag gốc. Các đường chồng hình học khác way/layer được giữ riêng. License ODbL, attribution © OpenStreetMap contributors.

Matcher dùng EPSG:32648 theo mét. Với mỗi query point trong vùng HERE Bến Thành 1 km:

1. Xét OSM road gần điểm không quá 25 m, lấy patch địa phương tối đa 60 m; loại cạnh quá ngắn.
2. HERE/TomTom cần phủ ít nhất 80% patch trong buffer 20 m có đầu phẳng, mean distance <=20 m, max sample distance <=30 m, trục lệch <=25°.
3. Gộp các HERE link nối thật với nhau trước so khớp; không nối qua gap.
4. Các phương án khác còn hợp lệ được so margin; chênh score <0,08 là ambiguous. Đây là score heuristic, không phải xác suất đúng đã hiệu chuẩn.
5. Chỉ tự cho phép ghép theo chính sách v1 khi OSM là đường một chiều và còn đúng một cạnh có hướng; road hai chiều cần xác minh hướng. Thứ tự tọa độ của provider không tự được coi là bằng chứng hướng xe chạy.

Kết quả trên 45 điểm đang hoạt động:

| Trạng thái | Điểm |
| --- | ---: |
| matched_oneway — đạt gate v1 | 2 |
| ambiguous — nhiều phương án gần nhau | 3 |
| tomtom_geometry_mismatch | 1 |
| here_unmatched | 7 |
| osm_unmatched trong phạm vi | 2 |
| outside_here_scope | 30 |

Hai điểm qua gate: **BT05 / Nam Kỳ Khởi Nghĩa**, **BT11 / Trần Hưng Đạo**. Đây là kết quả tự động theo tiêu chí v1, chưa phải phép đo accuracy map-matching đối với ground truth đã khảo sát.

BT07 có điểm truy vấn gần đường HERE/OSM nhưng TomTom geometry khác hướng và cách patch khoảng 105 m trung bình. Giữ trạng thái cần xem lại; chưa di chuyển điểm thu đang chạy hoặc đổi nhãn chuỗi cũ. TomTom ghi rõ geometry Flow Segment có thể bị dịch để hiển thị theo zoom; cần kiểm tra đoạn mục tiêu/provider reference trước khi kết luận nguyên nhân cụ thể: https://docs.tomtom.com/traffic-api/documentation/tomtom-maps/v1/traffic-flow/flow-segment-data

## Đã lưu PostGIS và view dữ liệu ghép

Migration `003_multisource_osm.sql` thêm `osm_road_snapshots`, `osm_road_edges`, `traffic_integration_runs`, `traffic_source_links` và view **`traffic_multisource_latest`**. Import transaction theo manifest, chạy lại cùng artifact không nhân bản links. Đã kiểm tra trên EC2: 45 links, 2 matched, 2 `here_feature_eligible`, 0 future joins, hai watcher tiếp tục active.

View có đúng một dòng cho mỗi điểm TomTom trong crosswalk, giữ speed/confidence riêng từng provider và OSM tags. Feature HERE được chọn theo **collected_at <= TomTom anchor**, source_updated_at <= anchor, tuổi không quá 20 phút, data_basis real_time, speed có giá trị và không có tốc độ xung đột cùng geometry/time. Cờ eligible còn kiểm tra status matching, TomTom confidence, geometry chưa đổi, thời điểm mapping/OSM đã có trước anchor. Các dòng chưa đạt điều kiện vẫn có lý do tại `integration_readiness`.

Ví dụ tại TomTom anchor 14:30 UTC trước khi đổi pha lịch:

| Điểm | TomTom km/h | HERE km/h | HERE thu trước anchor |
| --- | ---: | ---: | ---: |
| BT05 | 18 | 13 | 894 giây |
| BT11 | 17 | 24 | 895 giây |

Đây là ví dụ feature as-of từ mẫu trước, không phải so sánh hai nguồn đo đồng thời hoặc chứng minh nguồn nào chính xác hơn. TomTom giữ vai trò nhãn tốc độ; không lấy trung bình hai provider để tự tạo ground truth.

```sql
SELECT query_point_id, mapping_status, integration_readiness,
       osm_tags->>'name' AS road_name,
       tomtom_speed_kmh, here_speed_kmh, here_availability_lag_s,
       here_feature_eligible
FROM traffic_multisource_latest
ORDER BY query_point_id;
```

## Điều phối thời gian

HERE và TomTom trước đây cùng chạy ở phút 00/15/30/45. HERE thường hoàn thành sau TomTom vài giây, nên causal join phải lùi về mẫu trước gần 15 phút.

Đã đổi **HERE sang phút 13/28/43/58**, trước lượt TomTom tiếp theo hai phút, vẫn 96 lượt/ngày và cap 3.200/tháng. `slot_start` tiếp tục là bucket lúc fetch; mọi join sử dụng timestamp thực tế. Receipt chống gọi lại cùng bucket vẫn giữ, nên lượt đầu khi chuyển pha có thể bị skip nếu bucket đó đã được thu. Các bucket sau chạy pha mới. Không kéo dài hạn 23/11 hoặc đổi lịch TomTom.

Lịch được parse bằng systemd-analyze và xác nhận timer active trên EC2; SSM phase change `8dec07ee-892a-48ab-9561-244b4c36722b`. Việc giảm lag cần được kiểm tra tiếp trên các lượt sau chuyển pha, không coi ví dụ 894 giây ở trên là đã giảm.

## Cách tái tạo

```bash
# Read-only snapshot from EC2
python infra/aws/export_multisource.py --output data/raw/multisource/RUN

# Fresh OSM reference; if provider times out, explicitly replay archived JSON/bbox
.venv/bin/python data/scripts/build_osm_reference.py --output data/raw/multisource/RUN

python infra/aws/export_multisource.py --output data/raw/multisource/RUN --refresh-live-keys
.venv/bin/python data/scripts/match_sources_osm.py --input data/raw/multisource/RUN
python infra/aws/deploy_multisource_ssm.py --input data/raw/multisource/RUN
python experiments/plot_multisource.py --input data/raw/multisource/RUN
```

5 unit tests của spatial gate pass: crossing, parallel, short overlap/end caps, direction ambiguity, connected/disconnected links. Live integration kiểm tra reimport idempotency và không join dữ liệu HERE từ tương lai. Crosswalk có version, chưa tự thay feature schema hoặc train lại benchmark. Khi geometry nguồn hoặc road reference thay đổi, cần build crosswalk mới; view chặn các TomTom geometry không còn khớp phiên bản mapping.

