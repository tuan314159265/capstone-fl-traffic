# BẢN ĐỒ ÁNH XẠ CẤU TRÚC BÁO CÁO LUẬN VĂN (THESIS CHAPTERS MAPPING)

> **Mã tài liệu**: `mapping/05_THESIS_CHAPTERS_MAPPING.md`  
> **Người thực hiện**: Trọng (Server & Đánh giá)  
> **Mục tiêu**: Ánh xạ 7 chương của Luận văn Tốt nghiệp Đồ án Chuyên ngành sang phân công phụ trách giữa Tuấn và Trọng, tài liệu tham chiếu và artifacts đối chứng.

---

## 1. Cấu trúc 7 Chương Luận văn & Phân công Chi tiết

| Chương | Tiêu đề Chương | Tác giả Chủ trì | Nội dung Cốt lõi | Tài liệu Thuyết minh Đối chứng | Artifacts / Bằng chứng |
|:---:|:---|:---:|:---|:---|:---|
| **C1** | **Giới thiệu & Đặt vấn đề** | Tuấn (A) | - Bối cảnh giao thông đô thị TP.HCM<br>- Thách thức Non-IID và rào cản chia sẻ dữ liệu<br>- Mục tiêu và phạm vi đề tài | `docs/04_PLAN_DESIGN.md` | Bản mô tả bài toán, sơ đồ phạm vi 90 điểm |
| **C2** | **Tổng quan Nghiên cứu Liên quan** | **Trọng (B)** | - Phương pháp dự báo giao thông truyền thống vs Học sâu<br>- Học liên kết (FL) trong giao thông: FedAvg, FedProx, SCAFFOLD<br>- Các phương pháp cá nhân hóa: FedRep, Ditto<br>- Ma trận phân tích và Khoảng trống nghiên cứu | `docs/25_RELATED_WORK_MATRIX_C2.md` | Ma trận 6 phương pháp, 3 research gaps |
| **C3** | **Dữ liệu Giao thông Đa nguồn & Hạ tầng** | Tuấn (A) | - Thu thập dữ liệu TomTom, HERE, OSM, Open-Meteo<br>- Cơ sở dữ liệu PostGIS và cấu trúc bảng<br>- Phân tích 90 điểm quan trắc và 82 segment keys | `docs/06_TRAFFIC_DATA_SOURCES.md`, `docs/07_POSTGIS_PROTOTYPE.md`, `docs/20_TOMTOM_90_POINTS_OSM.md` | `sample_intersections.json`, `osm_reference_nodes.json`, Database dump |
| **C4** | **Phương pháp Đề xuất: Thích ứng & Cá nhân hóa** | Tuấn (A) + **Trọng (B)** | - **C4.1 (Tuấn)**: Kiến trúc mạng tách rời GRU Backbone & Head<br>- **C4.2 (Tuấn)**: Thuật toán cá nhân hóa Ditto và $\lambda_k$ động<br>- **C4.3 (Trọng)**: Thuật toán Tổng hợp Thích ứng (Adaptive Aggregation) nhận thức chất lượng ($Q_k$) và độ tươi ($F_k$) | `docs/23_SERVER_AGGREGATION_SPEC.md` | `src/fl/strategies/ditto.py`, `src/fl/server.py` |
| **C5** | **Thiết kế Thực nghiệm & Đề cương Đánh giá** | **Trọng (B)** | - Giao thức Temporal Split (Train 7-14/11, Val 15-17/11, Test 18-20/11)<br>- Cấu hình phần cứng (RTX 4060, CPU i9-13900HX, RAM 32GB)<br>- Hệ thống thang đo: Macro-MAE, Micro-MAE, RMSE, Worst-10% Decile, Chi phí byte<br>- Ma trận 4 kịch bản Ablation Study trên 3 random seeds | `docs/24_EXPERIMENTAL_PROTOCOL_C5.md`, `docs/05_COMPUTE_RESOURCES.md` | `configs/comparison_pilot.json`, `experiments/run_comparison.py` |
| **C6** | **Kết quả Thực nghiệm & Thảo luận** | Tuấn (A) + **Trọng (B)** | - **C6.1 (Tuấn)**: Phân tích độ lệch phân phối per-node, các case thất bại do thời tiết/tai nạn<br>- **C6.2 (Trọng)**: Bảng số liệu đối sánh tổng hợp (Mean $\pm$ SD), chi phí truyền thông, so sánh độ hội tụ | `docs/14_EXPERIMENT_REPORTS.md` | Bảng số liệu `results/reports/`, biểu đồ `plot_multisource.py` |
| **C7** | **Kết luận & Hướng Phát triển** | **Trọng (B)** | - Tóm tắt 3 đóng góp khoa học chính<br>- Nhìn nhận 3 hạn chế khách quan của đồ án<br>- Đề xuất hướng nghiên cứu mở rộng (Graph FL, 5G V2X) | Báo cáo Luận văn | Bản kết luận hoàn chỉnh |

---

## 2. Kế hoạch Hợp nhất Bản thảo (Draft Integration)

- **27/11/2026**: Tuấn gửi bản thảo C1, C3, C4.1-C4.2, C6.1; Trọng gửi bản thảo C2, C4.3, C5, C6.2, C7.
- **28/11/2026**: Hai bên đọc phản biện chéo (Peer Review), kiểm tra tính nhất quán về thuật ngữ toán học và số liệu.
- **29/11/2026**: Hợp nhất vào một bản báo cáo duy nhất và xuất bản **PDF v0.9**.
- **30/11/2026 (Trước 18:00)**: Rà soát phụ lục, tài liệu tham khảo và xuất bản PDF nộp chính thức.
