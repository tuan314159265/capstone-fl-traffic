# Project Structure — capstone-fl-traffic

```
capstone-fl-traffic/
├── configs/                        # YAML/JSON cho từng experiment
│   ├── baseline_fedavg.yaml
│   ├── examples/                   # cấu hình FedAvg với dữ liệu mô phỏng
│   └── comparison_pilot.json
├── dashboard/                      # dashboard, đăng nhập và tra cứu dữ liệu
├── data/
│   ├── examples/                   # bộ điểm mẫu để chạy thử collector
│   ├── sample_tomtom_*_15.json     # danh sách điểm của các nhóm collector AWS
│   ├── raw/                        # dataset gốc (PeMS, METR-LA...) — không commit, giữ .gitkeep
│   ├── processed/                  # sau tiền xử lý / chia non-IID — không commit
│   ├── plans/                      # phương án thu thập và phân chia điểm đo
│   └── scripts/                    # thu thập, chuẩn bị và audit dữ liệu
├── database/
│   ├── init/                        # schema PostgreSQL/PostGIS
│   └── maintenance/                 # script bảo trì
├── infra/aws/                      # Terraform, Docker và script triển khai
├── src/
│   ├── data/                       # nạp và chuẩn bị dữ liệu huấn luyện
│   ├── metrics/
│   │   ├── heterogeneity.py        # đo độ dị biệt client
│   │   ├── freshness.py            # độ tươi dữ liệu
│   │   └── reliability.py          # độ tin cậy client
│   ├── models/
│   │   ├── backbone.py             # ST-GNN / GRU backbone
│   │   └── head.py                 # forecasting head
│   ├── fl/
│   │   ├── server.py
│   │   ├── client.py
│   │   └── strategies/
│   │       ├── fedavg.py
│   │       ├── fedprox.py
│   │       ├── scaffold.py
│   │       ├── fedrep.py
│   │       └── ditto.py
│   └── utils/                      # tiện ích chung
├── experiments/
│   ├── run_experiment.py           # entrypoint: load config -> chạy FL simulation
│   └── benchmark_compute.py        # đo t_epoch_shard, ước tính thời gian FL
├── notebooks/                      # EDA, phân tích
├── results/                        # log csv/json, wandb — không commit file lớn
├── report/                         # bản nháp báo cáo và kế hoạch theo tháng
├── tests/                          # kiểm thử
├── docs/
│   ├── 00_PROJECT_STRUCTURE.md     # file này
│   ├── 01_NAMING_CONVENTION.md     # quy tắc đặt tên, branch, commit
│   ├── 02_API_SPEC.md              # spec config / API FL (nếu có server)
│   ├── 03_DATA_SCHEMA.md           # schema dữ liệu traffic
│   ├── 04_PLAN_DESIGN.md           # thiết kế adaptive aggregation
│   ├── 05_COMPUTE_RESOURCES.md     # khảo sát nguồn compute & hiệu năng
│   ├── USER_GUIDE.md               # hướng dẫn chạy experiment
│   ├── schema/                     # sơ đồ database
│   ├── templates/                  # mẫu tài liệu tham khảo từ petri-analyzer
│   └── model_card.md               # model card
├── assets/
│   ├── examples/                   # sample config / sample data nhỏ
│   └── screenshots/
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

> Các mẫu tài liệu petri-analyzer gốc nằm trong [docs/templates/](templates/).
