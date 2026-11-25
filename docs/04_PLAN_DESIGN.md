# Plan & Design — Adaptive & Personalized FL cho Traffic Forecasting

## 1. Mục tiêu

Xây dựng FL framework mô phỏng non-IID traffic, baseline FedAvg/FedProx/SCAFFOLD/FedRep/Ditto, rồi đề xuất Adaptive Aggregation có trọng số theo heterogeneity/freshness/reliability.

## 2. Luồng hệ thống

1. Xuất snapshot nguồn vào `data/raw`.
2. Làm sạch, tạo cửa sổ và chia theo client và thời gian bằng loader.
3. `run_experiment.py` load YAML -> Flower simulation (server.py/client.py)
4. Strategy (`src/fl/strategies/*`) thực hiện aggregation
5. Log metrics -> `results/` + wandb

## 3. Kiến trúc

- `src/models/backbone.py`: ST-GCN / DCRNN
- `src/metrics/*`: tính trọng số adaptive
- `src/fl/strategies/adaptive.py` (sẽ thêm): weighted aggregation

## 4. Roadmap

Giai đoạn 1: repo, data, metrics, FL sim, baseline
Giai đoạn 2: adaptive aggregation + experiments + báo cáo

Xem [mẫu thiết kế kiến trúc](templates/04_PLAN_DESIGN.md.rule_example).
