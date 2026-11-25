# Protocol chia thời gian 50% / 15% / 15% / 20%

**Quyết định ngày 12/11/2026:** chia dữ liệu bên trong các client theo bốn khoảng thời gian chung. Đây là protocol thống nhất để triển khai tiếp; chưa thay loader/config, chưa chạy lại benchmark hoặc thao tác DB thật.

## 1. Bốn phần và quyền sử dụng

| Tập | Tỷ lệ dự kiến | Khoảng trên trục thời gian chung | Công dụng |
|---|---:|---|---|
| `train` | 50% | Từ đầu đến mốc 50% | Học nhánh global và personalized; fit scaler, histogram/profile, cluster và rule học từ dữ liệu |
| `validation` | 15% | Từ mốc 50% đến mốc 65% | Chọn λ, siêu tham số, policy và checkpoint; không cập nhật gradient bằng validation trong protocol này |
| `test_local_aux` | 15% | Từ mốc 65% đến mốc 80% | Đánh giá local theo node, báo cáo phụ sau khi chốt mô hình; không tune/fit hoặc tiếp tục học bằng tập này |
| `test_final` | 20% | Từ mốc 80% đến cuối | Holdout chính: đánh giá global trên toàn mạng và so sánh personalized/baseline trên chính các mẫu đó |

“50–15–15” là phần trăm thời gian dữ liệu trong mỗi client, **không phải số client hoặc cách chia việc giữa hai người**. Bản phân công 45–45 điểm tiếp tục là metadata người phụ trách; không thay đổi client FL hoặc key collector.

20% cuối được giữ để test mô hình global theo ý tưởng ban đầu, đồng thời đánh giá cả mô hình cá nhân để có phép so sánh trên cùng dữ liệu. Không đặt MAE global của 20% cuối cạnh MAE personalized của 15% trước rồi quy mọi khác biệt cho thuật toán.

## 2. Cắt theo cùng thời gian, không theo số dòng riêng từng node

1. Freeze snapshot và chọn một khoảng khảo sát chung, với các slot target trên lưới 15 phút; ghi UTC, timezone hiển thị, source hash và danh sách client ứng viên.
2. Xác định ba cutoff toàn mạng tại các vị trí tích lũy **50%, 65%, 80%**. Mọi client dùng cùng ba cutoff này.
3. QC/dedup segment-slot và tạo cửa sổ theo cùng quy tắc. Quan trắc thiếu không làm cutoff của một node chạy sang tương lai hơn node khác; không nội suy qua gap để ép đủ tỷ lệ.
4. Đếm số cửa sổ hợp lệ thực tế và điều kiện đủ mẫu cho từng client/từng tập. Tỷ lệ thời gian không bảo đảm tỷ lệ số mẫu nhận được đúng 50/15/15/20.

Để tái lập trên lưới rời rạc, có thể chốt cách làm tròn bằng vị trí tích lũy `floor(0.50*N)`, `floor(0.65*N)`, `floor(0.80*N)` của **N slot target chung** đã chọn. Ghi cách làm tròn và UTC cutoff vào manifest; không tính N lại độc lập sau QC của mỗi client. Tỷ lệ có thể lệch nhẹ do làm tròn và cửa sổ bị loại. Nếu không đủ mẫu cho bốn tập thì báo trạng thái chưa đủ và điều chỉnh thiết kế trước khi mở test, không âm thầm đổi cutoff riêng cho node.

Tất cả khoảng dùng dạng nửa kín `[start, end)`: target đúng tại cutoff thuộc tập phía sau. Không có target timestamp thuộc hai tập.

## 3. Cửa sổ đầu vào và nhiều horizon

- Chia theo **target timestamp**, không chia ngẫu nhiên các dòng hoặc các cửa sổ đã trộn.
- Lịch sử đầu vào được phép thuộc khoảng trước nếu thực sự đã có ở thời điểm dự báo; không dùng nhãn tương lai hoặc response thu sau anchor làm feature.
- Khi thêm +30/+60 phút, mọi target của một cửa sổ phải cùng một tập. Cửa sổ có target vượt qua ranh giới hai tập bị loại theo quy tắc thống nhất.
- QC, history length, horizon và missingness có thể làm số cửa sổ giữa các tập khác tỷ lệ thời gian. Báo riêng số slot và số cửa sổ.
- Mốc đang chạy trong pilot là +15 phút; protocol này không tự kích hoạt thêm horizon.

