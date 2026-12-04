# Chia việc 45–45, đo dị biệt và thiết kế thực nghiệm Ditto

Ngày 06/11/2026. Đây là **kế hoạch nghiên cứu và phân công đề xuất**, chưa thay thuật toán chạy trên AWS hoặc khởi động training. Đối chiếu đề bài: định lượng non-IID/shift/freshness/reliability, có baseline personalized FL, phân biệt mô hình chung/cục bộ và đánh giá cả node yếu lẫn chi phí.

## Ba khái niệm cần tách

1. **Người phụ trách**: A/B, mỗi người quản lý/khảo sát 45 query point. Hai người dùng cùng một protocol và hợp nhất kết quả trong một federation mô phỏng.
2. **Query point**: vị trí gửi request TomTom; nhiều điểm có thể trả cùng một đoạn.
3. **Client ứng viên**: hiện dùng một segment key/chuỗi tốc độ đã dedup. 90 điểm đang có 82 key, chưa đồng nghĩa 82 client đủ mẫu hay 82 đoạn vật lý đã xác minh độc lập. Geometry thay đổi có thể làm key đổi; cần audit lại khi freeze dataset.

Nếu gộp 45 điểm thành một client cho mỗi người thì chỉ còn hai client; đó là kịch bản cross-silo khác, không thể dùng để phân tích hiệu năng từng đoạn như hiện tại. Cũng không lấy tài khoản API hoặc nguồn weather/OSM làm client tự động.

## Bản chia đề xuất đã tạo

Input là snapshot inventory `2026-11-06T08:07:20.246996+00:00`, không phải export đầy đủ time series mới. Chia cả cụm cùng segment key cho một người; cân theo metadata FRC/ô weather và trộn cohort cũ/mới. Chưa dùng tốc độ tương lai, lỗi test hay kết quả học để chia.

| Nhóm collector | A | B |
|---|---:|---:|
| Bến Thành | 7 | 8 |
| Traffic | 7 | 8 |
| Traffic Flow | 8 | 7 |
| Extra 1 | 8 | 7 |
| Extra 2 | 8 | 7 |
| Extra 3 | 7 | 8 |
| **Tổng query point** | **45** | **45** |
| **Segment key ứng viên** | **41** | **41** |

Không chia nguyên 45 điểm cũ cho A và 45 mới cho B vì tuổi dữ liệu, độ phủ và địa bàn sẽ lẫn với tác động người phụ trách. Hai bên nên đều khảo sát node có nhiều/ít mẫu và nhiều dạng đường. Đặc điểm non-IID của client vẫn giữ nguyên; cân việc giữa người không biến dữ liệu thành IID.

Artifacts: `data/plans/ownership_90_v1/ownership.json`, `points.csv`, `node_profiles_template.csv` (82 dòng node). Tất cả chỉ là metadata phân công; không đổi gán key/group, bộ đếm request, quyền DB hoặc collector. Profile hiện ghi `pending_frozen_train_timeseries`; chưa gán nhãn “dị biệt cao” từ một snapshot tức thời.

```bash
.venv/bin/python data/scripts/plan_node_ownership.py \
  --sources data/raw/tomtom_osm/20261106_v1/sources.json \
  --output data/plans/ownership_90_v1
```

Script kiểm tra đủ 90 ID, 82 key, 45 điểm/41 key mỗi người và không có alias bị chia chéo. Nếu inventory đổi thì cần xem lại bản phân công, không âm thầm dùng giới hạn cũ.

## Hồ sơ mỗi node: đo gì và dùng vào đâu?

