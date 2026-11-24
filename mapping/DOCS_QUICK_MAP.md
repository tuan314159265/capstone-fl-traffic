# BẢN ĐỒ TRA CỨU NHANH TÀI LIỆU DOCS (DOCS QUICK MAP)

> **Mã tài liệu**: `mapping/DOCS_QUICK_MAP.md`  
> **Mục đích**: Bảng tra cứu tóm tắt cô đọng 29 tài liệu kỹ thuật trong thư mục `docs/`. Giúp **Trọng** và **Tuấn** tra cứu nhanh chóng, nắm bắt chức năng, lệnh chạy và vai trò trong dự án mà không cần mở từng file lớn.

---

## Bảng Tra Cứu Toàn Bộ 29 Tài Liệu Kỹ Thuật

| Nhóm Chủ đề | Tên File Docs | Nội dung Tóm tắt 1 Dòng | Lệnh / Quy tắc Cần nhớ | Phụ trách Chính |
|:---|:---|:---|:---|:---:|
| **Quy chuẩn & Setup** | [`00_PROJECT_STRUCTURE.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/docs/00_PROJECT_STRUCTURE.md) | Cấu trúc phân mục dự án (`src/`, `data/`, `experiments/`, `docs/`) | Giữ code trong `src/`, không commit raw data | Chung |
| | [`01_NAMING_CONVENTION.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/docs/01_NAMING_CONVENTION.md) | Quy ước đặt tên snake_case, PascalCase, commit `[feat]`, branch `feat/<module>` | Luôn dùng branch `feat/<module>`, không commit key | Chung |
| | [`02_API_SPEC.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/docs/02_API_SPEC.md) | Đặc tả cấu trúc file YAML và giao thức Flower server | Cấu hình mạng FL qua file YAML | Chung |
| | [`USER_GUIDE.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/docs/USER_GUIDE.md) | Hướng dẫn 3 bước: Setup venv, chuẩn bị data, chạy experiment | `python experiments/run_experiment.py` | Chung |
| **Dữ liệu & PostGIS** | [`03_DATA_SCHEMA.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/docs/03_DATA_SCHEMA.md) | Chuẩn hóa mảng 3 chiều `(N, T, D)` và phân chia non-IID | Đầu vào GRU chuẩn hóa `speed/80` + cyclic time | **Trọng** |
| | [`06_TRAFFIC_DATA_SOURCES.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/docs/06_TRAFFIC_DATA_SOURCES.md) | Khảo sát 3 nguồn TomTom, Google Routes, Waze | Chọn TomTom làm nguồn huấn luyện chính | Tuấn |
| | [`07_POSTGIS_PROTOTYPE.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/docs/07_POSTGIS_PROTOTYPE.md) | Khởi động PostgreSQL/PostGIS local qua Docker Compose | `docker compose up -d db` | **Trọng** |
| | [`08_TOMTOM_COLLECTION_PLAN.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/docs/08_TOMTOM_COLLECTION_PLAN.md) | Kế hoạch gọi API TomTom chu kỳ 15 phút, giới hạn 18.000 calls/tháng | Giữ bộ đếm `request-budget.json` | Tuấn |
| | [`15_MULTI_SOURCE_FEASIBILITY.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/docs/15_MULTI_SOURCE_FEASIBILITY.md) | Khảo sát tính khả thi khi ghép TomTom + HERE + OSM + Weather | Dữ liệu đa nguồn bổ sung ngữ cảnh không gian | Tuấn |
| | [`16_HERE_WATCHER.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/docs/16_HERE_WATCHER.md) | Module Watcher lấy dữ liệu dòng chảy HERE Flow tự động | `python data/scripts/collect_here.py` | Tuấn |
| | [`17_OSM_HERE_TOMTOM.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/docs/17_OSM_HERE_TOMTOM.md) | Kỹ thuật ghép không gian (Spatial Gates) và view as-of trên PostGIS | Khớp tọa độ GPS với cạnh đường OSM gần nhất | Tuấn |
| | [`19_HERE_POLICY_AND_ACCOUNT_BUDGETS.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/docs/19_HERE_POLICY_AND_ACCOUNT_BUDGETS.md) | Chính sách pháp lý sử dụng API HERE cho nghiên cứu học thuật | Tuyệt đối không gọi vượt hạn mức miễn phí | Tuấn |
| | [`20_TOMTOM_90_POINTS_OSM.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/docs/20_TOMTOM_90_POINTS_OSM.md) | Phân bổ 90 điểm quan trắc phủ rộng khắp các quận huyện TP.HCM | 45 điểm của Tuấn, 45 điểm của Trọng | Chung |
| | [`21_TOMTOM_OSM_CROSSWALK.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/docs/21_TOMTOM_OSM_CROSSWALK.md) | Bảng Crosswalk ánh xạ 2 chiều giữa ID điểm TomTom và Way ID OSM | `005_tomtom_osm_crosswalk.sql` | Tuấn |
| | [`22_OPEN_METEO.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/docs/22_OPEN_METEO.md) | Lưới thời tiết Open-Meteo thu thập nhiệt độ, mưa theo giờ | `weather_grid.json`, `006_open_meteo.sql` | Tuấn |
| **Mô hình & FL Core** | [`04_PLAN_DESIGN.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/docs/04_PLAN_DESIGN.md) | Bản thiết kế kiến trúc FL thích ứng & cá nhân hóa tổng thể | Tách biệt Backbone (học chung) và Head (riêng) | Chung |
| | [`09_FEDAVG_SMOKE.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/docs/09_FEDAVG_SMOKE.md) | Kiểm tra pipeline Flower FedAvg trên CPU container | `python infra/aws/run_fl_smoke.py` | **Trọng** |
| | [`11_REAL_TOMTOM_TRAINING.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/docs/11_REAL_TOMTOM_TRAINING.md) | Huấn luyện FedAvg trên tập dữ liệu TomTom thật đầu tiên | Khử trùng lặp `segment-slot` trước khi train | **Trọng** |
| | [`23_SERVER_AGGREGATION_SPEC.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/docs/23_SERVER_AGGREGATION_SPEC.md) | Thuyết minh thuật toán Adaptive Aggregation ($Q_k$ chất lượng, $F_k$ độ tươi) | `alpha_k = (n_k/N) * Q_k * exp(-delta_t/tau)` | **Trọng** |
| | [`model_card.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/docs/model_card.md) | Thẻ mô tả mô hình (Model Card) chuẩn Google về đạo đức và phạm vi | Bắt buộc đính kèm vào gói nộp luận văn | **Trọng** |
| **Thực nghiệm & Luận văn** | [`05_COMPUTE_RESOURCES.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/docs/05_COMPUTE_RESOURCES.md) | Đánh giá năng lực GPU (RTX 4060, T4, A100) & công thức tính giờ train | `python experiments/benchmark_compute.py` | **Trọng** |
| | [`14_EXPERIMENT_REPORTS.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/docs/14_EXPERIMENT_REPORTS.md) | Hướng dẫn xuất báo cáo đối sánh sang Markdown/Obsidian | `python experiments/export_obsidian_report.py` | **Trọng** |
| | [`24_EXPERIMENTAL_PROTOCOL_C5.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/docs/24_EXPERIMENTAL_PROTOCOL_C5.md) | Đề cương thực nghiệm Chương 5: Temporal split, Metrics, Ablation 3 seeds | Train 07-14/11, Val 15-17/11, Test 18-20/11 | **Trọng** |
| | [`25_RELATED_WORK_MATRIX_C2.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/docs/25_RELATED_WORK_MATRIX_C2.md) | Thuyết minh Chương 2: Ma trận so sánh 6 thuật toán & 3 research gaps | Cơ sở lý luận khẳng định tính mới của đề tài | **Trọng** |
| | [`26_REPRODUCIBILITY_AND_PACKAGING_B11.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/docs/26_REPRODUCIBILITY_AND_PACKAGING_B11.md) | Hướng dẫn đóng gói tái lập kết quả đồ án (Zero Cloud Dependency) | Tái lập 1 lệnh qua `reproduce_all.py` | **Trọng** |
| **Hạ tầng AWS & UI** | [`10_DASHBOARD.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/docs/10_DASHBOARD.md) | Dashboard hiển thị bản đồ các điểm quan trắc TomTom | `python dashboard/database_browser.py` | Chung |
| | [`12_WEEKLY_TRAINING.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/docs/12_WEEKLY_TRAINING.md) | Cơ chế huấn luyện định kỳ hàng tuần tự động bằng AWS Lambda | Trigger tự động vào 0h Thứ Hai hàng tuần | **Trọng** |
| | [`13_AWS_WEB.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/docs/13_AWS_WEB.md) | Kiến trúc web tĩnh HTTPS trên EC2 qua Caddy và Auth server | https://3.107.21.103 (User: `tuan`) | **Trọng** |
| | [`18_LIVE_DATABASE_EXPLORER.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/docs/18_LIVE_DATABASE_EXPLORER.md) | Đọc schema và preview 10 dòng đầu của PostGIS từ xa qua AWS SSM | `python infra/aws/inspect_database_ssm.py --table ...` | **Trọng** |

---

## 3. Các Lệnh Thực Thi Quan Trọng Nhất Dành Cho Trọng

```powershell
# 1. Benchmark kiểm tra năng lực phần cứng máy Trọng (RTX 4060):
python experiments/benchmark_compute.py --config configs/fedavg_6gb.yaml

# 2. Chạy thử nghiệm đối sánh 5-8 thuật toán trên 3 Random Seeds:
python experiments/run_comparison.py --config configs/comparison_pilot.json --output results/pilot_run/

# 3. Xuất bảng số liệu và báo cáo tự động sang Obsidian/Markdown:
python experiments/export_obsidian_report.py --input-dir results/pilot_run/ --output-dir results/reports/

# 4. Chạy toàn bộ Unit Tests kiểm tra tính toàn vẹn:
python -m unittest discover tests

# 5. Khởi động Web Dashboard xem bản đồ và dữ liệu PostGIS cục bộ:
docker compose up -d db
python dashboard/database_browser.py
```
