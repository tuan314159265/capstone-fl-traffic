# MODEL CARD: ADAPTIVE FEDERATED TRAFFIC GRU (CAPSTONE 2026)

Theo chuẩn tài liệu khoa học Model Cards for Model Reporting (Mitchell et al., 2019).

---

## 1. THÔNG TIN MÔ HÌNH (MODEL DETAILS)
- **Tên mô hình**: Adaptive Federated Traffic GRU (A-FedGRU)
- **Tác giả phát triển**: 
  - Nguyễn Trọng (Người B: Server Aggregation, Benchmarking & Reproducibility)
  - Đỗ Tuấn (Người A: Client Optimization, Personalization & Data Engine)
- **Tổ chức**: Đồ án Chuyên ngành Kỹ thuật Phần mềm / Khoa học Dữ liệu (HK261, 2026)
- **Loại mô hình**: Gated Recurrent Unit (Mạng nơ-ron hồi quy có cổng)
- **Số tham số**: 1,025 tham số (kích thước tensor lưu trữ: ~4.1 KB)
- **Framework**: PyTorch 2.5+, Flower (flwr) 1.15+
- **Giấy phép**: Academic Research Use Only

---

## 2. MỤC ĐÍCH SỬ DỤNG (INTENDED USE)
- **Ứng dụng chính**: Dự báo tốc độ di chuyển phương tiện trung bình ($\text{km/h}$) tại các tuyến đường đô thị trọng điểm trong chu kỳ ngắn hạn kế tiếp ($T+15$ phút) dựa trên chuỗi 8 bước lịch sử ($T-120$ đến $T$).
- **Môi trường hoạt động**: Các nút quan trắc biên giao thông (IoT Edge Nodes, Camera AI, Edge Servers) hoạt động theo cơ chế Học liên kết bảo vệ quyền riêng tư.
- **Phạm vi không phù hợp**: Dự báo dài hạn (trên 24 giờ), dự báo tại các tuyến đường cao tốc không có thiết bị đo đạc hoặc ngoài địa bàn TP.HCM khi chưa hiệu chỉnh miền miền (Domain Adaptation).

---

## 3. CÁC YẾU TỐ ẢNH HƯỞNG (FACTORS)
- **Cấp độ đường bộ (Functional Road Class - FRC)**: Tuyến đường từ đại lộ FRC0 (vận tốc thiết kế 60-80 km/h) đến đường nội khu FRC5 (vận tốc 15-25 km/h).
- **Yếu tố thời tiết (Meteorological Factors)**: Lượng mưa (precipitation $\text{mm}$) và nhiệt độ từ Open-Meteo API tác động trực tiếp đến giảm tốc độ dòng xe vào giờ tan tầm.
- **Hiện tượng Non-IID**: Sự bất đồng nhất về phân phối dữ liệu không gian và thời gian giữa 82 hành lang giao thông.

---

## 4. CHỈ SỐ ĐÁNH GIÁ (METRICS)
- **Macro MAE ($\text{km/h}$)**: Sai số tuyệt đối trung bình không trọng số giữa các nút mạng (ưu tiên tính công bằng).
- **Micro MAE ($\text{km/h}$)**: Sai số tuyệt đối trung bình có trọng số theo số lượng mẫu kiểm thử.
- **RMSE ($\text{km/h}$)**: Căn bậc hai sai số toàn phương trung bình, đo lường độ nhạy cảm với các đột biến tốc độ lớn.
- **Worst-Decile MAE ($\text{km/h}$)**: Sai số trung bình tại 10% các nút mạng gặp khó khăn nhất (chỉ số đo lường độ công bằng xã hội - Algorithmic Fairness).

---

## 5. DỮ LIỆU HUẤN LUYỆN VÀ KIỂM THỬ (DATA SPLITS)
- **Nguồn dữ liệu**: TomTom Traffic Flow API kết hợp Open-Meteo Historical Forecast.
- **Tập dữ liệu đông kết (Frozen Snapshot)**: `data/raw/tomtom_report_snapshot.csv` (120,960 dòng, SHA-256: `34467852eadf2918ce5b62d286d91ac57c567d5996a769901604d9130e93c3bf`).
- **Phân chia thời gian (Strict Temporal Split)**:
  - Huấn luyện (Train): Trước `2026-11-15T00:00:00Z` (801 bước / node).
  - Thẩm định (Validation): Từ `2026-11-15T00:00:00Z` đến `2026-11-18T00:00:00Z` (288 bước / node).
  - Kiểm thử mù (Test): Sau `2026-11-18T00:00:00Z` (268 bước / node).

---

## 6. KHÍA CẠNH ĐẠO ĐỨC & QUYỀN RIÊNG TƯ (ETHICAL & PRIVACY CONSIDERATIONS)
- **Bảo mật dữ liệu định danh**: Dữ liệu vị trí GPS của từng phương tiện cá nhân hoàn toàn không được thu thập. Mô hình chỉ tiếp nhận vận tốc tổng hợp của toàn đoạn đường.
- **Nguyên tắc Học liên kết (Privacy-Preserving FL)**: Dữ liệu chuỗi thời gian cục bộ lưu trữ cố định tại biên. Máy chủ trung tâm chỉ tiếp nhận trọng số gradient, ngăn chặn nguy cơ rò rỉ lộ trình di chuyển của người dân đô thị.
- **Công bằng thuật toán**: Mô hình tích hợp cơ chế cá nhân hóa (Ditto/FedRep) và trọng số thích ứng để không thiên vị các trục đại lộ lớn mà bỏ quên các tuyến đường nhánh hẹp.
