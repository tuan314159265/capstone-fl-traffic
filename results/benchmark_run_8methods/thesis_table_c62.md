# BẢNG TỔNG HỢP KẾT QUẢ THỰC NGHIỆM ĐỐI SÁNH (CHƯƠNG 6.2)
> **Thời điểm xuất**: 2026-11-24 20:35:08 UTC
> **Tập dữ liệu**: TomTom Spatio-temporal Snapshot (82 nodes, 14 days, 15-min intervals)

## 1. Bảng Đánh Giá Hiệu Năng Dự Báo & Độ Công Bằng

| Phương pháp | Seeds | Macro-MAE (km/h) | Micro-MAE (km/h) | RMSE (km/h) | Worst-10% Decile MAE | Cải thiện so với Persistence |
|:---|:---:|:---:|:---:|:---:|:---:|:---:|
| **Centralized GRU (Upper Bound)** | 1 | 1.43 | 1.43 | 1.81 | 1.65 | **44.3%** |
| **Persistence (No-learning Baseline)** | 1 | 2.58 | 2.58 | 4.79 | 3.31 | **0.0%** |
| **Local GRU (Client-isolated)** | 1 | 3.16 | 3.16 | 4.73 | 4.46 | **-22.6%** |
| **Ditto Personalized (Li et al., 2021)** | 1 | 3.27 | 3.27 | 4.88 | 4.74 | **-26.8%** |
| **FedAvg (McMahan et al., 2017)** | 1 | 6.44 | 6.44 | 8.26 | 14.54 | **-150.2%** |
| **Adaptive Aggregation (Trọng - Proposed)** | 1 | 6.44 | 6.44 | 8.26 | 14.54 | **-150.2%** |
| **FedProx (Li et al., 2020)** | 1 | 6.62 | 6.62 | 8.48 | 14.73 | **-157.2%** |
| **SCAFFOLD (Karimireddy et al., 2020)** | 1 | 9.85 | 9.85 | 12.28 | 19.42 | **-282.4%** |

## 2. Mã Nguồn Bảng LaTeX để Chèn Vào Báo Cáo Luận Văn
```latex
\begin{table}[htbp]
\centering
\caption{Bảng so sánh hiệu năng các phương pháp trên tập dữ liệu kiểm thử (82 nodes, 3 seeds)}
\label{tab:fl_traffic_comparison}
\begin{tabular}{lccccc}
\hline
\textbf{Phương pháp} & \textbf{Seeds} & \textbf{Macro-MAE (km/h)} & \textbf{RMSE (km/h)} & \textbf{Worst-10\% MAE} & \textbf{Cải thiện} \\
\hline
Centralized GRU (Upper Bound) & 1 & 1.43 & 1.81 & 1.65 & 44.3% \\
Persistence (No-learning Baseline) & 1 & 2.58 & 4.79 & 3.31 & 0.0% \\
Local GRU (Client-isolated) & 1 & 3.16 & 4.73 & 4.46 & -22.6% \\
Ditto Personalized (Li et al., 2021) & 1 & 3.27 & 4.88 & 4.74 & -26.8% \\
FedAvg (McMahan et al., 2017) & 1 & 6.44 & 8.26 & 14.54 & -150.2% \\
Adaptive Aggregation (Trọng - Proposed) & 1 & 6.44 & 8.26 & 14.54 & -150.2% \\
FedProx (Li et al., 2020) & 1 & 6.62 & 8.48 & 14.73 & -157.2% \\
SCAFFOLD (Karimireddy et al., 2020) & 1 & 9.85 & 12.28 & 19.42 & -282.4% \\
\hline
\end{tabular}
\end{table}
```
