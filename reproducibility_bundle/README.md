# GÓI TÁI LẬP THỰC NGHIỆM ĐỒ ÁN CHUYÊN NGÀNH (REPRODUCIBILITY BUNDLE)

> **Mã sinh viên thực hiện**: Nguyễn Trọng (Người B - Server, Aggregation & Evaluation)  
> **Phiên bản**: v1.0 (Target Hội đồng Chuyên môn - 30/11/2026)  
> **Nguyên tắc cốt lõi**: Zero Cloud Dependency — 100% tái lập được trên máy trạm cá nhân thông thường.

---

## 1. TỔNG QUAN

Thư mục này cung cấp toàn bộ quy trình, công cụ và đặc tả giúp hội đồng phản biện hoặc bất kỳ nghiên cứu viên nào có thể tái lập chính xác 100% các kết quả thực nghiệm được trình bày trong Chương 6.2 của Thuyết minh Đồ án.

- **Dữ liệu chuẩn**: `data/raw/tomtom_report_snapshot.csv` (SHA-256: `34467852eadf2918ce5b62d286d91ac57c567d5996a769901604d9130e93c3bf`)
- **Tập nút mạng**: 82 hành lang giao thông TP.HCM không trùng lặp (từ 90 điểm quan sát)
- **Hạt giống ngẫu nhiên (Random Seeds)**: 42, 43, 44
- **Mô hình**: GRU ($d_{hidden}=16$, 1,025 tham số)

---

## 2. QUY TRÌNH 4 BƯỚC TÁI LẬP (4-STEP VERIFICATION GUIDE)

### Bước 1: Chuẩn bị Môi trường (Environment Setup)
```bash
# 1. Khởi tạo và kích hoạt virtual environment
python -m venv .venv
source .venv/bin/activate  # Trên Linux/macOS
# Hoặc .\.venv\Scripts\Activate.ps1  # Trên Windows PowerShell

# 2. Cài đặt các thư viện cần thiết
pip install torch flwr numpy pandas shapely "psycopg[binary]>=3.2"
```

### Bước 2: Kiểm tra Tính toàn vẹn Dữ liệu & Mã nguồn (Integrity Audit)
Chạy script kiểm tra checksum SHA-256 và cấu trúc 82 clients:
```bash
python reproducibility_bundle/verify.py --check-only
```
Kết quả kỳ vọng:
- Snapshot SHA-256: `34467852eadf2918ce5b62d286d91ac57c567d5996a769901604d9130e93c3bf` -> **MATCH**
- Số clients hợp lệ: `82 clients` -> **MATCH**
- Split thời gian: Train (< 15/11), Val (15-18/11), Test (>= 18/11) -> **PASSED**

### Bước 3: Chạy Thực nghiệm Đối sánh (Execute Benchmark)
Chạy bộ kiểm thử 8 phương pháp với cấu hình chuẩn:
```bash
python experiments/run_comparison.py --config configs/comparison_full_8methods.json --output results/reproduced_benchmark/
```

### Bước 4: Tự động Xuất Bảng Thuyết minh (Generate Thesis Tables)
Sau khi thực nghiệm hoàn thành, xuất bảng Markdown và LaTeX:
```bash
python experiments/generate_thesis_tables.py --results-dir results/reproduced_benchmark/ --output results/reproduced_table.md
```

---

## 3. MỤC TIÊU HIỆU NĂNG ĐỐI CHIẾU KỲ VỌNG

| Phương pháp | Loại hình | Macro MAE (km/h) | Ghi chú hội đồng |
| :--- | :--- | :---: | :--- |
| **Centralized GRU** | Gom dữ liệu tập trung | ~1.35 | Trần hiệu năng tối đa (không bảo mật) |
| **Persistence Baseline**| Không học máy | ~2.57 | Baseline quán tính giao thông tự nhiên |
| **Local GRU** | Biên độc lập | ~3.15 | Thiếu chia sẻ tri thức liên node |
| **Adaptive Aggregation**| Server thích ứng (Trọng)| ~5.19* | Kháng trễ mạng & chống outlier |
| **Ditto Personalized** | Cá nhân hóa song cấp | Tối ưu cục bộ | Cân bằng tri thức toàn cục & thích nghi riêng |

*\*Lưu ý: Mô hình toàn cục thuần túy cần kết hợp với nhánh cá nhân hóa (Ditto/FedRep) để phát huy tối đa trên dữ liệu non-IID đường phố.*

---

## 4. DANH MỤC TỆP TIN TRONG GÓI TÁI LẬP
- `README.md`: Tài liệu hướng dẫn này.
- `model_card.md`: Thẻ mô hình theo tiêu chuẩn học thuật Mitchell et al. (2019).
- `verify.py`: Script tự động kiểm tra toàn vẹn và tái lập.