## 4. Phần “test global” không yêu cầu một client server mới

Giữ 20% cuối tại từng client để đánh giá cùng global checkpoint. Có thể lấy metric/error sums từ từng client rồi tổng hợp toàn mạng; không phải dành 20% raw data để train thêm một model server hoặc tạo thêm một client.

Trên cùng `test_final`, đánh giá global checkpoint, personalized checkpoint từng client và các baseline có liên quan. Giữ cùng target/client hợp lệ giữa các phương pháp, báo rõ node bị loại. Đây là đánh giá **thời gian tương lai tại các client đã tham gia học**, không tự là bài test client chưa từng gặp; unseen-client là thí nghiệm riêng.

Giữ report của hai test riêng: `test_local_aux` là đánh giá phụ; `test_final` là nguồn kết luận chính. Không gộp hai tập thành một con số không có nhãn. Metric toàn mạng báo macro/micro MAE, RMSE, nhóm yếu và per-node; tham khảo [định nghĩa và protocol benchmark](14_EXPERIMENT_REPORTS.md).

## 5. Khóa trước test và bảo vệ tính độc lập

- Profile dị biệt, scaler/bin/cluster và các thành phần fit từ dữ liệu chỉ dùng `train`.
- Chọn λ, config, rule và checkpoint chỉ bằng `validation`; ghi ngày/giờ khóa cùng code/config hash **trước khi xem kết quả bất kỳ tập test nào**.
- `test_local_aux` không phải tập adaptation để tiếp tục gradient training. Nếu dùng kết quả của nó để sửa phương pháp, phải ghi đó là development data đã xem, không tiếp tục gọi nó là test độc lập.
- `test_final` tuyệt đối không dùng chọn phương pháp, λ, trọng số aggregation, nhóm node thuận lợi hoặc checkpoint. Không dùng nhãn/metric test để cập nhật personalized model trong phép đánh giá holdout chính.
- Scenario online/prequential có adaptation cần đặc tả riêng, chỉ học sau khi nhãn thật đến và không trộn kết quả của nó với holdout offline dưới cùng tên.

Không cần đợi hết thời gian thu mới chốt phần train/validation nếu các mốc đã được định trước; nhưng mọi dữ liệu dùng tuning phải đã có tại thời điểm sử dụng. Không tự suy các cutoff mới từ lịch ngày của kế hoạch ba tập cũ.

## 6. Những gì cần lưu trong manifest/report khi triển khai

- Protocol/version, tỷ lệ `[0.50, 0.15, 0.15, 0.20]`, start/end UTC, ba cutoff và cách làm tròn.
- Snapshot/hash, sample interval, history/horizons, QC và quy tắc dedup/cửa sổ qua ranh giới.
- Stable client/segment IDs, số slot/cửa sổ thực tế của cả bốn tập và lý do loại client.
- Global objective/aggregation policy, seed, code/config hash, checkpoint đã chọn và thời điểm khóa.
- Metrics/predictions gắn riêng nhãn `test_local_aux` hoặc `test_final`, model role `global` hoặc `personalized`, cùng run/client/target/horizon.

Các tên này là giao diện cần triển khai, không phải khẳng định loader/report hiện đã hỗ trợ bốn tập.

## 7. Quan hệ với tài liệu/lịch cũ

Protocol mới thay **phần kế hoạch** 18 ngày train/5 ngày validation/5 ngày test hoặc lịch train 07–14, validation 15–17, test 18–20/11 từng đề xuất. Ngày bắt đầu/kết thúc khảo sát và UTC cutoff mới còn phải ghi vào manifest trước khi chạy chính thức.

Pilot/code ba tập 60/20/20 và các số đo lịch sử vẫn giữ đúng protocol cũ của chúng; không đổi nhãn kết quả đã có sang 50/15/15/20. File chia việc Excel và script dựng lịch cũ chưa được sửa trong đợt cập nhật tài liệu này; các mốc chia dữ liệu ba tập trong đó là bản đề xuất cũ, không được dùng làm cutoff của protocol mới. Lịch EC2 tự dừng và deadline báo cáo không bị thay đổi.

Cần thực hiện riêng sau: loader bốn tập, cấu hình/report tương ứng, kiểm tra không trùng target giữa tập, minimum samples và chọn checkpoint không đọc test. Đợt này chỉ ghi quyết định và liên kết tài liệu; không thay code hay chạm DB.
