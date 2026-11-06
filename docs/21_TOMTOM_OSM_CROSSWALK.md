# Ánh xạ TomTom–OSM có phiên bản — 06/11/2026

Đã triển khai trên AWS và dashboard hiện có. Đây là bước kiểm tra tính nhất quán vị trí/đoạn đường, chưa thêm OSM vào input của GRU và chưa chạy lại benchmark.

## Nguồn và kết quả thật

Đóng băng geometry mới nhất của 90 điểm TomTom, 82 segment key; dùng đúng snapshot OSM lấy ngày 02/11 với 240 nút, 360 hình học cạnh và thông tin 462 cạnh có hướng. Không gọi thêm TomTom/HERE khi tạo crosswalk. Bản nguồn, hash, policy và thời điểm export/build/import được giữ trong `data/raw/tomtom_osm/20261106_v1/` và DB.

| Trạng thái tự động | Điểm | Ý nghĩa |
|---|---:|---|
| `outside_osm_scope` | 67 | Ngoài phạm vi bản đồ đã cache |
| `partial_coverage` | 19 | Có cạnh tham chiếu nhưng chỉ phủ một phần toàn đoạn TomTom |
| `geometry_mismatch` | 3 | Không đạt bộ điều kiện hình học |
| `review_direction` | 1 | Đạt hình học, chưa có bằng chứng hướng TomTom |

Có 335 dòng cạnh ứng viên, 20 điểm có nhiều cạnh. Đây không phải 335 đoạn đã ghép đúng. Chưa có review xác nhận và chưa có ánh xạ đủ điều kiện train. Bản đồ OSM cũ chỉ bao quanh Bến Thành trong khi nhiều đoạn TomTom dài hơn hoặc ở ngoài vùng; cần mở rộng OSM theo geometry thực trước khi kỳ vọng tăng độ phủ.

## Kiểm tra hình học và hướng

`src/data/tomtom_osm.py` chiếu tọa độ sang EPSG:32648 để tính mét. Tìm cạnh trong 30 m; đánh giá độ phủ toàn đoạn với buffer 20 m, coverage tối thiểu 90%, khoảng cách trung bình tối đa 15 m, cực đại 30 m, khoảng thiếu liên tục tối đa 10 m, lệch trục P90 tối đa 25°. Chuỗi phải kết nối qua node ID gốc; nhánh, vòng, đường song song và thiếu provenance cần rà soát. Không nối những đoạn chỉ gần nhau nhưng không có liên kết topology.

Một đoạn TomTom có thể tham chiếu nhiều cạnh OSM. Lưu sequence, node đầu/cuối, orientation hình học và khả năng đi thuận/ngược theo OSM. Trọng số chiều dài chỉ dùng mô tả geometry; không chia tốc độ TomTom thành nhãn tốc độ giả cho từng cạnh.

Geometry OSM lưu trước đây đã chuẩn hóa thứ tự tọa độ. Thuật toán dùng node u/v gốc để phục hồi orientation. Hướng trục tương đồng, thứ tự tọa độ và `oneway` của OSM không tự chứng minh hướng giao thông TomTom. Các request Flow hiện tại chưa có bằng chứng OpenLR; tất cả hướng tự động giữ `unverified`. Điểm số là heuristic, không phải xác suất đã hiệu chuẩn.

## Lưu và sử dụng

- `tomtom_osm_match_runs`: phiên bản, snapshot OSM, hash nguồn, policy, kết quả tổng hợp.
- `tomtom_osm_matches`: mỗi điểm/phiên bản, segment/observation TomTom, trạng thái và metrics.
- `tomtom_osm_match_edges`: một–nhiều cạnh, FK ghép đến đúng snapshot/cạnh/node.
- `tomtom_osm_match_reviews`: lịch sử quyết định và bằng chứng; script chỉ append.
- `tomtom_osm_latest`: view chọn phiên bản/review mới nhất, chặn khi geometry TomTom đã đổi.

Chỉ review có bằng chứng cho một cặp đã đạt hình học, không mơ hồ và hướng OSM cho phép mới có thể xác nhận. `eligible_for_training` còn yêu cầu dữ liệu TomTom đạt chất lượng và thời điểm snapshot/map import/review đều không sau mốc TomTom. View này phục vụ trạng thái mới nhất; exporter train lịch sử sau này phải thực hiện join as-of tại từng mốc, không lấy trạng thái hiện tại rồi áp ngược toàn bộ quá khứ.

Web hiển thị bảng trạng thái 90 điểm; chọn một dòng để xem chuỗi cạnh trên bản đồ và chi tiết độ phủ/hướng. Giữ riêng bảng ghép HERE cũ, không kích hoạt lại watcher HERE.

```bash
# Xem dữ liệu AWS; không phát sinh request nhà cung cấp
.venv/bin/python infra/aws/inspect_database_ssm.py --table tomtom_osm_latest
.venv/bin/python infra/aws/inspect_database_ssm.py --table tomtom_osm_match_edges

# Tạo phiên bản mới từ dữ liệu DB đã freeze
.venv/bin/python infra/aws/export_tomtom_osm_ssm.py --output data/raw/tomtom_osm/<version>
.venv/bin/python data/scripts/build_tomtom_osm_crosswalk.py --input data/raw/tomtom_osm/<version>

# Operator trong runtime có DATABASE_URL writer; cần bằng chứng thật, không dùng mẫu giả
python data/scripts/review_tomtom_osm.py --point '<point_id>' \
  --decision approved --direction forward --reviewer '<người kiểm tra>' \
  --evidence-file '<đường dẫn bằng chứng>'
```

Tám kiểm thử hình học bao gồm chuỗi nhiều cạnh, đường song song/cầu vượt, đường cắt ngang, gap, nhánh, hướng geometry, cạnh OSM dài hơn đoạn TomTom và thiếu node gốc. Import lại cùng file không nhân đôi bản ghi.

Nguồn: [TomTom Flow Segment Data](https://docs.tomtom.com/traffic-api/documentation/tomtom-maps/v1/traffic-flow/flow-segment-data), [OpenStreetMap attribution/ODbL](https://www.openstreetmap.org/copyright).
