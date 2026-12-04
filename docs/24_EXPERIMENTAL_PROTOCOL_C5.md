# ĐỀ CƯƠNG THỰC NGHIỆM & GIAO THỨC ĐÁNH GIÁ (EXPERIMENTAL PROTOCOL & METRICS)

> **Mã tài liệu**: `docs/24_EXPERIMENTAL_PROTOCOL_C5.md`  
> **Người thực hiện**: Người B (Server & Đánh giá)  
> **Phần báo cáo tương ứng**: Chương 5 (Thiết kế Thực nghiệm & Thang đo Đánh giá)  
> **Mục tiêu**: Định nghĩa rõ ràng, minh bạch toàn bộ quy chuẩn thực nghiệm nhằm đảm bảo tính tái lập (Reproducibility) 100% của đồ án tốt nghiệp.

---

## 1. Môi trường Thực nghiệm & Hạ tầng Tính toán

Toàn bộ các thực nghiệm đánh giá đối sánh được thực thi trên môi trường phần cứng kiểm soát:
- **Phần cứng kiểm thử chính (Workstation)**:
  - Máy tính: Legion Pro 5 16IRX8.
  - Vi xử lý (CPU): 13th Gen Intel(R) Core(TM) i9-13900HX (16 Cores P-core + 16 Threads E-core, tối đa 5.4 GHz).
  - Bộ nhớ RAM: 32 GB DDR5 4800 MHz.
  - Bộ xử lý đồ họa (GPU): NVIDIA GeForce RTX 4060 Laptop GPU (8 GB GDDR6 VRAM, TGP 140W).
  - Hệ điều hành: Windows 11 Pro 64-bit / WSL2 Ubuntu 24.04 LTS.
- **Hạ tầng Thu thập & Lưu trữ Đám mây (Cloud)**:
  - Máy chủ AWS EC2: `t3.small` (Sydney `ap-southeast-2`), 2 vCPU, 2 GiB RAM, 20 GiB gp3 EBS.
  - Cơ sở dữ liệu: PostgreSQL 16 + PostGIS 3.4.
  - Ngưỡng tự dừng bảo toàn chi phí: 23/11/2026.
- **Thư viện Phần mềm Cốt lõi**:
  - Python 3.11.x.
  - PyTorch 2.5.x + CUDA 12.4.
  - Flower Framework (phiên bản tùy biến cho Adaptive & Personalized FL).
  - Psycopg 3 (giao tiếp PostGIS).

---

## 2. Phân chia Tập Dữ liệu (Strict Temporal Split)

Khác với các bài toán phân loại hình ảnh (nơi dữ liệu có thể xáo trộn ngẫu nhiên i.i.d), bài toán chuỗi thời gian giao thông mang tính phụ thuộc thời gian (Temporal Autocorrelation). Nếu chia ngẫu nhiên, mô hình sẽ học trước thông tin tương lai (Data Leakage / Look-ahead Bias).

Giao thức thực nghiệm phân chia dữ liệu theo các mốc thời gian tuyệt đối (chuẩn UTC+7):

```mermaid
timeline
    title Phân bổ Cửa sổ Thời gian Thực nghiệm (Tháng 11/2026)
    07/11 - 14/11 : Tập Huấn luyện (Train Set) : 7 ngày trọn vẹn (672 slots 15-phút)
    15/11 - 17/11 : Tập Cân chỉnh (Validation Set) : 3 ngày cân chỉnh siêu tham số (288 slots)
    18/11 - 20/11 : Tập Kiểm thử (Test Set) : 3 ngày đánh giá mù độc lập (288 slots)
```

- **Quy tắc thực nghiệm**:
  1. Tập **Train**: Dùng để huấn luyện các mô hình cục bộ tại mỗi client và cập nhật mô hình toàn cục.
  2. Tập **Validation**: Dùng để tìm kiếm lưới (Grid Search) các siêu tham số tối ưu (hệ số cá nhân hóa $\lambda$, hệ số suy giảm $\tau$, số epoch cục bộ).
  3. Tập **Test**: Tuyệt đối không được mở hoặc truy cập trong quá trình huấn luyện và cân chỉnh. Sau khi khóa toàn bộ mô hình và tham số (ngày 21/11), script đánh giá sẽ nạp tập Test đúng 1 lần duy nhất để xuất kết quả vào báo cáo.

---

## 3. Kiến trúc Mô hình Dự báo Chuỗi thời gian

Để phù hợp với năng lực tính toán tại biên của các thiết bị cảm biến giao thông (Edge Devices / IoT Nodes), kiến trúc mạng được thiết kế theo dạng tách rời **Backbone - Head**:

```
[Input Tensor] (Batch, Lookback=12, Features=Speed + Weather + FRC)
       │
       ▼
┌────────────────────────────────────────────────────────┐
│  Backbone (Học Biểu diễn Chung - Shared Representation) │
│  - 2 lớp GRU (Gated Recurrent Unit), Hidden Dim = 64   │
│  - Dropout = 0.2                                       │
└────────────────────────────────────────────────────────┘
       │ (Feature Embedding Vector: 64 chiều)
       ▼
┌────────────────────────────────────────────────────────┐
│  Head (Dự báo Cá nhân hóa - Local / Prediction Head)   │
│  - Linear(64, 32) + ReLU + Dropout(0.1)                │
│  - Linear(32, Horizon=3 hoặc 6)                        │
└────────────────────────────────────────────────────────┘
       │
       ▼
[Output] (Dự báo Vận tốc km/h cho 3 bước tiếp theo: 15p, 30p, 45p)
```

