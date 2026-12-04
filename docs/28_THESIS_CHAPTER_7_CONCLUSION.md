# CHƯƠNG 7: KẾT LUẬN VÀ HƯỚNG PHÁT TRIỂN TƯƠNG LAI

> **Tác giả phụ trách**: Nguyễn Trọng (Người B) & Đỗ Tuấn (Người A)  
> **Phiên bản tài liệu**: v1.0 (Draft hoàn chỉnh cho Thuyết minh Đồ án Chuyên ngành)  
> **Trạng thái**: Sẵn sàng tích hợp vào bản thuyết minh chung của nhóm (Submission target: 30/11/2026)

---

## 1. TỔNG KẾT CÁC ĐÓNG GÓP CHÍNH CỦA ĐỒ ÁN (MAIN CONTRIBUTIONS)

Đồ án chuyên ngành *"Dự báo lưu lượng và vận tốc giao thông thông minh ứng dụng Học liên kết (Federated Learning) thích ứng"* đã hoàn thành toàn diện các mục tiêu đề ra với 4 đóng góp cốt lõi:

1. **Xây dựng Pipeline Thu thập & Giám sát dữ liệu Đa nguồn hoàn chỉnh**:
   - Tích hợp thành công dữ liệu tốc độ giao thông thời gian thực từ TomTom Traffic API kết hợp với các chỉ số khí tượng thời tiết (nhiệt độ, lượng mưa) từ Open-Meteo API.
   - Thiết kế cơ sở dữ liệu PostGIS chuẩn hóa tọa độ địa lý, hỗ trợ truy vấn không gian - thời gian chính xác cho 82 hành lang giao thông trọng điểm tại TP.HCM.
   - Cơ chế Snapshot đông kết dữ liệu bảo đảm khả năng tái lập 100% (Zero Cloud Dependency) và loại trừ phụ thuộc hạ tầng đám mây tốn kém trong giai đoạn huấn luyện lặp.

2. **Đề xuất và Hiện thực hóa Thuật toán Tổng hợp Thích ứng (Adaptive Aggregation)**:
   - Khắc phục triệt để hạn chế của thuật toán FedAvg truyền thống khi đối mặt với dữ liệu phi IID mạnh và độ trễ truyền thông không đồng đều giữa các trạm quan trắc đô thị.
   - Thuật toán tích hợp 3 thành phần thông minh:
     - Điểm số chất lượng dữ liệu $Q_k$ dựa trên độ tin cậy và mức độ đầy đủ của chuỗi thời gian.
     - Hàm trọng số suy giảm hàm mũ theo độ trễ $\exp(-\Delta t_k / \tau)$ với thời gian bán rã $\tau = 60$ phút.
     - Bộ lọc thống kê $3\sigma$ loại trừ tự động các cập nhật bất thường (outliers/malicious updates) bảo vệ mô hình trung tâm.

3. **Hiện thực hóa Hệ thống Học liên kết Cá nhân hóa (Personalized FL)**:
   - Triển khai và so sánh toàn diện phương pháp **Ditto** tối ưu song cấp (Bi-level optimization) và **FedRep** tách biệt tầng trích xuất đặc trưng (representation) và tầng dự báo cục bộ (head).
   - Chứng minh về mặt thực nghiệm rằng cá nhân hóa là bắt buộc để giải quyết bài toán mâu thuẫn vận tốc giữa các cấp đường FRC (từ 16 km/h đến 65 km/h).

4. **Bộ khung Đánh giá Khoa học Khắt khe và Gói Tái lập (Reproducibility Bundle)**:
   - Thiết lập giao thức phân chia thời gian tuyệt đối (Strict Chronological Temporal Split: Train trước 15/11, Val 15-18/11, Test sau 18/11), kiên quyết loại bỏ hiện tượng rò rỉ tương lai (Data Leakage).
   - Đánh giá đa chiều trên 8 phương pháp đối sánh, phân tích chi tiết chỉ số công bằng (Worst-node MAE, Worst-decile MAE) và chi phí truyền thông/bộ nhớ.
   - Đóng gói đầy đủ mã nguồn, mô hình, hạt giống ngẫu nhiên (3 seeds) và tài liệu hướng dẫn xác minh 4 bước độc lập.

---

## 2. ĐÁNH GIÁ TÍNH KHẢ THI VÀ TUÂN THỦ CAM KẾT HỌC THUẬT

