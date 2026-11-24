# TỔNG QUAN TÀI LIỆU LIÊN QUAN & MA TRẬN PHÂN TÍCH SO SÁNH (RELATED WORK & GAP ANALYSIS)

> **Mã tài liệu**: `docs/25_RELATED_WORK_MATRIX_C2.md`  
> **Người thực hiện**: Người B (Server & Đánh giá)  
> **Phần báo cáo tương ứng**: Chương 2 (Tổng quan Nghiên cứu Liên quan)  
> **Mục tiêu**: Hệ thống hóa các công trình nghiên cứu tiền đề, phân tích ưu nhược điểm, và chỉ rõ Khoảng trống Nghiên cứu (Research Gap) mà Đồ án Chuyên ngành giải quyết.

---

## 1. Bối cảnh Nghiên cứu: Dự báo Giao thông trong Kỷ nguyên Phân tán

Bài toán dự báo lưu lượng và tốc độ giao thông (Traffic Flow & Speed Forecasting) đóng vai trò xương sống trong các hệ thống Giao thông Thông minh (Intelligent Transportation Systems - ITS). Trong nhiều thập kỷ qua, các phương pháp dự báo đã trải qua 3 giai đoạn tiến hóa chính:

1. **Phương pháp Thống kê Truyền thống**:
   - Tiêu biểu: ARIMA, SARIMA, Kalman Filter, Vector Auto-Regression (VAR).
   - *Ưu điểm*: Nhanh, có cơ sở toán học xác suất chặt chẽ.
   - *Hạn chế*: Giả định dữ liệu dừng (stationary), hoàn toàn bất lực trước tính phi tuyến và mối tương quan không gian phức tạp của mạng lưới đô thị.
2. **Phương pháp Học sâu Tập trung (Centralized Deep Learning)**:
   - Tiêu biểu: GRU, LSTM, Spatio-Temporal Graph Convolutional Networks (ST-GCN, DCRNN, Graph WaveNet).
   - *Ưu điểm*: Nắm bắt xuất sắc sự phụ thuộc không gian - thời gian phi tuyến.
   - *Hạn chế chí mạng*: Yêu cầu gom toàn bộ dữ liệu giao thông của các công ty vận tải, camera giám sát, thiết bị GPS về một máy chủ trung tâm. Điều này vi phạm nghiêm trọng **quy định về quyền riêng tư dữ liệu (GDPR)**, nguy cơ lộ lọt bí mật kinh doanh, và đối mặt với nút thắt cổ chai về băng thông truyền tải dữ liệu khổng lồ.
3. **Học liên kết (Federated Learning - FL)**:
   - Ra đời như một mô thức huấn luyện phân tán bảo vệ quyền riêng tư: Dữ liệu thô được giữ nguyên tại các nút cục bộ (Client), chỉ có trọng số mô hình hoặc gradient được truyền về máy chủ trung tâm (Server).

---

## 2. Ma trận Đối sánh Các Phương pháp Học Liên kết (FL Algorithms Comparison Matrix)

Dưới đây là ma trận phân tích chi tiết các thuật toán FL kinh điển và hiện đại khi áp dụng vào miền dữ liệu giao thông:

| Thuật toán | Năm đề xuất | Cơ chế hoạt động chính | Khả năng xử lý Non-IID | Cá nhân hóa (Personalization) | Chi phí Truyền thông | Hạn chế khi áp dụng vào Giao thông |
|:---|:---:|:---|:---:|:---:|:---:|:---|
| **FedAvg** (McMahan et al.) | 2017 | Trung bình trọng số theo số lượng mẫu | Kém (Bị trôi dạt mô hình / Client Drift) | Không (1 mô hình chung cho mọi nút) | $O(\|W\|)$ | Vận tốc ở các nút giao khác nhau hoàn toàn về phân phối; mô hình chung có sai số rất lớn tại các nút giao cá biệt. |
| **FedProx** (Li et al.) | 2020 | Bổ sung số hạng phạt $\frac{\mu}{2}\|w - w_t\|^2$ vào hàm mất mát | Trung bình | Không | $O(\|W\|)$ | Giảm trôi dạt nhưng không giải quyết được nhu cầu dự báo chuyên biệt của từng cung đường. |
| **SCAFFOLD** (Karimireddy et al.) | 2020 | Dùng biến điều khiển (Control Variates) để hiệu chỉnh gradient | Tốt | Không | $2 \times O(\|W\|)$ (Gấp đôi băng thông) | Chi phí truyền thông lớn khi số lượng tham số tăng; vẫn chỉ tối ưu cho một nghiệm toàn cục. |
| **FedPer / FedRep** (Collins et al.) | 2021 | Tách mạng: Shared Base/Backbone + Private Head | Tốt | Có (Head riêng cho mỗi client) | Giảm nhẹ (Chỉ gửi Base) | Chưa có cơ chế đánh giá độ tin cậy của dữ liệu; các client có dữ liệu rác vẫn ảnh hưởng đến Base. |
| **Ditto** (Li et al.) | 2021 | Tối ưu hóa hàm mục tiêu kép: Global loss + Regularized Local loss | Rất tốt | Có (Mỗi client có mô hình $v_k$ riêng) | $O(\|W\|)$ | $\lambda$ cố định cho mọi client; chưa tận dụng được ngữ cảnh không gian và thời tiết của mạng lưới. |
| **Giải pháp của Đồ án (Proposed)** | **2026** | **Ditto kết hợp Adaptive Aggregation (Quality + Freshness + Weather Context)** | **Xuất sắc** | **Có (Cá nhân hóa thích ứng theo nút giao)** | **Tối ưu $O(\|W_{\text{base}}\|)$** | **Cần hệ thống giám sát metadata thời gian thực chặt chẽ trên Server.** |

