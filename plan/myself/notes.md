# SỔ TAY GHI CHÚ CHUYÊN SÂU DÀNH CHO TRỌNG (SERVER & ĐÁNH GIÁ)

> **Dành cho**: **Trọng** (Người B — Phụ trách Server, Thuật toán Aggregation, Đánh giá Thực nghiệm & Đóng gói).  
> **Phối hợp cùng**: **Tuấn** (Người A — Client & Cá nhân hóa).  
> **Nhánh Git**: `feat/adaptive-aggregation-eval`  
> **Mục tiêu**: Nắm vững lý thuyết toán học, các cạm bẫy kỹ thuật, phương pháp luận nghiên cứu và tiêu chuẩn báo cáo cho Đồ án Chuyên ngành (DACN).

---

## 1. Nền tảng Toán học & Thuật toán FL trên Server

### 1.1. So sánh Cơ chế Thuật toán Cốt lõi

| Thuật toán | Cơ chế Client Update | Cơ chế Server Aggregation | Ưu điểm | Hạn chế / Điểm yếu |
|:---|:---|:---|:---|:---|
| **FedAvg** (McMahan et al., 2017) | SGD tiêu chuẩn trên local loss $f_k(w)$ | Trung bình trọng số theo kích thước mẫu: $w = \sum \frac{n_k}{N} w_k$ | Đơn giản, chi phí tính toán thấp | Bị trôi dạt nghiệm (Client Drift) nặng khi dữ liệu non-IID |
| **FedProx** (Li et al., 2020) | Thêm số hạng phạt proximal: $\min f_k(w) + \frac{\mu}{2}\|w - w_t\|^2$ | Trung bình trọng số tương tự FedAvg | Giảm thiểu tác động của việc cập nhật không đồng nhất và trôi dạt | Cần tune siêu tham số $\mu$; không triệt tiêu hoàn toàn client drift |
| **SCAFFOLD** (Karimireddy et al., 2020) | Sử dụng biến điều khiển (control variates) $c_k$ để hiệu chỉnh hướng gradient: $g_k - c_k + c$ | Tổng hợp cả trọng số mô hình và vector điều khiển toàn cục $c = \frac{1}{K}\sum c_k$ | Triệt tiêu client drift về mặt toán học, hội tụ nhanh ngay cả khi non-IID nặng | Gấp đôi chi phí truyền thông (phải gửi cả $w_k$ và $\Delta c_k$) |
| **FedRep** (Collins et al., 2021) | Cập nhật luân phiên: biểu diễn chung (backbone) và đầu dự báo riêng (personalized head) | Server **chỉ tổng hợp backbone**, mỗi client giữ head riêng | Phù hợp bài toán chuỗi thời gian phân tán, giảm tham số truyền thông | Cần đồng bộ cấu trúc head giữa các client |
| **Ditto** (Li et al., 2021) | Bài toán tối ưu kép: vừa học mô hình toàn cục $w$, vừa học mô hình cá nhân hóa $v_k \approx w$ qua số hạng $\frac{\lambda}{2}\|v_k - w\|^2$ | Server tổng hợp $w$ như thông thường; **tuyệt đối không gửi $v_k$ lên server** | Cá nhân hóa mạnh mẽ, kháng tấn công đầu độc dữ liệu | Cần lưu trữ state cá nhân hóa bền vững trên client qua các round |

### 1.2. Công thức Thuật toán Adaptive Aggregation (Trọng tâm của Người B)

Thay vì gán trọng số thuần túy theo số lượng mẫu $p_k = \frac{n_k}{N}$, thuật toán Server thích ứng tính trọng số dựa trên hai nhân tố thực tế: **Chất lượng dữ liệu ($Q_k$)** và **Độ tươi mới thời gian ($F_k$)**:

$$\alpha_k = Q_k \cdot F_k \cdot \frac{n_k}{N}$$

Trong đó:
1. **Chỉ số Chất lượng ($Q_k$)**:
   - Dựa trên độ đầy đủ dữ liệu (tỉ lệ ô quan sát hợp lệ so với tổng khung thời gian), độ tin cậy của TomTom/HERE ($conf \in [0, 1]$), và mức độ ổn định không gian:
   $$Q_k = \text{Completeness}_k \times \overline{\text{Confidence}}_k$$
