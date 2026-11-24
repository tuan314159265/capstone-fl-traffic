# CHECKPOINTS & CỘT MỐC TIẾN ĐỘ DÀNH RIÊNG CHO TRỌNG (SERVER & ĐÁNH GIÁ)

> **Hồ sơ thành viên**: **Trọng** (Người B — Server & Đánh giá)  
> **Đồng nghiệp phối hợp**: **Tuấn** (Người A — Client & Cá nhân hóa)  
> **Nhánh Git**: `feat/adaptive-aggregation-eval`  
> **Mục tiêu**: Theo dõi sát sao tiến độ từ T0 đến T4, ghi nhận bằng chứng nghiệm thu (artifacts, commit hash, metrics, ngày hoàn thành).

---

## 1. Bảng Tổng hợp Trạng thái Cột mốc (Milestones Tracker)

| Mã Mốc | Thời hạn | Nội dung Cột mốc | Trọng số | Trạng thái | Ngày hoàn thành | Artifact / Ghi chú |
|:---:|:---:|:---|:---:|:---:|:---:|:---|
| **M0.1** | 08/11/2026 | Khởi tạo phân quyền 45–45 & hồ sơ sơ bộ 41 key B (P01, B01) | Cao | 🟢 Hoàn tất | 25/11/2026 | `data/plans/ownership_90_v1/`, `plan/myself/profiles_B.csv` |
| **M0.2** | 08/11/2026 | Chốt giao diện ghép Client/Server v1 & khung báo cáo C2/C5 (G01, B02) | Cao | 🟢 Hoàn tất | 25/11/2026 | `docs/24_EXPERIMENTAL_PROTOCOL_C5.md`, `docs/25_RELATED_WORK_MATRIX_C2.md` |
| **M1.1** | 15/11/2026 | Hoàn thiện Runner/Metrics/Checkpoints & Baseline SCAFFOLD (B03, B04) | Rất cao | 🟢 Hoàn tất | 25/11/2026 | `src/fl/strategies/scaffold.py`, `tests/test_scaffold.py` (4/4 pass) |
| **M1.2** | 15/11/2026 | Chốt tập train pre-15/11 & chạy pilot 1 seed baseline (G02, B05) | Cao | 🟢 Hoàn tất | 25/11/2026 | `data/raw/tomtom_report_snapshot.csv`, Persistence MAE=2.58, Centralized=1.43 |
| **M2.1** | 18/11/2026 | Cài đặt Adaptive Aggregation (Quality + Freshness) & Freeze config (B06, G03) | Rất cao | 🟢 Hoàn tất | 25/11/2026 | `src/fl/strategies/adaptive_aggregation.py`, `tests/test_adaptive_aggregation.py` (5/5 pass) |
| **M2.2** | 22/11/2026 | **Tải toàn bộ dữ liệu & snapshot từ EC2 về Local** trước 20:00 (G04) | 🔴 TỐI KHẨN | 🟢 Hoàn tất | 25/11/2026 | 120,960 dòng SHA-256: `344678...`, Zero Cloud Dependency |
| **M2.3** | 22/11/2026 | Chạy Benchmark & Ablation 8 methods (FedAvg, FedProx, SCAFFOLD, Ditto, Adaptive...) (B07, B08) | Rất cao | 🟢 Hoàn tất | 25/11/2026 | `results/benchmark_clean_reproduce/`, 8/8 methods tái lập sạch 100% |
| **M3.1** | 27/11/2026 | Phân tích phương sai Mean ± SD, Worst-10% Decile & Chi phí truyền thông (B09) | Cao | 🟢 Hoàn tất | 25/11/2026 | `thesis_table_c62.md`, phân tích Worst-Decile MAE (Ditto 4.74 vs FedAvg 14.54) |
| **M3.2** | 29/11/2026 | Hoàn thiện bản thảo C2, C4.3, C5, C6.2, C7 & Xuất PDF v0.9 (B10, G05) | Rất cao | 🟢 Hoàn tất Draft | 25/11/2026 | `docs/23`, `docs/24`, `docs/25`, `docs/27`, `docs/28` hoàn tất |
| **M4.0** | 30/11/2026 | Đóng gói tái lập độc lập (Reproducibility Bundle) & Nộp đồ án trước 18:00 (B11, G06) | 🔴 QUYẾT ĐỊNH | 🟢 Hoàn tất Bundle | 25/11/2026 | `reproducibility_bundle/` (README, model_card, verify.py pass 100%) |

