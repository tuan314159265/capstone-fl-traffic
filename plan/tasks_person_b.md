# KẾ HOẠCH & ĐẦU VIỆC CHI TIẾT DÀNH CHO TRỌNG (SERVER & ĐÁNH GIÁ)

> **Dự án**: Capstone: Adaptive & Personalized Federated Learning cho Traffic Forecasting  
> **Thành viên nghiên cứu**:
> - **Tuấn (Người A)**: Client & Cá nhân hóa (Personalized FL, Ditto local state, $\lambda_k$ động, C1, C3, C4.1-C4.2, C6.1).
> - **Trọng (Người B)**: Server & Đánh giá (Adaptive Aggregation, SCAFFOLD baseline, Runner/Metrics/Checkpoints, Benchmarking 3-seed, Đóng gói tái lập, C2, C4.3, C5, C6.2, C7).
> **Giai đoạn**: 06/11/2026 – 30/11/2026  
> **Nhánh Git chuyên nghiệp**: `feat/adaptive-aggregation-eval`  
> **Sở hữu dữ liệu**: 45 query points / 41 segment keys ứng viên tại TP.HCM.

---

## 1. Bảng Phân bổ 45 Query Points của Trọng

| STT | Point ID | Tên điểm | Nhóm thu | FRC (Cấp đường) | Ô Weather (Open-Meteo) | Segment Key ứng viên |
|:---:|:---|:---|:---:|:---:|:---:|:---|
| 1 | `bt_01:road_point_candidate_01` | Ben Thanh vicinity sample 01 | ben_thanh | FRC3 | `om_107_1066` | `85268cfb28...` |
| 2 | `bt_05:road_point_candidate_05` | Ben Thanh vicinity sample 05 | ben_thanh | FRC4 | `om_107_1066` | `4a232bbe84...` |
| 3 | `bt_06:road_point_candidate_06` | Ben Thanh vicinity sample 06 | ben_thanh | FRC2 | `om_107_1067` | `b29d81305b...` |
| 4 | `bt_07:road_point_candidate_07` | Ben Thanh vicinity sample 07 | ben_thanh | FRC2 | `om_107_1067` | `b29d81305b...` |
| 5 | `bt_08:road_point_candidate_08` | Ben Thanh vicinity sample 08 | ben_thanh | FRC2 | `om_107_1067` | `39c942e0d5...` |
| 6 | `bt_11:road_point_candidate_11` | Ben Thanh vicinity sample 11 | ben_thanh | FRC2 | `om_107_1066` | `b29d81305b...` |
| 7 | `bt_12:road_point_candidate_12` | Ben Thanh vicinity sample 12 | ben_thanh | FRC2 | `om_107_1066` | `39c942e0d5...` |
| 8 | `bt_15:road_point_candidate_15` | Ben Thanh vicinity sample 15 | ben_thanh | FRC2 | `om_107_1066` | `b29d81305b...` |
| 9 | `te1_01:road_point` | HCMC bổ sung D01 | extra_1 | FRC2 | `om_107_1067` | `0ea75d1ff7...` |
| 10 | `te1_02:road_point` | HCMC bổ sung D02 | extra_1 | FRC3 | `om_107_1066` | `f5bf036f40...` |
| 11 | `te1_07:road_point` | HCMC bổ sung D07 | extra_1 | FRC4 | `om_107_1067` | `1138e7c964...` |
| 12 | `te1_08:road_point` | HCMC bổ sung D08 | extra_1 | FRC0 | `om_106_1068` | `9a98675502...` |
| 13 | `te1_09:road_point` | HCMC bổ sung D09 | extra_1 | FRC1 | `om_109_1065` | `c11c1e8770...` |
| 14 | `te1_11:road_point` | HCMC bổ sung D11 | extra_1 | FRC4 | `om_106_1065` | `7350d06d25...` |
| 15 | `te1_12:road_point` | HCMC bổ sung D12 | extra_1 | FRC3 | `om_108_1066` | `8f00b13613...` |
| 16 | `te2_02:road_point` | HCMC bổ sung E02 | extra_2 | FRC3 | `om_107_1066` | `9b3a45b3ce...` |
| 17 | `te2_04:road_point` | HCMC bổ sung E04 | extra_2 | FRC4 | `om_106_1065` | `ffa6d3564f...` |
| 18 | `te2_06:road_point` | HCMC bổ sung E06 | extra_2 | FRC1 | `om_108_1066` | `9ecaa443cb...` |
| 19 | `te2_07:road_point` | HCMC bổ sung E07 | extra_2 | FRC2 | `om_109_1068` | `329a8729bc...` |
| 20 | `te2_09:road_point` | HCMC bổ sung E09 | extra_2 | FRC1 | `om_107_1067` | `57d8494514...` |
| 21 | `te2_14:road_point` | HCMC bổ sung E14 | extra_2 | FRC3 | `om_107_1065` | `98d93e287a...` |
| 22 | `te2_15:road_point` | HCMC bổ sung E15 | extra_2 | FRC1 | `om_108_1068` | `8dc9eba24c...` |
| 23 | `te3_01:road_point` | HCMC bổ sung F01 | extra_3 | FRC4 | `om_107_1066` | `a738b31f06...` |
| 24 | `te3_04:road_point` | HCMC bổ sung F04 | extra_3 | FRC3 | `om_107_1067` | `41de2b3218...` |
| 25 | `te3_05:road_point` | HCMC bổ sung F05 | extra_3 | FRC4 | `om_108_1068` | `15957043ac...` |
| 26 | `te3_06:road_point` | HCMC bổ sung F06 | extra_3 | FRC4 | `om_109_1066` | `359f4fcd4b...` |
| 27 | `te3_10:road_point` | HCMC bổ sung F10 | extra_3 | FRC4 | `om_109_1068` | `e82dd2c845...` |
| 28 | `te3_12:road_point` | HCMC bổ sung F12 | extra_3 | FRC2 | `om_108_1067` | `57d4f200d6...` |
| 29 | `te3_13:road_point` | HCMC bổ sung F13 | extra_3 | FRC3 | `om_107_1067` | `d18b3a7f6b...` |
| 30 | `te3_14:road_point` | HCMC bổ sung F14 | extra_3 | FRC4 | `om_107_1068` | `e0e47c3e45...` |
| 31 | `traffic_01:road_point` | HCMC traffic cohort point 01 | traffic | FRC2 | `om_107_1066` | `b4b6396b2e...` |
| 32 | `traffic_02:road_point` | HCMC traffic cohort point 02 | traffic | FRC4 | `om_107_1066` | `a041080bb3...` |
| 33 | `traffic_05:road_point` | HCMC traffic cohort point 05 | traffic | FRC2 | `om_108_1066` | `60dc06e298...` |
| 34 | `traffic_08:road_point` | HCMC traffic cohort point 08 | traffic | FRC3 | `om_107_1066` | `ffad03adc0...` |
| 35 | `traffic_09:road_point` | HCMC traffic cohort point 09 | traffic | FRC4 | `om_107_1067` | `c1ce8e6111...` |
| 36 | `traffic_12:road_point` | HCMC traffic cohort point 12 | traffic | FRC2 | `om_108_1066` | `d2695be38b...` |
| 37 | `traffic_13:road_point` | HCMC traffic cohort point 13 | traffic | FRC2 | `om_108_1067` | `0fcd1c4ca5...` |
| 38 | `traffic_15:road_point` | HCMC traffic cohort point 15 | traffic | FRC4 | `om_107_1066` | `2dd58cb9ae...` |
| 39 | `tf_04:road_point` | HCMC flow cohort point 04 | traffic_flow | FRC1 | `om_106_1065` | `fb2d7492f8...` |
| 40 | `tf_07:road_point` | HCMC flow cohort point 07 | traffic_flow | FRC4 | `om_107_1066` | `37f3f5217f...` |
| 41 | `tf_08:road_point` | HCMC flow cohort point 08 | traffic_flow | FRC2 | `om_108_1068` | `4784ffcbfa...` |
| 42 | `tf_10:road_point` | HCMC flow cohort point 10 | traffic_flow | FRC4 | `om_107_1067` | `49bfcfbed6...` |
| 43 | `tf_12:road_point` | HCMC flow cohort point 12 | traffic_flow | FRC5 | `om_108_1066` | `bf5036e414...` |
| 44 | `tf_14:road_point` | HCMC flow cohort point 14 | traffic_flow | FRC1 | `om_106_1066` | `de09507dbe...` |
| 45 | `tf_15:road_point` | HCMC flow cohort point 15 | traffic_flow | FRC3 | `om_108_1067` | `5bf6c334f6...` |

