# BẢN ĐỒ ÁNH XẠ ĐẦU VIỆC SANG MÃ NGUỒN (TASKS TO CODEBASE MAPPING)

> **Mã tài liệu**: `mapping/02_TASKS_TO_CODEBASE_MAPPING.md`  
> **Người thực hiện**: Trọng (Server & Đánh giá)  
> **Mục tiêu**: Ánh xạ chi tiết từng task trong kế hoạch (WBS) đến đúng file code, file cấu hình, file kiểm thử và tài liệu thuyết minh.

---

## 1. Ma trận Ánh xạ Đầu việc của Trọng (Server & Đánh giá)

| Mã Task | Tên Đầu việc | File Code / Script Phụ trách | File Cấu hình / Data | Unit Test kiểm tra | Thuyết minh Kỹ thuật | Artifact Nghiệm thu |
|:---:|:---|:---|:---|:---|:---|:---|
| **P01** | Chuẩn bị bản chia 45–45 & hồ sơ điểm | `data/scripts/plan_tomtom_extra_groups.py` | `data/plans/ownership_90_v1/`, `plan/tasks_person_b.md` | `tests/test_tomtom_budget.py` | `docs/08_TOMTOM_COLLECTION_PLAN.md` | Manifest 90 ID, 41 key mỗi bên |
| **B01** | Audit 45 điểm của B, Exporter & Temporal Split | `src/data/quality.py`, `src/data/traffic.py` | `configs/comparison_pilot.json` | `tests/test_traffic_windows.py` | `docs/03_DATA_SCHEMA.md` | `profiles_B.csv`, `manifest.json` |
| **B02** | Viết khung C2 và C5 | — | — | — | `docs/25_RELATED_WORK_MATRIX_C2.md`, `docs/24_EXPERIMENTAL_PROTOCOL_C5.md` | Đề cương đánh giá, ma trận paper |
| **G01** | Chốt giao diện ghép Client/Server v1 | `src/fl/server.py`, `src/fl/client.py` | `configs/fedavg_smoke.yaml` | `tests/test_comparison_math.py` | `plan/tasks_person_b.md` | Interface v1, Runner pilot 1 client |
| **B03** | Hoàn thiện Runner, Metrics & Checkpoints | `experiments/run_comparison.py`, `src/metrics/evaluation.py` | `configs/comparison_pilot.json` | `tests/test_comparison_math.py` | `docs/14_EXPERIMENT_REPORTS.md` | Runner đối sánh, log byte truyền thông |
| **B04** | Cài đặt & Kiểm thử SCAFFOLD Baseline | `src/fl/strategies/scaffold.py` | `configs/baseline_fedavg.yaml` | `tests/test_scaffold.py` | `docs/25_RELATED_WORK_MATRIX_C2.md` | Module SCAFFOLD có control variates |
| **B05** | Viết chi tiết C2 & C5 (Baseline, MAE, Worst-node) | — | — | — | `docs/24_EXPERIMENTAL_PROTOCOL_C5.md`, `docs/25_RELATED_WORK_MATRIX_C2.md` | Bản nháp C2 & C5 hoàn chỉnh |
| **G02** | Tích hợp Baseline v1, Chốt tập train pre-15/11 | `experiments/comparison_worker.py` | `data/raw/tomtom_report_snapshot.csv` | `tests/test_traffic_windows.py` | `docs/11_REAL_TOMTOM_TRAINING.md` | Log chạy pilot 1 seed trên tập train |
| **B06** | Xây dựng Adaptive Aggregation (Quality + Freshness) | `src/fl/server.py` | `configs/exp_adaptive.yaml` | `tests/test_adaptive_aggregation.py` | `docs/23_SERVER_AGGREGATION_SPEC.md` | Module Adaptive Aggregation bật/tắt |
| **V01** | Rà soát Train/Val split, Leakage check | `src/data/quality.py` | `data/raw/manifest.json` | `tests/test_traffic_windows.py` | `docs/24_EXPERIMENTAL_PROTOCOL_C5.md` | Báo cáo kiểm tra chống rò rỉ dữ liệu |
| **G03** | Khóa cấu hình 4 kịch bản đối đầu | `experiments/run_comparison.py` | `configs/comparison_full.json` | `tests/test_comparison_math.py` | `docs/24_EXPERIMENTAL_PROTOCOL_C5.md` | 4 config: Ditto, $\lambda$ động, Adapt, Full |
| **B07** | Chạy Benchmark & Ablation 3 seeds | `experiments/run_comparison.py` | `configs/comparison_pilot.json` | `tests/test_comparison_math.py` | `docs/24_EXPERIMENTAL_PROTOCOL_C5.md` | Bảng số liệu MAE/RMSE/Worst-10% |
| **B08** | Viết phần Aggregation C4.3, C5 & C6.2 | — | — | — | `docs/23_SERVER_AGGREGATION_SPEC.md`, Báo cáo | Bảng kết quả thực nghiệm có số thật |
| **G04** | Sao lưu dữ liệu khẩn cấp từ AWS EC2 về Local | `infra/aws/export_multisource.py` | AWS S3 / EC2 PostGIS | Hash SHA-256 đối chiếu | `docs/16_HERE_WATCHER.md` | 2 bản backup độc lập tại local |
| **B09** | Phân tích thống kê Mean $\pm$ SD & Chi phí | `experiments/export_obsidian_report.py` | `results/` | — | Báo cáo Chương 6.2 | Bảng so sánh phương sai qua 3 seeds |
| **B10** | Hoàn thiện C2, C4.3, C5, C6.2 và dự thảo C7 | — | — | — | Báo cáo Luận văn | Toàn bộ các chương do Trọng phụ trách |
| **G05** | Đọc phản biện chéo & Xuất PDF v0.9 | — | LaTeX / Markdown compiler | — | `plan/tasks_person_b.md` | Báo cáo hoàn chỉnh PDF v0.9 |
| **B11** | Rà soát Reproducibility Bundle & Model Card | `reproduce_all.py`, `model_card.md` | `requirements.txt`, `configs/` | Toàn bộ test suite | `docs/26_REPRODUCIBILITY_AND_PACKAGING_B11.md` | Gói tái lập độc lập 100% |
| **G06** | Nghiệm thu & Nộp Đồ án Chuyên ngành | — | — | — | `plan/myself/checkpoints.md` | Nộp PDF + Source code trước 18:00 |
