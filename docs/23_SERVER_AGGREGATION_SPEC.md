# ĐẶC TẢ THUẬT TOÁN TỔNG HỢP THÍCH ỨNG TRÊN SERVER (ADAPTIVE AGGREGATION SPECIFICATION)

> **Mã tài liệu**: `docs/23_SERVER_AGGREGATION_SPEC.md`  
> **Người thực hiện**: Người B (Server & Đánh giá)  
> **Phần báo cáo tương ứng**: Chương 4, Mục 4.3 (Thuật toán Tổng hợp Toàn cục Thích ứng)  
> **Trạng thái**: Hoàn thiện đặc tả toán học & thiết kế tích hợp

---

## 1. Đặt vấn đề & Động lực Nghiên cứu

Trong bài toán dự báo giao thông đô thị bằng Học liên kết (Federated Learning - FL), thuật toán nền tảng **FedAvg** (Federated Averaging) giả định rằng:
1. Mọi client đều gửi bản cập nhật mô hình có độ tin cậy ngang nhau, tỷ lệ duy nhất với số lượng mẫu quan sát: $p_k = \frac{n_k}{\sum_j n_j}$.
2. Dữ liệu tại tất cả các điểm đo đều có độ tươi mới (freshness) tương đương tại thời điểm vòng giao tiếp bắt đầu.
3. Không có sự suy giảm chất lượng dữ liệu hay độ trễ bất đối xứng do sự cố mạng viễn thông hoặc sự cố API cảm biến.

Tuy nhiên, trong môi trường giao thông phân tán thực tế tại TP.HCM (thu thập đa nguồn từ TomTom, HERE và trạm thời tiết Open-Meteo):
- **Tính không đồng nhất về chất lượng (Quality Heterogeneity)**: Các cảm biến đặt tại nút giao thông phức tạp thường gặp lỗi mất gói, tín hiệu vệ tinh kém, hoặc độ tin cậy (confidence score do TomTom trả về) dao động mạnh từ 0.2 đến 1.0.
- **Tính bất đối xứng về độ trễ thời gian (Freshness / Delay Heterogeneity)**: Một số client gặp độ trễ mạng hoặc tiến trình thu thập chậm trễ, dẫn đến dữ liệu huấn luyện đã cũ (stale data). Nếu gộp các cập nhật mô hình từ dữ liệu cũ với trọng số lớn, mô hình toàn cục sẽ bị hiện tượng trôi dạt và dự báo trễ so với trạng thái giao thông tức thời.

Do đó, **Người B** đề xuất và xây dựng cơ chế **Adaptive Aggregation (Tổng hợp Thích ứng)**, tự động điều chỉnh trọng số đóng góp của từng client dựa trên sự kết hợp giữa: Kích thước mẫu, Chất lượng dữ liệu, và Độ tươi mới thời gian.

---

## 2. Mô hình Toán học

### 2.1. Các thành phần trọng số thành phần

Giả sử tại vòng giao tiếp thứ $t$, có $K$ clients tham gia gửi cập nhật trọng số $\{w_k^t\}_{k=1}^K$ về máy chủ trung tâm. Trọng số thô $\alpha_k^t$ của client $k$ được định nghĩa như sau:

$$\alpha_k^t = \left(\frac{n_k^t}{N^t}\right) \times Q_k^t \times F_k^t$$

Trong đó:
- $n_k^t$: Số lượng cửa sổ mẫu thời gian (sliding windows) hợp lệ mà client $k$ sử dụng để huấn luyện trong vòng $t$.
- $N^t = \sum_{j=1}^K n_j^t$: Tổng số mẫu của tất cả các client tham gia vòng $t$.
- $Q_k^t \in (0, 1]$: Điểm số chất lượng dữ liệu của client $k$.
- $F_k^t \in (0, 1]$: Hệ số độ tươi mới thời gian của dữ liệu tại client $k$.

