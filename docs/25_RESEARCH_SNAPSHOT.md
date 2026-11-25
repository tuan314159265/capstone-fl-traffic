# Snapshot thực nghiệm TomTom và Open-Meteo

Khi EC2 và SSM đang chạy, xuất snapshot bằng giao dịch PostgreSQL chỉ đọc. Thư mục đích phải mới.

```bash
.venv/bin/python infra/aws/export_research_snapshot.py data/raw/research_20261124
.venv/bin/python -m data.scripts.audit_research_snapshot data/raw/research_20261124 data/raw/research_20261124/audit
```

`sha256.json` lưu hash của sáu CSV nguồn. `snapshot.csv` ghi timestamp UTC của giao dịch. Exporter kiểm hash nội dung trước khi tách CSV. Các bản xuất nằm trong thư mục dữ liệu local.

`point_segment_mapping.csv` ghi các cặp điểm truy vấn–segment key thực tế và số dòng nguồn. Các đoạn được nhận diện theo segment key TomTom. `segments.csv` lưu hình học để rà các trường hợp khác key. `segment_slots.csv` giữ bản ghi đạt QC có timestamp thu mới nhất trong mỗi cặp segment key và slot, cùng ID quan trắc và điểm truy vấn để truy vết. Mapping weather có phiên bản và thời điểm hiệu lực.

`coverage_daily.csv` đếm trên ngày Việt Nam. Mẫu số là slot nằm trong kỳ khảo sát chung, nên ngày trước khi điểm bắt đầu thu hoặc sau khi dừng có thể có độ phủ 0. `coverage_split.csv` ghi số cửa sổ và tên tập dưới ngưỡng kỹ thuật. `manifest.json` ghi cutoff UTC, hash CSV đầu ra và số cửa sổ từng tập. Lịch sử trước đầu kỳ có thể dùng làm input nếu cửa sổ liên tục. Chỉ timestamp nhãn quyết định tập.

Để dùng loader bốn tập, thêm `dataset.target_slots` bằng cặp số nguyên lấy từ kỳ đã chọn trong manifest. Các giá trị là mốc bắt đầu và kết thúc loại trừ theo đơn vị slot 15 phút kể từ Unix epoch. Với cấu hình này, `experiments/run_comparison.py` huấn luyện trên `train` và xuất dự đoán trên `validation`. Báo cáo ghi `evaluation_split` và cả ba cutoff UTC. `test_local_aux` và `test_final` dành cho đánh giá sau khi khóa cấu hình.

## Phân tích không gian trên PostGIS local

Khi service `db` của Docker Compose đang chạy, nạp hình học và các bảng mapping đã kiểm hash vào schema mới.

```bash
.venv/bin/python data/scripts/import_research_spatial.py data/raw/research_20261124 --schema research_20261124
```

View `research_20261124.segment_geometry_metrics` trả chiều dài đoạn, khoảng cách giữa hai đầu theo mét và hệ số uốn khúc. Hệ số được để trống khi hai đầu cách nhau dưới 1 m. Bảng `weather_mapping` lưu thời điểm mapping có hiệu lực. Khi ghép theo thời gian, chọn bản ghi có `available_at` không muộn hơn thời điểm cần ghép. Các chuỗi quan trắc TomTom và Open-Meteo dùng cho thực nghiệm được đọc từ CSV.