2. **Chỉ số Độ tươi mới ($F_k$)**:
   - Áp dụng hàm suy giảm hàm mũ theo độ trễ thu thập ($\Delta t_k$ tính bằng phút từ lúc đo đến thời điểm vòng huấn luyện $t$ bắt đầu):
   $$F_k = \exp\left(-\frac{\Delta t_k}{\tau}\right)$$
   *(Với $\tau$ là tham số chu kỳ bán rã, khuyến nghị chọn $\tau = 60$ phút).*
3. **Chuẩn hóa Trọng số Toàn cục**:
   $$w_{t+1} = \sum_{k=1}^K \tilde{\alpha}_k w_k^t \quad \text{với} \quad \tilde{\alpha}_k = \frac{\alpha_k}{\sum_{j=1}^K \alpha_j}$$
4. **Cơ chế Fallback An toàn (Zero-Sum Prevention)**:
   - Nếu xảy ra mất mạng diện rộng khiến $\sum \alpha_k = 0$ hoặc giá trị mẫu bằng 0, Server tự động fallback về trung bình đơn giản (Simple Average) hoặc giữ nguyên trọng số vòng trước, ghi nhận cảnh báo vào log hệ thống.

---

## 2. Đặc thù Dữ liệu & Xử lý Non-IID tại 45 Điểm của Người B

- **Phân loại cấp đường (Functional Road Class - FRC)**:
  - Danh mục của B trải dài từ FRC0 (Cao tốc/Đại lộ như Mai Chí Thọ/Xa lộ Hà Nội) đến FRC4, FRC5 (Đường nội bộ, đường nhánh).
  - *Điểm cần lưu ý*: Các tuyến FRC0–FRC1 có vận tốc thiết kế cao và lưu lượng lớn nhưng ít tắc đường đột ngột; trong khi FRC3–FRC4 tại khu vực Bến Thành (bt_01, bt_05) có mật độ giao cắt dày đặc, thường xuyên ùn ứ vào giờ cao điểm (Peak hours: 7:00–9:00 và 17:00–19:00).
- **Tuyệt đối không nội suy dữ liệu giả (No Synthetic Imputation for Test)**:
  - Khi xuất hiện khoảng trống dữ liệu (gap do mạng hoặc lỗi API), **không tự ý nội suy tuyến tính** trong tập kiểm thử vì sẽ bóp méo phân phối thực tế. Ghi nhận nhãn `missing` và điều chỉnh cửa sổ sliding window tương ứng.
- **Tích hợp Tế bào Thời tiết Open-Meteo**:
  - Mỗi điểm của B đã được ánh xạ vào một mã ô thời tiết (ví dụ: `om_107_1066`, `om_108_1067`).
  - Khi mưa to, tốc độ giao thông giảm mạnh bất kể giờ trong ngày. Cần đảm bảo feature thời tiết được đồng bộ chuẩn xác theo timestamp UTC.

---

## 3. Giao thức Đánh giá & Benchmarking Nghiêm ngặt (Chapter 5 & 6)

### 3.1. Phân chia Thời gian (Temporal Split) — Phòng chống Rò rỉ Thông tin
- Bài toán chuỗi thời gian **bắt buộc chia theo trục thời gian tuyến tính**, không được xáo trộn ngẫu nhiên (Random Shuffle):
  - **Train set**: 07/11/2026 – 14/11/2026 (7 ngày trọn vẹn).
  - **Validation set**: 15/11/2026 – 17/11/2026 (3 ngày cân chỉnh siêu tham số).
  - **Test set**: 18/11/2026 – 20/11/2026 (3 ngày đánh giá độc lập).
- *Quy tắc vàng*: Toàn bộ hyperparameter (learning rate, $\lambda$, proximal $\mu$, decaying factor $\tau$) phải được chốt cứng dựa trên tập validation trước khi chạy một lần duy nhất trên tập test.

