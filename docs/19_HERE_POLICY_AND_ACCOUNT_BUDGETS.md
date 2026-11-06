# HERE: giá, quyền dùng ML và ngân sách collector

> **Trạng thái mới nhất — 16:35 ngày 05/11/2026, UTC+7:** đã dừng HERE theo yêu cầu người dùng. Timer inactive/disabled, service inactive, không còn container thu HERE. Marker `/var/lib/capstone-traffic/here/disabled.json`, systemd condition và kiểm tra trong script ngăn tự gọi lại; TomTom timer vẫn active. Giữ nguyên budget, raw và 57.997 observations từ 199 ingestion runs. Lượt HERE cuối lúc 16:28:10. Receipt: `infra/aws/.state/here-stop-receipt.json`.

> Trần 3.000/tháng, 100/ngày và guard lỗi tài khoản đã chuẩn bị trong mã local, nhưng đợt triển khai guard HERE bị hủy khi người dùng chuyển sang yêu cầu dừng nguồn. Không ghi nhận chúng là cấu hình cloud đã áp dụng. Muốn dùng lại cần xác nhận billing/quyền dữ liệu, triển khai guard, seed counter và gỡ khóa dừng một cách chủ động; không chỉ start timer.

Kiểm tra ngày 05/11/2026. Tách ba vấn đề: số HTTP request của watcher, transaction tính theo gói HERE và quyền dùng dữ liệu để huấn luyện. Gọi API thành công không xác nhận hai vấn đề sau.

## Giá Traffic công khai đã kiểm tra