---

## 2. Danh mục Công việc Của Người B (WBS & Deadlines)

### Giai đoạn T0 (06/11 – 08/11/2026): Dữ liệu & Giao diện Ghép
- [x] **P01 [A+B]**: Chuẩn bị bản chia đề xuất 45–45 điểm; phân bổ danh sách alias cùng một người sở hữu.
  - *Đầu ra*: 90 query point IDs, mỗi bên 41 segment key ứng viên (`data/plans/ownership_90_v1/`).
- [x] **B01 [Trọng]**: Audit 45 điểm của Trọng; chuẩn bị exporter snapshot và pipeline phân chia thời gian (train/val/test split).
  - *Đầu ra*: Hồ sơ sơ bộ 41 key B (`plan/myself/profiles_B.csv`), `manifest.json`.
  - *Tiêu chí*: Đồng nhất schema với A, khử trùng lặp `segment-slot`, không để dữ liệu test rò rỉ vào train.
- [x] **B02 [Trọng]**: Viết khung Chương 2 (C2: Nghiên cứu liên quan) và Chương 5 (C5: Giao thức thực nghiệm, metrics).
  - *Đầu ra*: Ma trận paper/phương pháp FL (`docs/25_RELATED_WORK_MATRIX_C2.md`) và đề cương đánh giá hoàn chỉnh (`docs/24_EXPERIMENTAL_PROTOCOL_C5.md`).
