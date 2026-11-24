# BẢN ĐỒ KIẾN TRÚC HỆ THỐNG TOÀN DIỆN (SYSTEM ARCHITECTURE MAPPING)

> **Mã tài liệu**: `mapping/01_ARCHITECTURE_MAPPING.md`  
> **Dự án**: Capstone: Adaptive & Personalized Federated Learning cho Traffic Forecasting  
> **Người thực hiện**: Trọng (Server & Đánh giá)  
> **Mục tiêu**: Ánh xạ toàn cảnh luồng dữ liệu, các tầng kiến trúc, công nghệ và module trong đồ án.

---

## 1. Sơ đồ Luồng Hoạt động Tổng thể (End-to-End Pipeline)

```mermaid
flowchart TD
    subgraph DataSources ["1. Nguồn Dữ liệu Đa nguồn (Multi-Source Ingestion)"]
        S_TT["TomTom Traffic API<br>(Vận tốc, Độ trễ, Confidence)"]
        S_HR["HERE Traffic Flow API<br>(Flow Segment Data)"]
        S_OM["Open-Meteo API<br>(Thời tiết: Mưa, Nhiệt độ)"]
        S_OSM["OpenStreetMap (OSM)<br>(Mạng lưới đường & Gates)"]
    end

    subgraph Storage ["2. Tầng Lưu trữ Không gian - Thời gian (PostGIS Database)"]
        DB[("PostgreSQL 16 + PostGIS 3.4<br>(AWS EC2 / Local Container)")]
        T_OBS["traffic_observations"]
        T_HERE["here_flow_observations"]
        T_WEA["weather_observations"]
        T_OSM["osm_road_edges & nodes"]
        V_ASOF["views as-of & spatial fusion"]
    end

    subgraph DataEngineering ["3. Tầng Tiền xử lý & Trích xuất Cửa sổ (Data Engineering)"]
        DP_LOAD["src/data/loaders.py<br>(Batch loading & formatting)"]
        DP_QUAL["src/data/quality.py<br>(Audit, Filter, JS-Divergence)"]
        DP_TRAF["src/data/traffic.py<br>(Sliding Windows & Temporal Split)"]
        DP_CROSS["src/data/tomtom_osm.py<br>(Crosswalk & Spatial Mapping)"]
    end

    subgraph FLCrux ["4. Tầng Học máy Phân tán & Cá nhân hóa (Federated Learning)"]
        direction TB
        subgraph ServerSide ["Server (Trọng chủ trì)"]
            FL_SRV["src/fl/server.py<br>(Server Engine & Aggregation)"]
            FL_ADAPT["docs/23_SERVER_AGGREGATION_SPEC.md<br>(Adaptive: Quality + Freshness)"]
            FL_SCAF_S["src/fl/strategies/scaffold.py<br>(Global Control Variates c)"]
        end
        subgraph ClientSide ["Clients / 45 Điểm (Tuấn chủ trì)"]
            FL_CLI["src/fl/client.py<br>(Client Trainer & Local Epochs)"]
            FL_DITTO["src/fl/strategies/ditto.py<br>(Personalized State v_k & λ)"]
            FL_REP["src/fl/strategies/fedrep.py<br>(Personalized Head)"]
        end
        subgraph Models ["Kiến trúc Mô hình (src/models/)"]
            M_BACK["backbone.py<br>(2-layer GRU Shared Representation)"]
            M_HEAD["head.py & forecast.py<br>(Multi-step Prediction Head)"]
        end
    end

    subgraph Evaluation ["5. Tầng Đánh giá & Báo cáo (Evaluation & Benchmarking)"]
        EV_RUN["experiments/run_comparison.py<br>(Đối sánh 5-8 thuật toán, 3 Seeds)"]
        EV_WORK["experiments/comparison_worker.py<br>(Worker tiến trình độc lập)"]
        EV_BENCH["experiments/benchmark_compute.py<br>(Đo tải phần cứng RTX 4060)"]
        EV_METR["src/metrics/evaluation.py<br>(Macro/Micro MAE, RMSE, Worst-10%)"]
        EV_OBS["experiments/export_obsidian_report.py<br>(Xuất báo cáo Markdown/PDF)"]
    end

    subgraph Monitoring ["6. Giao diện Giám sát & Triển khai (UI & Cloud)"]
        UI_AUTH["dashboard/auth_server.py<br>(Xác thực tài khoản an toàn)"]
        UI_BROW["dashboard/database_browser.py<br>(Duyệt bảng dữ liệu PostGIS)"]
        INFRA_TF["infra/aws/main.tf & web.tf<br>(Hạ tầng Terraform trên AWS)"]
        INFRA_SYS["infra/aws/capstone-*.service<br>(Systemd Daemons & Timers)"]
    end

    DataSources --> Storage
    Storage --> DataEngineering
    DataEngineering --> FLCrux
    FLCrux --> Evaluation
    Storage -.-> Monitoring
    Evaluation -.-> Monitoring
```

---

## 2. Chi tiết Ánh xạ Từng Phân vùng Kiến trúc

| Tầng Kiến trúc | Thư mục / File nguồn | Chức năng kỹ thuật cốt lõi | Vai trò phụ trách |
|:---|:---|:---|:---:|
| **1. Ingestion** | `data/scripts/collect_*.py` | Thu thập định kỳ dữ liệu từ TomTom, HERE, Open-Meteo, Waze | Chung (A+B) |
| **2. Storage** | `database/init/001_*.sql` đến `006_*.sql` | Cấu trúc quan hệ PostGIS, chỉ mục không gian GIST, views hợp nhất | Chung (A+B) |
| **3. Processing** | `src/data/traffic.py`, `quality.py` | Tạo sliding window, chia thời gian train/val/test, lọc ngoại lai | **Trọng (B)** |
| **4. FL Server** | `src/fl/server.py`, `strategies/scaffold.py` | Điều phối round, thuật toán Adaptive Aggregation (Quality + Freshness) | **Trọng (B)** |
| **5. FL Client** | `src/fl/client.py`, `strategies/ditto.py` | Huấn luyện cục bộ, tối ưu hàm mục tiêu cá nhân hóa $v_k$, $\lambda_k$ động | Tuấn (A) |
| **6. Models** | `src/models/backbone.py`, `head.py` | Tách biệt Backbone GRU (học chung) và Head (học riêng từng client) | Chung (A+B) |
| **7. Evaluation** | `experiments/run_comparison.py`, `metrics/` | Đo lường độ chính xác (MAE, RMSE, Worst-10%), đo chi phí byte | **Trọng (B)** |
| **8. Cloud & DevOps** | `infra/aws/` | Terraform, Docker container, Systemd timers, SSM scripts | **Trọng (B)** |
| **9. Dashboard** | `dashboard/` | Giao diện đăng nhập bảo mật và trực quan hóa dữ liệu PostGIS | Chung (A+B) |
| **10. Docs** | `docs/`, `plan/` | 26+ tài liệu thuyết minh kỹ thuật, kế hoạch tiến độ, checkpoints | Chung (A+B) |