| Nhóm | Trường/chỉ số | Cách diễn giải |
|---|---|---|
| Đặc tính tốc độ | Mean, std, quantile; tỷ lệ speed/free-flow | Chênh mức tốc độ và dao động; giữ cả km/h và tỷ lệ để tránh gọi đường nhanh là bất thường |
| Nhịp thời gian | Profile theo giờ/ngày, giảm tốc giờ cao điểm, ACF lag 1/96 | Hình dạng chu kỳ và tính dự báo được; thiếu đủ ngày thì để chưa đủ bằng chứng |
| Dị biệt giữa client | JS của histogram tốc độ/tỷ lệ, khoảng cách daily profile | So với tham chiếu cùng giai đoạn train; dùng trung bình phân bố có trọng số bằng nhau theo client, không để node nhiều mẫu áp đảo |
| Quy mô/độ phủ | Valid slots, train windows, active days, coverage, longest run/gap | Khả năng học local; cửa sổ chồng lấn không phải các mẫu độc lập |
| Chất lượng | Confidence, NULL, off-grid, duplicate, outlier, stale rate | Proxy chất lượng dữ liệu; confidence API không chứng minh node đáng tin trong mọi nghĩa |
| Drift theo thời gian | JS giữa cửa sổ gần/xa cùng giờ/ngày, thay đổi lỗi prequential | Bằng chứng phân bố đổi; đổi histogram chưa đủ chứng minh concept drift P(y\|x) |
| Freshness | Tuổi dữ liệu và tuổi update FL riêng | Mốc thu TomTom khác mốc tạo tensor/update; không trộn hai loại tuổi |
| Ngữ cảnh | FRC, OSM coverage/review, weather/missing mask | Mô tả và ablation sau; OSM chưa xác minh thì không ép làm feature |
| Hiệu năng | MAE local/global/Ditto, negative transfer, lỗi theo giờ/mưa | Validation dùng chẩn đoán/phát triển; test giữ riêng để kết luận |

Không đồng nhất “dị biệt” với “xấu”. Node có tốc độ thấp nhưng dữ liệu đầy đủ có thể rất hữu ích; node có confidence cao nhưng gần như tốc độ hằng lại ít khó dự báo. Cần kiểm tra nếu Persistence đã rất mạnh trước khi tăng độ phức tạp mô hình. Không gán lưu lượng/đếm xe vì TomTom Flow hiện không cung cấp nhãn đó cho tập này.

Mỗi người ghi cùng một mẫu, chốt 3–5 trường hợp tiêu biểu và giải thích bằng biểu đồ ngày/giờ, coverage và lỗi validation. Đối chiếu chéo vài node của người còn lại để thống nhất cách đọc. Clustering/nhãn nhóm và ngưỡng dị biệt chỉ fit trên train; giữ giá trị liên tục và cỡ mẫu, không chỉ nhãn cao/thấp.

## Ditto làm đối chứng và hướng cải tiến

Trong repo hiện tại `src/fl/strategies/ditto.py` và `scaffold.py` còn trống; benchmark chạy năm phương pháp cũ chưa có Ditto/SCAFFOLD. Bước triển khai tiếp theo là baseline gốc, không đưa tên Ditto vào bảng kết quả khi chưa chạy.

