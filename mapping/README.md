# MAPPING TOÀN BỘ ĐỒ ÁN CAPSTONE FL TRAFFIC

> **Chủ trì**: **Trọng** (Người B — Server & Đánh giá)  
> **Phối hợp**: **Tuấn** (Người A — Client & Cá nhân hóa)  
> **Nhánh Git**: `feat/adaptive-aggregation-eval`

Thư mục `mapping/` đóng vai trò là **Bản đồ chỉ dẫn toàn diện** kết nối mọi khía cạnh của đồ án: từ kiến trúc hệ thống, danh mục công việc, phân bổ dữ liệu 45 điểm, công thức toán học cho đến cấu trúc các chương trong báo cáo luận văn tốt nghiệp.

---

## Danh mục Bản đồ Chi tiết

0. [`mapping/DOCS_QUICK_MAP.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/mapping/DOCS_QUICK_MAP.md):
   - **Bản đồ tra cứu nhanh toàn bộ 29 tài liệu kỹ thuật** trong thư mục `docs/`: Tóm tắt chức năng, lệnh chạy cốt lõi và vai trò phân công của từng tài liệu.
1. [`mapping/01_ARCHITECTURE_MAPPING.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/mapping/01_ARCHITECTURE_MAPPING.md):
   - Sơ đồ luồng hoạt động tổng thể từ Ingestion đa nguồn -> PostGIS -> Data Loaders -> FL Server/Client -> Benchmark Evaluation -> Dashboard Monitoring.
2. [`mapping/02_TASKS_TO_CODEBASE_MAPPING.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/mapping/02_TASKS_TO_CODEBASE_MAPPING.md):
   - Ánh xạ chi tiết 19 đầu việc (B01 - B11, P01, G01 - G06, V01) tới đúng file code trong `src/`, file config trong `configs/`, unit test trong `tests/` và tài liệu thuyết minh trong `docs/`.
3. [`mapping/03_DATA_AND_POINTS_MAPPING.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/mapping/03_DATA_AND_POINTS_MAPPING.md):
   - Bảng tra cứu toàn diện 45 điểm quan trắc của Trọng (ID, Tên nút giao, Cấp đường FRC, Ô thời tiết Open-Meteo, Segment key rút gọn).
4. [`mapping/04_THEORY_TO_IMPLEMENTATION_MAPPING.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/mapping/04_THEORY_TO_IMPLEMENTATION_MAPPING.md):
   - Đối chiếu chính xác 1:1 từ công thức toán học trong Luận văn (FedAvg, FedProx, SCAFFOLD, Ditto, Adaptive Aggregation, Macro MAE, Worst-10%) sang từng dòng code PyTorch/Flower cụ thể.
5. [`mapping/05_THESIS_CHAPTERS_MAPPING.md`](file:///c:/Users/Admin/Desktop/Education/Year%204/HK261/DACN/FedLerning/capstone-fl-traffic/mapping/05_THESIS_CHAPTERS_MAPPING.md):
   - Ánh xạ cấu trúc 7 chương báo cáo tốt nghiệp sang người phụ trách (Tuấn vs Trọng), tài liệu đối chứng và lộ trình hợp nhất bản thảo.
