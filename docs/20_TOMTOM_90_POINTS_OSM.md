# 90 điểm TomTom và topology OSM — 05/11/2026

Đã triển khai trên https://3.107.21.103, dùng đăng nhập hiện có. Kiểm chứng snapshot lúc `2026-11-05T11:44:52Z` / **18:44:52 Việt Nam**:

- 90 điểm đang hoạt động, 91 điểm có lịch sử gồm một điểm cũ.
- 82 segment key hiện tại: 37 từ nhóm cũ và 45 key mới, overlap bằng 0 tại lần kiểm tra.
- Ba nhóm mới đều thu 15/15 điểm ở lượt đầu, không có lỗi.
- HERE vẫn inactive, timer disabled và marker dừng được giữ nguyên.

## Ba tài khoản mới

| Nhóm | Biến credential | Point IDs | Probe | Counter sau lượt đầu |
| --- | --- | --- | ---: | ---: |
| D / `extra_1` | `API_TOMTOM_2` | `te1_01`–`te1_15` | 40 | 55 |
| E / `extra_2` | `API_TOMTOM_TRAFFIC_2` | `te2_01`–`te2_15` | 50 | 65 |
| F / `extra_3` | `API_TOMTOM_TRAFFIC_FLOW_2` | `te3_01`–`te3_15` | 54 | 69 |

Counter gồm probe và 15 lượt thu đầu; không phải tổng usage được xác nhận từ trang Billing. Trần cục bộ 18.000 attempted requests/tháng UTC cho mỗi nhóm, chu kỳ 15 phút. Key cố định với nhóm, không failover khi nhóm hết quota. Giữ guard 401/403/429 và các bộ đếm nhóm cũ; ba key được chuyển qua RSA-OAEP ciphertext, không đưa vào SSM log hoặc frontend.

Tọa độ mới được đặt lên geometry TomTom trả về và gọi lại để kiểm tra. Chỉ nhận confidence >=0,7, khoảng cách tới geometry sau recheck <=25 m và segment key chưa gặp trong DB/các nhóm mới. Đây là kiểm tra coverage và dedup theo geometry hash, không phải chứng minh 45 đoạn vật lý độc lập tuyệt đối. Tên điểm là mã cohort, không giả làm tên đường đã khảo sát.

13 điểm nhận từ ứng viên trung điểm OSM; 32 điểm được chọn từ lưới TP.HCM rồi đưa về đoạn đường có coverage và recheck. Bản kế hoạch offline ban đầu giữ làm provenance, không dùng trực tiếp để thu. Các file chính thức là `data/sample_tomtom_extra_1_15.json`, `extra_2_15.json`, `extra_3_15.json`.

## OSM trong DB và trên web

- Thêm bảng `osm_road_nodes`: khóa `(snapshot_id,node_id)`, Point EPSG:4326, street_count nếu nguồn có. Import đúng 240 node ID/tọa độ từ graph OSM đã lưu.
- Giữ 360 cạnh hình học, tương ứng graph gốc 462 cạnh có hướng. Snapshot bản đồ lấy ngày 02/11; không đổi ngày fetch thành ngày triển khai.
- API riêng `/api/osm` đọc PostGIS bằng role SELECT, được bảo vệ bởi đăng nhập, không gọi Overpass/HERE/TomTom. Payload giới hạn 5.000 cạnh/nút, có cờ truncated.
- Map có toggle **Đường OSM**, **Nút OSM**, nút **Xem vùng OSM**. Nút bản đồ có tooltip ID; các điểm đo mới có viền xanh.
- Graph FL vẽ 82 node dữ liệu sau gộp, tô viền xanh cho 45 node nhóm D/E/F. Bên dưới là **Topology OpenStreetMap** riêng, có 240 nút/360 cạnh, chọn nút để tô đường nối, kéo nền và zoom.
- Sidebar hiển thị đường OSM gần nhất trong 30 m, tên/loại/oneway/khoảng cách. 27 điểm trong DB có ứng viên gần như vậy ở lần kiểm tra; đây chỉ là proximity reference, chưa xác minh cùng hướng/đoạn TomTom và chưa dùng làm feature train.
- Dữ liệu OSM hiện chỉ phủ vùng Bến Thành đã cache. Điểm ngoài vùng vẫn xuất hiện và ghi rõ chưa có tham chiếu; không nội suy bản đồ cho toàn TP.HCM.
- Node OSM là topology, không tự biến thành client FL hoặc chuỗi tốc độ.

Database Explorer đã nhận bảng mới: 14 bảng và 1 view; click `osm_road_nodes` xem top 10/240. `traffic_source_links` và `traffic_multisource_latest` vẫn là phiên bản tích hợp cũ cho 45 điểm trước đó. Không tự kéo HERE trở lại chỉ để ghép 45 điểm mới.

## Huấn luyện

Chưa chạy lại benchmark trong đợt mở rộng. Các node mới đang tích lũy lịch sử; trạng thái ít mẫu và chưa tham gia run cũ là bình thường. OSM mới phục vụ tham chiếu/kiểm tra, chưa đưa vào model input. Không coi 90 điểm truy vấn là 90 client đủ điều kiện train.

## Kiểm chứng

- SQL/API thực: 90 điểm, 45 key mới, overlap=0; 240 nút OSM, 360 cạnh; route yêu cầu đăng nhập; bảng node trả đúng 10/240.
- Firefox: vẽ đủ 45 graph node mới, tổng 82 node đã gộp; lọc từng nhóm 15 điểm; chọn nút FL/OSM bằng bàn phím; bật lớp OSM trên map; DB preview hoạt động.
- Màn hình 390 px không tràn ngang cả trang. Không có lỗi JavaScript hoặc HTTP lỗi từ tile server trong lượt QA.
- Frontend build/TypeScript đạt; kiểm thử auth/budget/HERE/spatial đạt. Không đổi lịch train, deadline hoặc kích hoạt HERE.

Artifacts riêng tư cục bộ: `.state/extra-groups-preparation.json`, `.state/extra-groups-deployment.json`, `.state/extra_*-probe-receipt.json`, `.state/expansion-ui/verification.json` và screenshots. Không commit `.state` hoặc `.env`.

## Chạy lại và xem dữ liệu

```bash
cd /home/tuan/Documents/School/261/DACN/capstone-fl-traffic
# Các receipt được giữ; không đổi key/reset receipt khi chạy lại.
.venv/bin/python data/scripts/prepare_tomtom_extra_groups.py
# Build frontend trước nếu đã sửa giao diện.
.venv/bin/python infra/aws/deploy_extra_groups_ssm.py
.venv/bin/python infra/aws/inspect_database_ssm.py --table osm_road_nodes
```

Script deploy cộng receipt idempotent, bảo toàn counter cũ và kiểm tra HERE vẫn bị khóa dừng. Main deploy và packaging benchmark đã đọc thêm point files từ cấu hình nhóm để không bỏ sót D/E/F ở lần cập nhật sau.