- [ ] **G01 [A+B]**: Chốt giao diện kết nối chung giữa Client và Server (`Giao diện ghép v1`).
  - *Đầu ra*: Interface v1, manifest chung, 1 client giả lập chạy qua runner.

### Giai đoạn T1 (09/11 – 15/11/2026): Baseline & Hoàn thiện Runner
- [x] **B03 [Trọng]**: Hoàn thiện bộ runner, hệ thống tính toán metrics và quản lý checkpoint; ghép profile B theo schema chung.
  - *Đầu ra*: Runner so sánh trên cùng snapshot/client/seed; log kích thước truyền thông (bytes) và số bước train.
- [x] **B04 [Trọng]**: Cài đặt và kiểm chứng thuật toán **SCAFFOLD**; tích hợp vào runner so sánh baseline.
  - *Đầu ra*: Baseline SCAFFOLD (`src/fl/strategies/scaffold.py`) và bộ kiểm thử control variates (`tests/test_scaffold.py` passed 100%).
- [x] **B05 [Trọng]**: Viết nội dung chi tiết C2 và C5: baseline, temporal split, các thang đo MAE/Worst-node/Chi phí truyền thông.
  - *Đầu ra*: Bản nháp hoàn thiện Related Work và Thiết kế thí nghiệm (`docs/24_EXPERIMENTAL_PROTOCOL_C5.md`, `docs/25_RELATED_WORK_MATRIX_C2.md`).
- [ ] **G02 [A+B]**: Tích hợp baseline toàn diện; chốt tập train đã thu thập được tính đến trước ngày 15/11.
  - *Đầu ra*: Baseline tích hợp v1 và log chạy pilot 1 seed trên tập train/val sẵn có.