#### A. Chỉ số Chất lượng Dữ liệu ($Q_k^t$)
Được tính từ tỷ lệ bản ghi hợp lệ (không bị rỗng/thiếu) kết hợp với độ tin cậy trung bình của nhà cung cấp dữ liệu:
$$Q_k^t = \left(1 - \frac{\text{missing\_count}_k^t}{\text{total\_slots}_k^t}\right) \times \overline{\text{confidence}}_k^t$$
- $\text{missing\_count}_k^t$: Số slot thời gian 15 phút bị thiếu dữ liệu trong cửa sổ quan sát.
- $\overline{\text{confidence}}_k^t$: Điểm tin cậy trung bình do API TomTom cung cấp (chuẩn hóa về $[0, 1]$).

#### B. Hệ số Độ tươi mới Thời gian ($F_k^t$)
Áp dụng hàm suy giảm hàm mũ (Exponential Decay) dựa trên độ chênh lệch thời gian $\Delta t_k$ (tính bằng phút) giữa thời điểm quan sát mới nhất của client $k$ và mốc thời gian bắt đầu vòng huấn luyện $t$:
$$F_k^t = \exp\left(-\frac{\Delta t_k^t}{\tau}\right)$$
- $\Delta t_k^t = t_{\text{round\_start}} - t_{\text{data\_asof}, k}$.
- $\tau$: Hằng số chu kỳ suy giảm (Decay half-life parameter). Trong cấu hình thực nghiệm chuẩn, chọn $\tau = 60$ phút (tương ứng với 4 chu kỳ lấy mẫu 15 phút). Nếu dữ liệu bị trễ 60 phút, độ ưu tiên giảm còn $\frac{1}{e} \approx 36.8\%$.

### 2.2. Chuẩn hóa Trọng số Toàn cục
Để đảm bảo mô hình không bị phóng đại biên độ trọng số, các giá trị $\alpha_k^t$ được chuẩn hóa theo hàm Softmax hoặc chuẩn hóa tuyến tính (Linear Normalization):

$$\tilde{\alpha}_k^t = \frac{\alpha_k^t}{\sum_{j=1}^K \alpha_j^t}$$

Trọng số mô hình toàn cục tại vòng $t+1$ được cập nhật theo công thức:
$$w^{t+1} = \sum_{k=1}^K \tilde{\alpha}_k^t w_k^t$$

---

## 3. Cơ chế Dự phòng An toàn (Fallback & Edge-Case Protection)

Trong quá trình vận hành hệ thống thực tế trên AWS hoặc mạng phân tán:
1. **Trường hợp Mất tín hiệu Toàn mạng ($\sum \alpha_k^t \to 0$)**:
   - Nếu xảy ra sự cố mạng khiến tất cả các client đều có dữ liệu rỗng ($Q_k \to 0$) hoặc trễ quá nặng ($F_k \to 0$), phép chia chuẩn hóa sẽ gặp lỗi chia cho 0 (`ZeroDivisionError`).
   - *Cơ chế xử lý*: Server phát hiện $\sum \alpha_j^t < \epsilon$ ($\epsilon = 10^{-6}$), tự động hủy bỏ cập nhật của vòng hiện tại và giữ nguyên trọng số cũ: $w^{t+1} = w^t$, đồng thời ghi cảnh báo vào hệ thống giám sát.
2. **Trường hợp Client Dị biệt Cực đoan (Outlier Rejection)**:
   - Nếu $Q_k^t < Q_{\text{threshold}}$ (mặc định $0.2$), client đó sẽ bị gắn cờ `excluded_quality` và không được tham gia vào quá trình tính toán trọng số của vòng $t$.