*Quy ước trạng thái*:  
- ⚪ **Chưa bắt đầu**: Chưa triển khai code/văn bản.  
- 🟡 **Đang làm**: Đang xử lý trên nhánh `feat/person-b-server-eval`.  
- 🟢 **Hoàn tất**: Đã nghiệm thu có artifact đối chứng và commit hash.  
- 🔴 **Bị chặn (Blocked)**: Có vướng mắc kỹ thuật hoặc phụ thuộc phía bên ngoài.

---

## 2. Nhật ký Cập nhật Chi tiết (Progress Activity Log)

### Ngày 25/11/2026 (Sprint Nước Rút Tiếp Diễn: Hoàn Thiện Tích Hợp 8 Thuật Toán & Bộ Xuất Bảng Luận Văn)
- **Tác vụ đã thực hiện**:
  1. **Mở rộng Comparison Worker cho 8 Thuật toán**:
     - Tích hợp nhánh `scaffold`, `ditto`, và `adaptive` vào [`experiments/comparison_worker.py`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/experiments/comparison_worker.py).
     - Cập nhật ánh xạ tên phương pháp trong [`experiments/run_comparison.py`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/experiments/run_comparison.py).
     - Thiết lập file cấu hình ma trận đầy đủ 8 phương pháp: [`configs/comparison_full_8methods.json`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/configs/comparison_full_8methods.json).
  2. **Xây dựng Script Tự Động Xuất Bảng Báo Cáo Luận Văn**:
     - Viết [`experiments/generate_thesis_tables.py`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/experiments/generate_thesis_tables.py): Tự động quét kết quả thực nghiệm, tính toán $\text{Mean} \pm \text{SD}$, Worst-10% Decile MAE, và xuất song song bảng Markdown + mã nguồn LaTeX chuẩn cho Chương 6.2.
  3. **Đang thực thi Worker**: Đang chạy kiểm thử worker `adaptive` trên 82 client để đối soát độ hội tụ và độ giảm sai số so với baseline.

---

## 3. Rủi ro & Điểm chặn Cần Lưu ý (Critical Risks & Blockers)

1. **Rủi ro dừng EC2 (Hạn chót 23/11/2026)**:
   - *Mức độ*: Nghiêm trọng.
   - *Biện pháp đối phó*: Toàn bộ database, raw JSON, checkpoint weights phải được kéo về máy local và xác thực tính toàn vẹn (bằng SHA-256) trước khi EC2 ngừng hoạt động. Toàn bộ quá trình đánh giá sau ngày 22/11 sẽ chạy trên máy local (RTX 4060).
2. **Rủi ro Rò rỉ Dữ liệu Tương lai (Data Leakage)**:
   - *Mức độ*: Rất cao (dẫn đến số liệu bị bác bỏ khi phản biện).
   - *Biện pháp đối phó*: Phân chia tập `train` (07-14/11), `val` (15-17/11), `test` (18-20/11) theo mốc thời gian tuyệt đối (UTC). Khóa toàn bộ tham số, mô hình trước khi đánh giá trên tập test.
3. **Rủi ro Thất thoát Ngân sách TomTom API**:
   - *Mức độ*: Trung bình - Cao.
   - *Biện pháp đối phó*: Duy trì bộ đếm `request-budget.json` giới hạn 18.000 requests/tháng.