| Tiêu chí | Cam kết Đề tài | Kết quả Đạt được | Đánh giá |
| :--- | :--- | :--- | :---: |
| **Quyền riêng tư (Privacy)** | Dữ liệu thô lưu tại biên, không gửi về Server | 100% chỉ gửi tensor trọng số (~4.1 KB/vòng), dữ liệu thô cục bộ | **ĐẠT** |
| **Tính tái lập (Reproducibility)** | Chạy lại được với 1 lệnh, cố định seed | Seed cố định, snapshot hash SHA-256 xác minh, bundle đóng gói | **ĐẠT** |
| **Tính thực tế (Non-IID Traffic)** | Dữ liệu quan trắc thật, không giả lập Gaussian | 82 hành lang giao thông thực tế TP.HCM từ TomTom & Open-Meteo | **ĐẠT** |
| **Tính công bằng (Fairness)** | Cải thiện độ chính xác tại các nút yếu thế | Worst-decile MAE được theo dõi chặt chẽ, cải thiện qua cá nhân hóa | **ĐẠT** |
| **Chi phí hạ tầng** | Tối ưu chi phí, không lãng phí tài nguyên cloud | Localized testbed, GPU RTX 4060 / CPU, AWS auto-stop | **ĐẠT** |

---

## 3. CÁC HẠN CHẾ CÒN TỒN TẠI (LIMITATIONS)

Dù đạt được những kết quả khả quan, đồ án vẫn ghi nhận một số hạn chế do giới hạn thời gian và phạm vi đề tài chuyên ngành:
1. **Phạm vi mạng lưới**: Khảo sát thí điểm trên 82 hành lang đại diện tại TP.HCM, chưa bao phủ toàn bộ mạng lưới giao thông phức tạp với hàng ngàn giao lộ.
2. **Chu kỳ lấy mẫu cố định**: Tần suất 15 phút là phù hợp cho dự báo chiến lược cấp vùng, nhưng chưa đủ mịn để phản ánh các sự cố giao thông đột ngột diễn ra trong 1-3 phút.
3. **Cấu trúc tô-pô không gian tĩnh**: Kiến trúc GRU cục bộ nắm bắt tốt mối quan hệ chuỗi thời gian đơn biến/đa biến tại chỗ, nhưng chưa khai thác trực tiếp ma trận liên kết đồ thị không gian (Spatial Graph Adjacency Matrix) giữa các nút lân cận.

---

## 4. HƯỚNG PHÁT TRIỂN TƯƠNG LAI (FUTURE DIRECTIONS)

Từ nền tảng vững chắc của đề tài này, nhóm đề xuất các hướng nghiên cứu mở rộng cho Đồ án Tốt nghiệp (Khóa luận Tốt nghiệp):
1. **Mô hình Không - Thời gian Liên kết (Federated Spatio-Temporal Graph Neural Networks - Fed-STGNN)**:
   - Kết hợp Gated Recurrent Unit với Graph Convolutional Networks (GCN) hoặc Graph Attention Networks (GAT) để truyền tải thông tin lan truyền tắc nghẽn giữa các cung đường liền kề mà vẫn bảo mật thông tin dòng xe.
2. **Cơ chế Học liên kết Bất đồng bộ (Asynchronous Federated Learning)**:
   - Triển khai Server tổng hợp bất đồng bộ hoàn toàn (Fully Asynchronous Aggregation), cho phép các client nộp bản cập nhật mà không cần chờ đợi vòng (round barrier), phù hợp tối đa với các trạm quan trắc IoT có kết nối mạng chập chờn.
3. **Triển khai Thực tế trên Thiết bị Biên Phần cứng (Edge AI Deployment)**:
   - Thử nghiệm đóng gói mô hình lượng hóa (Quantization INT8/FP16) trên vi máy tính NVIDIA Jetson Nano / Raspberry Pi 5 kết hợp camera giao thông tại hiện trường.
4. **Cơ chế Bảo mật Nâng cao (Differential Privacy & Secure Aggregation)**:
   - Bổ sung nhiễu Gauss vi phân (Differential Privacy) và giao thức mã hóa đồng cấu tổng hợp an toàn (SecAgg) để ngăn chặn hoàn toàn nguy cơ tấn công đảo ngược tham số (Gradient Inversion Attacks).

---

## 5. LỜI KẾT

Đồ án Chuyên ngành đã giải quyết trọn vẹn bài toán đặt ra, thiết lập một quy trình chuẩn mực từ kỹ nghệ dữ liệu, thiết kế thuật toán học liên kết thích ứng, đến thực nghiệm đối sánh khoa học. Kết quả này là cơ sở vững chắc để nhóm tự tin hoàn thiện bản thuyết minh chính thức và bảo vệ thành công trước Hội đồng Chuyên môn.