3. **Bảo toàn Cấu hình Hai Nhánh (Decoupled Backbone & Head)**:
   - Đối với thuật toán **FedRep**, Server **chỉ áp dụng tổng hợp thích ứng lên các lớp biểu diễn chung (Backbone)**. Phần Head của từng client được giữ nguyên tại local.
   - Đối với thuật toán **Ditto**, Server tổng hợp mô hình toàn cục $w$ bằng Adaptive Aggregation, sau đó gửi $w^{t+1}$ về cho các client để chúng tối ưu hàm mục tiêu cá nhân hóa $v_k$ tại local:
     $$\min_{v_k} h_k(v_k) = f_k(v_k) + \frac{\lambda_k}{2} \|v_k - w^{t+1}\|^2$$

---

## 4. Thuật toán Dạng Mã giả (Pseudocode)

```python
def adaptive_aggregate(
    global_model: torch.nn.Module,
    client_updates: List[Dict[str, torch.Tensor]],
    client_metadata: List[Dict[str, Any]],
    tau: float = 60.0,
    min_quality: float = 0.2
) -> Tuple[torch.nn.Module, Dict[str, Any]]:
    """
    Tổng hợp trọng số mô hình toàn cục có nhận thức Chất lượng & Độ tươi mới.
    """
    raw_weights = []
    eligible_indices = []
    total_samples = sum(meta["n_samples"] for meta in client_metadata)

    # Bước 1: Tính toán trọng số thô
    for idx, meta in enumerate(client_metadata):
        quality = meta.get("quality_proxy", 1.0)
        delay_minutes = meta.get("delay_minutes", 0.0)
        n_samples = meta.get("n_samples", 1)

        # Lọc client chất lượng quá thấp
        if quality < min_quality:
            continue

        freshness = math.exp(-max(0.0, delay_minutes) / tau)
        sample_ratio = n_samples / max(1, total_samples)
        alpha = sample_ratio * quality * freshness

        raw_weights.append(alpha)
        eligible_indices.append(idx)

    total_weight = sum(raw_weights)

    # Bước 2: Kiểm tra điều kiện Fallback
    if total_weight < 1e-6 or len(eligible_indices) == 0:
        logging.warning("Fallback triggered: Insufficient valid weight. Retaining previous global weights.")
        return global_model, {"status": "fallback", "eligible_clients": 0}

    # Bước 3: Chuẩn hóa trọng số
    normalized_weights = [w / total_weight for w in raw_weights]

    # Bước 4: Tổng hợp tham số mô hình (State Dict)
    new_state_dict = copy.deepcopy(global_model.state_dict())
    for key in new_state_dict.keys():
        new_state_dict[key] = torch.zeros_like(new_state_dict[key], dtype=torch.float32)
        for norm_w, client_idx in zip(normalized_weights, eligible_indices):
            client_state = client_updates[client_idx]
            new_state_dict[key] += norm_w * client_state[key].to(torch.float32)

    global_model.load_state_dict(new_state_dict)
    diagnostics = {
        "status": "success",
        "eligible_clients": len(eligible_indices),
        "normalized_weights": dict(zip([client_metadata[i]["client_id"] for i in eligible_indices], normalized_weights))
    }
    return global_model, diagnostics
```

---

## 5. Kế hoạch Tích hợp & Kiểm thử Độc lập

1. **Vị trí cài đặt mã nguồn**: `src/fl/strategies/adaptive_aggregation.py` hoặc tích hợp trực tiếp vào `src/fl/server.py`.
2. **Kịch bản kiểm thử đơn vị (`tests/test_adaptive_aggregation.py`)**:
   - `test_freshness_decay()`: Kiểm tra tính đúng đắn của hàm suy giảm theo độ trễ thời gian.
   - `test_zero_sum_fallback()`: Giả lập toàn bộ client trễ 10.000 phút, kiểm tra mô hình có fallback an toàn về trọng số cũ hay không.
   - `test_quality_filter()`: Giả lập 1 client có confidence = 0.05, kiểm tra client này có bị loại khỏi danh sách tổng hợp hay không.
   - `test_parameter_shape_consistency()`: Kiểm tra kích thước tensor đầu ra khớp tuyệt đối với mô hình PyTorch ban đầu.
