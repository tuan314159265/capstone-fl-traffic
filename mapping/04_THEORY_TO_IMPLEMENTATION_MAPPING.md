# BẢN ĐỒ ÁNH XẠ TỪ TOÁN HỌC SANG MÃ NGUỒN (THEORY TO IMPLEMENTATION MAPPING)

> **Mã tài liệu**: `mapping/04_THEORY_TO_IMPLEMENTATION_MAPPING.md`  
> **Người thực hiện**: Trọng (Server & Đánh giá)  
> **Mục tiêu**: Nối kết trực tiếp các phương trình toán học trong báo cáo với các hàm, lớp, biến số trong mã nguồn PyTorch/Flower.

---

## 1. Bảng Đối chiếu Phương trình & Vị trí Mã nguồn

```
┌──────────────────────────────────────────────┐
│            LUẬN VĂN / BÁO CÁO                │
│             (Công thức Toán)                 │
└──────────────────────┬───────────────────────┘
                       │ Ánh xạ chính xác 1:1
                       ▼
┌──────────────────────────────────────────────┐
│            MÃ NGUỒN PYTHON                   │
│        (File, Lớp, Hàm, Biến số)             │
└──────────────────────────────────────────────┘
```

| Phương pháp | Công thức Toán học | Hàm / File cài đặt | Biến số / Tham số code tương ứng |
|:---|:---|:---|:---|
| **FedAvg** | $w_{t+1} = \sum_{k=1}^K \frac{n_k}{N} w_k^t$ | `src/fl/strategies/fedavg.py` | `weights_results`, `num_examples`, `aggregate()` |
| **FedProx** | $\min_w f_k(w) + \frac{\mu}{2}\|w - w_t\|^2$ | `src/fl/strategies/fedprox.py`, `src/fl/client.py` | `proximal_mu`, `torch.norm(param - global_param)**2` |
| **SCAFFOLD** | Local: $g_k - c_k + c$<br>Global: $c = \frac{1}{K}\sum c_k$ | `src/fl/strategies/scaffold.py` | `c_local`, `c_global`, `delta_c`, `server_cv` |
| **FedRep** | $\min_{W_b} \sum f_k(W_b, W_{h,k}^*)$ | `src/fl/strategies/fedrep.py` | `backbone` (gửi lên server), `head` (giữ tại local client) |
| **Ditto** | $\min_{v_k} f_k(v_k) + \frac{\lambda_k}{2}\|v_k - w^*\|^2$ | `src/fl/strategies/ditto.py` | `lambda_reg`, `v_k`, `w_global`, `personal_state` |
| **Adaptive Aggregation** | $\alpha_k = \frac{n_k}{N} \cdot Q_k \cdot \exp\left(-\frac{\Delta t_k}{\tau}\right)$ | `src/fl/server.py`, `docs/23_SERVER_AGGREGATION_SPEC.md` | `quality_proxy`, `delay_minutes`, `tau=60.0`, `alpha` |
| **Macro MAE** | $\frac{1}{K}\sum_{k=1}^K \text{MAE}_k$ | `src/metrics/evaluation.py` | `macro_mae_kmh = mean([client_mae for client_mae in node_maes])` |
| **Worst-10% Decile** | $\text{Mean}(\text{Top 10\% worst nodes})$ | `src/metrics/evaluation.py` | `worst_decile_mae_kmh = mean(sorted_maes[-max(1, K//10):])` |
| **JS Divergence** | $D_{JS}(P \| Q) = \frac{1}{2}D_{KL}(P\|M) + \frac{1}{2}D_{KL}(Q\|M)$ | `src/data/quality.py` | `js_divergence(left, right)` |

---

## 2. Minh họa Trực quan Luồng Dữ liệu giữa Client và Server

### 2.1. Nhánh Server (Trọng) — Tổng hợp Thích ứng
```python
# Trích xuất logic từ src/fl/server.py
def aggregate_fit(self, server_round, results, failures):
    # 1. Thu thập cập nhật trọng số và metadata từ client
    weights_results = [(parameters_to_ndarrays(fit_res.parameters), fit_res.num_examples, fit_res.metrics)
                       for _, fit_res in results]
    
    # 2. Tính toán trọng số alpha_k theo Chất lượng (Q) và Độ tươi (F)
    total_samples = sum(num_examples for _, num_examples, _ in weights_results)
    alphas = []
    for weights, n_samples, metrics in weights_results:
        q_k = metrics.get("quality_score", 1.0)
        delay_min = metrics.get("delay_minutes", 0.0)
        f_k = math.exp(-delay_min / self.tau)
        alpha = (n_samples / total_samples) * q_k * f_k
        alphas.append(alpha)
        
    # 3. Chuẩn hóa trọng số
    norm_alphas = [a / sum(alphas) for a in alphas]
    
    # 4. Tính w_new = sum(norm_alpha * w_k)
    aggregated_weights = [np.zeros_like(w) for w in weights_results[0][0]]
    for norm_a, (client_weights, _, _) in zip(norm_alphas, weights_results):
        for i, layer in enumerate(client_weights):
            aggregated_weights[i] += norm_a * layer
    return ndarrays_to_parameters(aggregated_weights), {}
```

### 2.2. Nhánh Client (Tuấn) — Cập nhật Cá nhân hóa với Ditto
```python
# Trích xuất logic từ src/fl/strategies/ditto.py
def train_personalized_ditto(model_v, model_w_global, train_loader, lambda_reg, epochs):
    optimizer = torch.optim.Adam(model_v.parameters(), lr=0.003)
    for epoch in range(epochs):
        for x, y in train_loader:
            optimizer.zero_grad()
            pred = model_v(x)
            loss_task = F.mse_loss(pred, y)
            
            # Số hạng cá nhân hóa L2 phạt khoảng cách với global model
            prox_loss = 0.0
            for p_v, p_w in zip(model_v.parameters(), model_w_global.parameters()):
                prox_loss += torch.norm(p_v - p_w.detach()) ** 2
                
            total_loss = loss_task + (lambda_reg / 2.0) * prox_loss
            total_loss.backward()
            optimizer.step()
    return model_v  # v_k được giữ lại tại local, không gửi lên server
```