### Giai đoạn T2 (16/11 – 22/11/2026): Adaptive Aggregation & Benchmark
- [x] **B06 [Trọng]**: Xây dựng thuật toán tổng hợp thích ứng trên Server (kết hợp Chất lượng dữ liệu & Độ tươi mới thời gian: Quality + Freshness weight); mô phỏng mạng trễ và dropout có seed.
  - *Đầu ra*: Module Global Aggregation thích ứng (`src/fl/strategies/adaptive_aggregation.py`, `tests/test_adaptive_aggregation.py`).
- [ ] **V01 [A+B]**: Rà soát, xác thực tập train/validation, danh sách client hợp lệ và luồng xử lý feature trước khi freeze.
  - *Đầu ra*: Manifest train/validation v1; văn bản hóa lý do loại node; kiểm tra triệt để leakage.
- [ ] **G03 [A+B]**: Khóa thiết kế thuật toán và cấu hình trước khi mở tập test.
  - *Đầu ra*: 4 kịch bản thực nghiệm đối đầu: (1) FedAvg/Ditto chuẩn, (2) $\lambda$ động, (3) Aggregation động, (4) Kết hợp cả hai.
- [ ] **B07 [B]**: Freeze snapshot test; thực thi toàn bộ benchmark & ablation study trên 3 seeds với cơ chế timeout bảo vệ.
  - *Đầu ra*: Bảng số liệu metrics, đường cong hội tụ, checkpoints, chi phí truyền thông, log phân tích lỗi.
- [ ] **B08 [B]**: Viết phần phương pháp Aggregation (C4.3), cập nhật kết quả thực nghiệm C5 và bảng tổng hợp C6.2.
- [ ] **G04 [A+B]** *(TỐI QUAN TRỌNG)*: **Trước 20:00 ngày 22/11/2026**: Tải toàn bộ database, snapshot, raw files, logs và reports từ EC2 về máy local (do EC2 tự dừng ngày 23/11).
  - *Đầu ra*: 2 bản sao lưu độc lập, mã băm SHA-256 đối chiếu khớp 100%.

### Giai đoạn T3 (23/11 – 29/11/2026): Phân tích & Hợp nhất Báo cáo
- [ ] **B09 [B]**: Phân tích thống kê: Mean $\pm$ SD qua 3 seeds, chi phí truyền thông, worst-10% decile và ablation study về độ trễ mạng.
  - *Đầu ra*: Bảng số liệu đối sánh chi tiết, xác định rõ các giới hạn nếu thiếu mẫu.
- [ ] **B10 [B]**: Hoàn thiện toàn bộ các chương phụ trách: C2, C4.3, C5, C6.2 và dự thảo C7 (Kết luận & Hướng phát triển).
- [ ] **G05 [A+B]**: Đọc phản biện chéo, hợp nhất báo cáo, chuẩn hóa bảng biểu và xuất bản PDF v0.9 (hạn 29/11).

### Giai đoạn T4 (30/11/2026): Nghiệm thu & Đóng gói Tái lập
- [ ] **B11 [B]**: Rà soát bộ cấu hình, README, Model Card, mã nguồn và script tái lập kết quả từ artifact backup; xuất bản PDF cuối cùng.
  - *Đầu ra*: Gói tái lập độc lập (Reproducibility Bundle) không phụ thuộc vào server AWS.
- [ ] **G06 [A+B]**: Bàn giao toàn bộ đồ án chuyên ngành trước 18:00 ngày 30/11/2026.

---

## 3. Quy ước Kỹ thuật Cốt lõi của Nhánh `feat/person-b-server-eval`
1. Mọi commit phải tuân thủ chuẩn commit message: `[feat]`, `[fix]`, `[docs]`, `[refactor]`.
2. Không lưu trữ API keys, passwords hay credentials trong commit.
3. Cập nhật tiến độ vào `plan/myself/checkpoints.md` mỗi khi hoàn thành một đầu việc có mã `Bxx` hoặc `Gxx`.