Ditto giữ global model w và personalized model v_k; nhánh gửi update global và nhánh cá nhân cần tách biệt. Mục tiêu local có phạt λ/2 ||v_k−w||². λ nhỏ cho phép cá nhân hóa mạnh hơn. Bài gốc đã chọn λ riêng theo validation client, nên “mỗi client một λ” không tự thành đóng góp mới. [Ditto, Algorithm 1 và mục 4](https://proceedings.mlr.press/v139/li21h/li21h.pdf).

```mermaid
flowchart LR
    S[Server · global w] --> G[Client k · bản sao nhánh global]
    S --> P[Client k · v_k cá nhân lưu qua các vòng]
    D[Train local đã làm sạch] --> G
    D --> P
    G --> U[Update global]
    U --> S
    P --> Y[Dự đoán tốc độ +15 phút tại client k]
    H[Hồ sơ / drift đã quan sát] -. thiết kế cần kiểm chứng .-> L[λ_k,t có chặn và làm mượt]
    L -.-> P
```

Shared/global và local là hai vai trò mô hình. Không gọi encoder của v_k là encoder “cố định dùng chung” nếu nó vẫn được cập nhật riêng. Nếu thêm local head/freeze backbone thì ghi đó là biến thể kiến trúc và có ablation riêng, không đổi baseline gốc dưới cùng tên Ditto.

Giả thuyết đề xuất: **điều chỉnh mức cá nhân hóa theo dị biệt và drift đã quan sát, với cổng đủ mẫu/chất lượng, kết hợp tổng hợp global có xét chất lượng và độ trễ update** sẽ giảm negative transfer và lỗi tại nhóm yếu. Đây là giả thuyết, chưa phải kết quả hoặc khẳng định tính mới.

Tách thành hai thay đổi để kiểm chứng:

1. **Cá nhân hóa theo thời gian**: `λ_k,t = clip(λ0 · exp(a·scarcity − b·heterogeneity − c·drift), λmin, λmax)`, rồi làm mượt giữa các vòng. Đây chỉ là công thức ứng viên. Đủ bằng chứng node khác/drift thì cho v_k lệch nhiều hơn; ít dữ liệu local thì cần thận trọng. Ngưỡng, hệ số và hướng tác động phải kiểm chứng trên train/validation. Không tự giảm λ chỉ vì confidence thấp; nhánh local cần gate/minimum data hoặc fallback được ghi log.
2. **Tổng hợp global**: dùng số cửa sổ train, proxy chất lượng q và tuổi update τ làm trọng số ứng viên; có chuẩn hóa, chặn giá trị và mức sàn trên các client đã qua gate. Không giảm trọng số chỉ vì một node khác đa số. Ví dụ để thử: `b_k = sqrt(n_k)·q_k·exp(−γτ_k)`; `α_k = ε/|S| + (1−ε)·b_k/Σb`. Nếu tổng bằng 0 thì skip/fallback đã quy định; log số lần bị gate. Công thức này chưa được lựa chọn qua thực nghiệm.

Ở FL đồng bộ các update đều mới thì τ giống nhau; không thể tuyên bố lợi ích freshness nếu không có kịch bản trễ/mất lượt. q từ độ phủ/confidence chỉ là proxy chất lượng dữ liệu; resilience trước cập nhật độc hại cần kịch bản và đánh giá khác.

Theo dõi λ từng vòng, chất lượng/age, số mẫu, update norm và lỗi trước/sau drift; client chưa đủ dữ liệu phải có trạng thái rõ, không ghi 0 MAE. Không upload personalized weights để tổng hợp global; tính riêng metadata bytes và chi phí duy trì hai mô hình.

## Protocol để biết có cải thiện thật

- Output chính giữ **tốc độ trung bình trên đoạn ở +15 phút**. Có thể thêm +30/+60 phút sau như thí nghiệm riêng; chưa cần thêm nhiều target lúc này.
- Cùng snapshot, client đủ điều kiện, kiến trúc GRU, features và split thời gian. Một–hai ngày của node mới chỉ dùng kiểm tra pipeline/EDA, chưa đủ kết luận nhịp tuần hoặc drift.
- **Cập nhật 12/11/2026:** kế hoạch chia dữ liệu dùng **50% train / 15% validation / 15% test local phụ / 20% test cuối** trên trục thời gian chung; tập cuối đánh giá cả global và personalized. Thay đề xuất ba tập theo lịch ngày cũ; ngày khảo sát và UTC cutoff mới phải được freeze trong manifest. Chi tiết tại [protocol bốn tập](24_TEMPORAL_SPLIT_50_15_15_20.md). Đây là cập nhật thiết kế, chưa thay loader hoặc kết quả pilot hiện có.
- Profile train-only; scaler/bin/cluster/rule fit train; validation chọn siêu tham số/checkpoint; test không dùng chọn node thuận lợi hoặc sửa công thức. Biên chia theo target timestamp toàn mạng, dedup segment-slot trước tạo cửa sổ; không nội suy qua gap.
- Cùng ngưỡng đủ dữ liệu đã chốt trước khi so sánh. Báo số node bị loại theo từng lý do và làm cold-start riêng; ngưỡng pilot train=3/val=1/test=1 hiện có chỉ phục vụ smoke, không đủ bảo đảm nghiên cứu.
- Các baseline: Persistence, Local, Centralized, FedAvg, FedProx, SCAFFOLD, Ditto với λ chung đã tune và Ditto λ_k tĩnh tune theo node. Thêm FedAvg+local fine-tune có ngân sách local tương đương để kiểm tra lợi ích chỉ do train thêm.
- Ablation: Ditto gốc → chỉ λ động → chỉ aggregation thích ứng → cả hai. Ablation weather thực hiện riêng trên cùng phần giao thời gian đủ weather; không vừa đổi feature vừa đổi thuật toán trong phép so sánh chính.
- Báo MAE macro/micro, RMSE, worst-node, worst-decile, std giữa node, tỷ lệ negative transfer so Local/Ditto tĩnh; theo dõi lỗi trong giai đoạn drift và thời gian phục hồi. Với K node, worst-decile là ceil(0,1K), không mặc định một node.
- Dùng ít nhất ba seed cho pilot, mở rộng năm seed nếu compute cho phép; không coi các cửa sổ chồng lấn là quan trắc độc lập để kết luận thống kê. Báo số bước của cả hai nhánh, wall time, RAM, tensor bytes và metadata bytes; tuning budget ngang nhau. Global-only và Ditto cùng số vòng vẫn khác chi phí local.
- Kịch bản tối thiểu: non-IID tự nhiên; hạn chế mẫu một số node; giới hạn giờ quan sát; drift thời gian được kiểm soát; update delay/dropout. Mask/trễ mô phỏng có seed và log, không sửa raw DB. Mưa/giờ cao điểm là biến đổi ngữ cảnh tự nhiên, không tự động là concept drift.

## Hai người cùng làm gì trước?

| Mốc | Người A | Người B | Sản phẩm chung |
|---|---|---|---|
| Inventory và audit | 45 điểm / 41 key của A | 45 điểm / 41 key của B | Snapshot/hash, 82 hồ sơ cùng mẫu, danh sách node đủ/chưa đủ |
| Baseline | Đối chiếu toán và code nhánh Ditto global/personal | Kiểm chứng checkpoint, loader, λ tuning và protocol | Baseline Ditto tái lập, không chỉ hai codebase không so sánh được |
| Thiết kế | λ động và phân tích heterogeneity/shift | Aggregation quality/freshness và đo truyền thông | Một interface thống nhất, bốn ablation |
| Đánh giá | Review kết quả các node B | Review kết quả các node A | Báo cáo chung và trường hợp thất bại |

Công việc tiếp theo được đề xuất: export/freeze time series mới, điền hồ sơ train-only và dựng Ditto baseline có kiểm thử nhánh/personal state. Bản phân công vừa tạo không có nghĩa các bước này đã hoàn thành.

## Đọc trước khi chốt đóng góp

- [Ditto, ICML 2021](https://proceedings.mlr.press/v139/li21h.html): baseline và cách chọn λ; không đồng nhất với FedProx.
- [FedConD, 2021](https://arxiv.org/abs/2109.00151): đã nghiên cứu điều chỉnh regularization khi drift trong FL bất đồng bộ. Cần đối chiếu trước khi nhận cơ chế λ động là mới.
- [Adaptive Latent-Space Constraints in Personalized FL, 2025](https://arxiv.org/abs/2505.07525): đã khảo sát adaptive MMD trong khung Ditto; khác hướng penalty tham số đơn giản nhưng liên quan trực tiếp.
- [Federated Learning under Distributed Concept Drift, 2022](https://arxiv.org/abs/2206.00799): liên quan drift khác thời điểm giữa client; hữu ích khi thiết kế kịch bản so sánh.

Chọn một đóng góp hẹp, đo được trên dữ liệu này; không khẳng định “mới hoàn toàn” hoặc “cải thiện” chỉ từ ý tưởng/đổi tên thuật toán. Với mô phỏng trên DB tập trung, cũng không tuyên bố đã triển khai bảo vệ riêng tư phân tán thật.