---

## 3. Khoảng trống Nghiên cứu (Research Gap)

Qua khảo cứu sâu rộng các tài liệu học thuật quốc tế (IEEE Transactions on Intelligent Transportation Systems, ACM KDD, NeurIPS), nhóm nghiên cứu xác định **3 khoảng trống lớn** mà các nghiên cứu trước đây chưa giải quyết thấu đáo:

1. **Giả định phi thực tế về tính đồng nhất của hạ tầng cảm biến (Quality Blindness)**:
   - Các công trình FL hiện tại hầu hết thử nghiệm trên các tập dữ liệu đóng, sạch sẽ như METR-LA, PeMS-BAY. Trong thực tế, các nguồn dữ liệu giao thông thương mại (TomTom, HERE) luôn đi kèm sai số cảm biến, sự cố API, và mức độ tin cậy trồi sụt theo thời gian. Chưa có công trình nào đưa chỉ số chất lượng cảm biến vào làm trọng số tổng hợp FL.
2. **Bỏ qua yếu tố Độ tươi mới của dữ liệu chuỗi thời gian (Freshness Stableness)**:
   - Các thuật toán tổng hợp truyền thống coi các bản cập nhật có giá trị ngang nhau bất kể dữ liệu được thu thập cách đó 15 phút hay 2 giờ. Trong giao thông, thông tin tắc đường của 1 giờ trước hoàn toàn có thể trở thành "thông tin rác" ở thời điểm hiện tại.
3. **Sự thiếu vắng dữ liệu đa nguồn kết hợp bối cảnh thời tiết tại các nước đang phát triển**:
   - Gần như toàn bộ các bài báo đều thực hiện tại Mỹ, Châu Âu hoặc Trung Quốc. Rất hiếm nghiên cứu triển khai FL trên dữ liệu giao thông hỗn hợp xe máy/ô tô phức tạp tại Việt Nam (cụ thể là TP.HCM) có bổ sung ngữ cảnh thời tiết nhiệt đới gió mùa.

---

## 4. Đóng góp Khoa học của Đề tài (Scientific Contributions)

Đồ án chuyên ngành tập trung giải quyết trọn vẹn các khoảng trống trên thông qua các đóng góp cụ thể:
1. **Về mặt Dữ liệu & Hệ thống**: Thiết lập pipeline thu thập tự động 24/7 dữ liệu giao thông đa nguồn thực tế (TomTom + HERE + OSM + Open-Meteo) lưu trữ trên PostgreSQL/PostGIS tại 90 điểm nút trọng điểm TP.HCM.
2. **Về mặt Thuật toán**:
   - Đề xuất thuật toán **Adaptive Aggregation** trên Server: Lần đầu tiên tích hợp chỉ số chất lượng dữ liệu ($Q_k$) và hệ số suy giảm độ tươi mới theo hàm mũ ($F_k$) vào quá trình tổng hợp trọng số.
   - Kết hợp thuật toán cá nhân hóa **Ditto** để đảm bảo vừa tận dụng tri thức không gian toàn mạng, vừa giữ được tính đặc thù của từng tuyến đường.
3. **Về mặt Đánh giá & Khả năng Tái lập**: Xây dựng bộ giao thức đánh giá toàn diện (Macro-MAE, Worst-10% Decile, Chi phí truyền thông) trên 3 seeds độc lập, cung cấp đầy đủ mã nguồn và artifact tái lập 100%.