### 3.2. Hệ thống Thang đo (Evaluation Metrics)
1. **Macro MAE (Mean Absolute Error theo điểm)**:
   $$\text{Macro-MAE} = \frac{1}{K}\sum_{k=1}^K \text{MAE}_k$$
   *(Đánh giá sự công bằng giữa các client, không để các nút giao nhiều mẫu lấn át).*
2. **Micro MAE (Theo tổng số mẫu)**:
   $$\text{Micro-MAE} = \frac{\sum_{k=1}^K \sum_{i=1}^{N_k} |y_{k,i} - \hat{y}_{k,i}|}{\sum_{k=1}^K N_k}$$
3. **Worst-10% Decile MAE (Độ công bằng / Fairness Metric)**:
   - MAE trung bình của 10% số client có sai số cao nhất.
   - Một thuật toán cá nhân hóa tốt (như Ditto/FedRep) phải giảm được sai số của nhóm khó dự báo này mà không làm suy giảm nhóm dễ.
4. **Chi phí Truyền thông (Communication Footprint)**:
   - Tính toán dung lượng payload tải lên và tải xuống: $\text{Total Bytes} = 2 \times R \times |W| \times \text{clients per round}$.

---

## 4. Tác vụ AWS & Kế hoạch Sao lưu Khẩn cấp (Tránh Thất thoát Dữ liệu)

- **Mốc thời gian tới hạn**: Máy chủ AWS EC2 (`t3.small` tại Sydney) được cấu hình tự động dừng vào ngày **23/11/2026**.
- **Kế hoạch hành động trước 20:00 ngày 22/11/2026**:
  1. Kéo toàn bộ database dump PostGIS (`traffic_observations`, `provider_events`, `osm_road_snapshots`...):
     ```bash
     python infra/aws/export_multisource.py --output data/backup_20261122/
     ```
  2. Tạo bản sao lưu dự phòng thứ 2 (Backup redundancy) lưu tại ổ đĩa ngoài hoặc cloud drive cá nhân.
  3. Tính toán mã băm SHA-256 cho toàn bộ file dữ liệu để đảm bảo tính toàn vẹn khi đưa vào báo cáo nghiệm thu.

---

## 5. Kỹ năng Viết Báo cáo Luận văn & Thuyết minh Đồ án

Khi viết các chương do B phụ trách:
- **Chương 2 (Nghiên cứu liên quan)**: Không chỉ liệt kê bài báo đơn thuần. Cần phân tích thành 3 nhóm chính: (1) Dự báo giao thông truyền thống vs Học sâu, (2) Federated Learning trong giao thông, (3) Các kỹ thuật giải quyết Non-IID và Cá nhân hóa. Làm nổi bật khoảng trống nghiên cứu (Research Gap): Thiếu vắng các nghiên cứu kết hợp dữ liệu đa nguồn thực tế với cơ chế tổng hợp nhận thức độ tươi dữ liệu.
- **Chương 4.3 (Thuật toán Aggregation)**: Trình bày rõ ràng công thức toán, thuật toán dưới dạng mã giả (Pseudocode) chuẩn IEEE, và lý giải tại sao thuật toán đề xuất vượt trội hơn FedAvg thuần túy trong môi trường mạng thực tế.
- **Chương 5 (Giao thức thực nghiệm)**: Mô tả chi tiết môi trường phần cứng (GPU RTX 4060, CPU, RAM), phiên bản thư viện (PyTorch, Flower/Custom FL), các seed ngẫu nhiên sử dụng, để bất kỳ ai cũng có thể tái lập lại kết quả.
- **Chương 6.2 (Kết quả & Thảo luận)**: Luôn đi kèm giá trị Mean $\pm$ Standard Deviation qua 3 seeds độc lập. Không khẳng định "thuật toán tốt hơn" nếu độ lệch chuẩn quá lớn hoặc mức cải thiện dưới 1%.
- **Chương 7 (Kết luận)**: Tóm tắt 3 đóng góp thực chất nhất của đề tài, nêu rõ 2-3 hạn chế khách quan (như giới hạn 45 điểm quan trắc, thời gian thu thập 1 tháng) và định hướng mở rộng (Graph Neural Networks kết hợp FL).