- **Độ dài quan sát quá khứ (Lookback window)**: 12 bước thời gian (tương đương 3 giờ trước đó, mỗi bước 15 phút).
- **Độ dài chân trời dự báo (Prediction Horizon)**: 3 bước thời gian (15 phút, 30 phút, 45 phút kế tiếp).
- **Đặc trưng đầu vào (Input Features)**:
  1. Vận tốc giao thông lịch sử (Current Speed, km/h).
  2. Vận tốc trung bình trong điều kiện tự do (Freeflow Speed, km/h).
  3. Hệ số độ tin cậy của phép đo (Confidence Score $\in [0, 1]$).
  4. Thông tin thời tiết tức thời (Nhiệt độ, lượng mưa mm/h từ Open-Meteo).
  5. Cấp đường giao thông (Functional Road Class - One-hot FRC0 - FRC5).

---

## 4. Hệ thống Thang đo Đánh giá (Evaluation Metrics Suite)

Để đánh giá toàn diện cả về **độ chính xác**, **tính công bằng giữa các nút giao**, và **chi phí vận hành**:

### 4.1. Thang đo Độ chính xác (Accuracy Metrics)
1. **Sai số Tuyệt đối Trung bình Vĩ mô (Macro MAE)**:
   $$\text{Macro-MAE} = \frac{1}{K}\sum_{k=1}^K \left(\frac{1}{M_k}\sum_{i=1}^{M_k} |y_{k,i} - \hat{y}_{k,i}|\right)$$
   *Ý nghĩa*: Đảm bảo mỗi client có trọng số đóng góp ngang nhau trong điểm số đánh giá chung, không để một vài điểm nút giao có hàng nghìn bản ghi chi phối toàn bộ kết quả.
2. **Căn bậc hai Sai số Toàn phương Trung bình (RMSE)**:
   $$\text{RMSE} = \sqrt{\frac{1}{\sum M_k} \sum_{k=1}^K \sum_{i=1}^{M_k} (y_{k,i} - \hat{y}_{k,i})^2}$$
   *Ý nghĩa*: Phạt nặng các sai số dự báo lớn (ví dụ: dự báo đường thông thoáng nhưng thực tế tắc nghẽn nghiêm trọng).
3. **Sai số Phần trăm Tuyệt đối Trung bình (MAPE)**:
   $$\text{MAPE} = \frac{100\%}{\sum M_k} \sum_{k=1}^K \sum_{i=1}^{M_k} \left|\frac{y_{k,i} - \hat{y}_{k,i}}{y_{k,i}}\right|$$

### 4.2. Thang đo Tính công bằng (Fairness & Robustness Metrics)
- **Worst-10% Decile MAE**:
  - Tính MAE riêng cho từng client trong số $K=45$ client.
  - Sắp xếp tăng dần và lấy trung bình của 10% số client có MAE cao nhất (tức các nút giao khó dự báo nhất).
  - *Ý nghĩa*: Một thuật toán FL xuất sắc không được phép "hy sinh" các nút giao ngoại thành/khó dự báo để đổi lấy chỉ số trung bình đẹp.

### 4.3. Thang đo Hiệu quả Hệ thống & Truyền thông (System Footprint)
- **Tổng lưu lượng truyền thông (Communication Cost)**:
  $$\text{Total Transferred MB} = R \times \sum_{k \in S_t} 2 \times \text{SizeOf}(w_k)$$
- **Thời gian hội tụ (Time to Convergence)**: Số vòng giao tiếp cần thiết để đạt ngưỡng $\text{MAE} \le 3.5 \text{ km/h}$.

---

## 5. Thiết kế Ma trận Thử nghiệm Đối sánh (Ablation Matrix)

Để chứng minh đóng góp của từng thành phần trong Đồ án, Người B thiết kế ma trận thử nghiệm gồm 4 kịch bản đối đầu (Ablation Study) chạy độc lập trên **3 Random Seeds** (`42`, `123`, `999`):

| Kịch bản (Experiment ID) | Cơ chế Cá nhân hóa (Client) | Cơ chế Tổng hợp (Server) | Mục tiêu Kiểm chứng |
|:---:|:---|:---|:---|
| **EXP-01 (Baseline FedAvg)** | Không (Global w chung) | FedAvg tiêu chuẩn (Sample-weighted) | Đóng vai trò mốc so sánh cơ sở |
| **EXP-02 (Ditto gốc)** | Cá nhân hóa ($\lambda$ cố định) | FedAvg tiêu chuẩn | Đo lường hiệu quả của việc cá nhân hóa mô hình |
| **EXP-03 (Server Adaptive)** | Không (Global w chung) | Adaptive Aggregation ($Q_k \times F_k$) | Đo lường hiệu quả của việc lọc chất lượng & độ tươi dữ liệu |
| **EXP-04 (Proposed Full)** | Cá nhân hóa ($\lambda_k$ động) | Adaptive Aggregation ($Q_k \times F_k$) | Đánh giá sức mạnh hiệp đồng của giải pháp hoàn chỉnh |

---

## 6. Tiêu chuẩn Báo cáo Kết quả (Reporting Standard)

1. Mọi bảng kết quả trong Chương 6 phải được báo cáo dưới định dạng:
   $$\text{Metric} = \text{Mean} \pm \text{Standard Deviation (SD)}$$
   (Ví dụ: $\text{MAE} = 2.84 \pm 0.12 \text{ km/h}$).
2. Mọi kết quả đo đạc phải lưu kèm mã băm git (`git rev-parse HEAD`), cấu hình YAML (`configs/`), và tệp dự đoán chi tiết (`predictions.csv`) để phục vụ kiểm tra độc lập.
