# HƯỚNG DẪN ĐÓNG GÓI TÁI LẬP & QUY CHUẨN KIỂM CHỨNG (REPRODUCIBILITY BUNDLE & VERIFICATION SPEC)

> **Mã tài liệu**: `docs/26_REPRODUCIBILITY_AND_PACKAGING_B11.md`  
> **Người thực hiện**: Người B (Server & Đóng gói)  
> **Phần việc tương ứng**: Task `B11` & `G06` (Nghiệm thu & Đóng gói Đồ án Tốt nghiệp)  
> **Mục tiêu**: Đảm bảo toàn bộ hội đồng đánh giá và bất kỳ kỹ sư độc lập nào cũng có thể tái lập lại 100% kết quả thực nghiệm mà không phụ thuộc vào hạ tầng cloud AWS.

---

## 1. Nguyên tắc Đóng gói Tái lập (Reproducibility Principles)

Để đạt điểm xuất sắc về mặt kỹ thuật trong đồ án chuyên ngành, gói nộp bài phải tuân thủ nghiêm ngặt 4 nguyên tắc vàng:
1. **Độc lập với Cloud (Zero Cloud Dependency)**: Sau khi AWS EC2 ngừng hoạt động vào ngày 23/11/2026, toàn bộ quá trình huấn luyện, đánh giá và xuất biểu đồ phải chạy được hoàn toàn trên máy trạm cục bộ (Local Workstation) chỉ bằng các file backup và mã nguồn.
2. **Khóa Mã băm & Dấu vết (Determinism & Traceability)**: Mọi kết quả, bảng số liệu trong báo cáo phải truy vết ngược được về đúng commit hash của Git, seed ngẫu nhiên, và file cấu hình YAML tương ứng.
3. **Tuyệt đối Không Lộ lọt Bí mật (Security & Sanitization)**: Loại bỏ hoàn toàn API key TomTom, mật khẩu PostGIS, cookie session hay thông tin nhạy cảm trước khi nén gói nộp.
4. **Một lệnh Tái lập (One-command Reproduction)**: Cung cấp shell script / script python tự động chạy tuần tự từ nạp dữ liệu đến xuất báo cáo PDF/Markdown.

---

## 2. Cấu trúc Thư mục Gói Nộp Bài Chuẩn (`reproducibility_bundle/`)

```
capstone-fl-traffic-bundle/
├── README.md                      # Hướng dẫn khởi động nhanh trong 5 phút
├── USER_GUIDE.md                  # Hướng dẫn chi tiết từng module
├── model_card.md                  # Thẻ mô tả mô hình (Model Card theo chuẩn Google)
├── requirements.txt               # Danh mục thư viện Python có gắn version cứng
├── configs/                       # Toàn bộ file cấu hình YAML/JSON thử nghiệm
│   ├── baseline_fedavg.yaml
│   ├── comparison_pilot.json
│   ├── exp_adaptive_full.yaml
│   └── fedavg_6gb.yaml
├── data/                          # Dữ liệu phục vụ tái lập
│   ├── raw_sample/                # Dữ liệu mẫu kiểm thử nhanh
│   └── backup_20261122/           # Dữ liệu snapshot trích xuất từ PostGIS AWS
│       ├── manifest.json          # Danh mục kiểm tra mã băm SHA-256
│       ├── traffic_observations.parquet
│       ├── weather_cells.csv
│       └── osm_road_segments.geojson
├── src/                           # Mã nguồn lõi (Core Codebase)
│   ├── data/                      # Loaders, quality filters, spatial fusion
│   ├── fl/                        # FL Server, Client, Strategies (FedAvg, SCAFFOLD, Ditto, FedRep)
│   ├── models/                    # Backbone GRU, Prediction Head
│   └── metrics/                   # Đánh giá MAE, RMSE, Heterogeneity
├── experiments/                   # Scripts thực thi thí nghiệm
│   ├── benchmark_compute.py       # Đo tải phần cứng
│   ├── run_comparison.py          # Runner đối sánh 5 thuật toán
│   ├── plot_multisource.py        # Xuất biểu đồ trực quan
│   └── export_obsidian_report.py  # Xuất báo cáo số liệu
├── results/                       # Kết quả tham chiếu đã chạy sẵn
│   ├── logs/                      # Log chi tiết từng vòng FL
│   ├── checkpoints/               # Trọng số mô hình đã lưu
│   └── reports/                   # Bảng số liệu Markdown & hình ảnh
└── reproduce_all.py               # Entrypoint tái lập toàn bộ chỉ với 1 lệnh
```

---

## 3. Quy trình Kiểm chứng Tái lập Độc lập (Step-by-Step Verification)

Bất kỳ người thẩm định nào cũng có thể kiểm chứng lại kết quả đồ án bằng quy trình 4 bước sau:

### Bước 1: Khởi tạo môi trường ảo
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### Bước 2: Kiểm tra tính toàn vẹn dữ liệu (Data Integrity Check)
```powershell
python -c "
import json, hashlib
with open('data/backup_20261122/manifest.json') as f:
    manifest = json.load(f)
for file_info in manifest['files']:
    with open(file_info['path'], 'rb') as fp:
        actual_hash = hashlib.sha256(fp.read()).hexdigest()
    assert actual_hash == file_info['sha256'], f'Hash mismatch on {file_info[\"path\"]}'
print('All backup data files verified successfully with SHA-256!')
"
```

### Bước 3: Chạy Unit Tests kiểm tra chức năng
```powershell
python -m pytest tests/ -v
```
*(Yêu cầu: 100% tests phải Passed).*

### Bước 4: Chạy Tái lập Thực nghiệm & Xuất Báo cáo
```powershell
# Chạy đối sánh trên 3 seeds với cấu hình đã lưu
python experiments/run_comparison.py --config configs/comparison_pilot.json

# Xuất bảng số liệu đối soát
python experiments/export_obsidian_report.py --input-dir results/ --output-dir results/reports/
```

---

## 4. Danh mục Tiêu chí Nghiệm thu Cuối cùng (Final Acceptance Checklist)

Trước khi đóng gói file ZIP nộp đồ án vào ngày 30/11/2026:
- [ ] Mọi đường dẫn file trong báo cáo là tương đối, không dùng đường dẫn tuyệt đối gắn với máy cá nhân (`C:\Users\Admin\...`).
- [ ] File `.env` thật đã được xóa khỏi bundle, chỉ để lại `.env.example`.
- [ ] Báo cáo PDF đã được biên dịch hoàn chỉnh, không còn lỗi font, bảng số liệu khớp 100% với file CSV trong `results/`.
- [ ] Model Card (`model_card.md`) đã điền đầy đủ giới hạn đạo đức, phạm vi sử dụng và đặc tả thuật toán.
- [ ] Hai tác giả (Người A và Người B) đã ký duyệt và thống nhất nội dung thuyết minh.