Nguồn: [HERE Base Plan Pricing](https://www.here.com/get-started/pricing), mở mục **HERE Real-Time Traffic → Traffic → Pricing details**.

| Traffic thường: transaction/tháng | Đơn giá trên trang được đọc |
| --- | --- |
| 0–5.000 | Free |
| 5.001–200.000 | €2,33 / 1.000 |
| 200.001–1.000.000 | €1,87 / 1.000 |
| Trên 1.000.000 | Contact us |

Modal ghi một transaction cho mỗi request. Base Plan là pay-per-transaction, không có daily transaction limit; trang nói giá chỉ là ước tính, thỏa thuận tài khoản quyết định giá cuối cùng. Chưa có phiên đăng nhập Subscription/Billing nên chưa xác minh gói, phương thức thanh toán, hóa đơn hoặc tổng usage tài khoản của người dùng.

Traffic thường khác Advanced Traffic: trang hiện mốc miễn phí Advanced Traffic là 2.500/tháng. [Flow documentation](https://docs.here.com/traffic-api/docs/flow) cho biết bật `advancedFeatures` chuyển sang nhóm Advanced Traffic. Collector của đồ án chỉ gửi `in` và `locationReferencing=shape`, không bật tham số này. Không dùng bảng giá geocoding, routing, tiles hay gói Limited cũ để suy ra quota của Traffic hiện tại.

Browser đọc được trang giá 200 và modal; legal page trả 403/503 khi mở trực tiếp, nhưng nội dung chính thức được chỉ mục tìm kiếm đọc được. Bản HTML/screenshot kiểm chứng giá ở `.state/here-pricing-public.html` và `.state/here-pricing-public.png`; text modal ở `.state/here-traffic-pricing-details.txt`. Đây là trang công khai, không phải hóa đơn tài khoản.

## Áp dụng vào watcher hiện tại

- Một vùng Bến Thành, một HTTP request mỗi 15 phút: 96/ngày; 2.880/30 ngày, 2.976/31 ngày.
- Trần phần mềm cấu hình: 3.200 attempted requests/tháng UTC, gồm probe được hạch toán. Đếm cả request được thử để giữ mức bảo thủ.
- Nhiều đoạn đường trong response không tự biến thành bấy nhiêu transaction, theo quy tắc một request/một transaction trên modal Traffic.
- Nếu đúng gói Traffic 5.000/tháng, chỉ có workload này và không đổi tham số/chu kỳ/vùng, lượng gọi theo lịch nằm dưới mức công khai. Các app/key dùng chung tài khoản có thể cộng usage mà watcher không thấy.
- Giới hạn 3.200 là guard của đồ án, không phải spending cap hay bảo đảm không có hóa đơn từ HERE.
- Expiry vẫn `2026-11-23T13:38:58+00:00`. Chưa có yêu cầu dừng watcher nên không tự đổi timer/cadence.

[HERE Limits and Quotas](https://docs.here.com/policies/docs/limits-and-quotas) nói vượt quota thường trả 429/503; các mã này còn có thể là throttling tạm thời. Không suy ra gói trả phí sẽ bị chặn ngay khi dùng hết free tier.

## Quyền dùng dữ liệu train: chưa xác nhận

[HERE Platform Terms](https://legal.here.com/us-en/terms/here-platform-terms), mục 6.4(f), hạn chế dùng HERE Materials với hệ thống ML/AI, gồm training/predictive analytics. Mục 6.4(j) quy định lưu ngoài Platform quá 30 ngày, có ngoại lệ cho một số mục đích nội bộ. Exhibit 2 mục 1.3 còn gắn việc prefetch/cache/store với cache headers của Location Services.

Không coi ngoại lệ lưu trữ là quyền train. Chưa xác minh thỏa thuận riêng cho tài khoản này; cần HERE xác nhận phạm vi nghiên cứu, lưu lịch sử, ML/FL, kết quả và việc công bố dữ liệu/model. Vì thế rút lại đề xuất trước đó về việc chốt HERE làm dataset train chính ngay. Benchmark hiện vẫn là TomTom; chưa có job train bằng HERE. Không tự xóa dữ liệu hoặc đổi watcher trong lúc khảo sát.

## TomTom tự dừng thế nào?

- Mỗi nhóm cố định một key và một bộ đếm; trần mặc định 18.000 attempted requests/tháng UTC. Không đủ ngân sách cho cả batch thì bỏ qua nhóm trước khi gọi.
- Guard mới đã triển khai: HTTP 401/403/429 được chuyển thành exit 41/43/49; scheduler ghi `_paused` vào counter của nhóm. Lượt sau bỏ qua nhóm cho đến khi kiểm tra tài khoản và gỡ trạng thái thủ công. 429 có thể là QPS nên cách dừng này là bảo thủ.
- Request đã chạy có thể hoàn tất; task còn chờ được hủy. Không chuyển nhóm hết quota sang key khác. Counter và dữ liệu đã thu được giữ nguyên.
- Giới hạn theo tháng tự mở cửa ngân sách vào tháng UTC mới; `_paused` do lỗi tài khoản không tự được xóa khi đổi tháng.
- Guard không biết request ngoài collector. Tài khoản trả phí hoặc ứng dụng khác vẫn cần kiểm tra riêng.

Code: `collect_tomtom.py`, `run_snapshot.py`; deploy qua `infra/aws/deploy_tomtom_guard_ssm.py`. Đã kiểm thử bảy trường hợp liên quan TomTom/HERE, triển khai AWS và xác nhận counter không đổi, cả hai timer active; không gọi thêm Traffic API để thử guard.

## Mở rộng thêm 45 điểm

Đã tạo `data/plans/tomtom_extra_45.json`: ba nhóm × 15 tọa độ ứng viên, lấy trung điểm các đường OSM trong snapshot Bến Thành, giữ attribution/version. Không có tọa độ trùng; chưa probe TomTom nên chưa biết số đoạn mới thực sự hoặc số cặp HERE đạt gate. File plan không phải input collector và chưa thêm vào cấu hình active.

Ba credential cần lưu trong `.env`:

```dotenv
API_TOMTOM_EXTRA_1=
API_TOMTOM_EXTRA_2=
API_TOMTOM_EXTRA_3=
```

Sau khi có key: probe với bộ đếm, loại đoạn TomTom trùng cả 45 điểm cũ lẫn nhóm mới, thay ứng viên không đạt, chuyển key mã hóa sang EC2, kích hoạt ba nhóm và xác nhận bản ghi đầu tiên trong DB/web. Không dùng key của nhóm cũ để probe thay key còn thiếu.
