# HERE watcher — 03/11/2026

**Hiện tại — 05/11 lúc 16:35 Việt Nam:** HERE đã dừng theo yêu cầu người dùng; timer disabled, service inactive, có marker chặn script và điều kiện systemd. Dữ liệu/counter được giữ, TomTom tiếp tục. Các mục triển khai bên dưới là lịch sử trước lúc dừng. Xem `infra/aws/.state/here-stop-receipt.json`.

**Cập nhật 05/11:** đã kiểm tra giá Traffic và phát hiện hạn chế dùng ML/AI trong HERE Platform Terms 6.4(f). Chưa chốt HERE làm dataset train chính khi chưa xác nhận quyền tài khoản. Xem [giá, quyền sử dụng và ngân sách](19_HERE_POLICY_AND_ACCOUNT_BUDGETS.md).

Cập nhật 04/11: đã kiểm tra watcher và triển khai lớp ghép OSM/HERE/TomTom tại `docs/17_OSM_HERE_TOMTOM.md`. HERE chuyển pha sang phút 13/28/43/58 để có dữ liệu trước TomTom, vẫn mỗi 15 phút; trạng thái lúc mới triển khai bên dưới là lịch sử ngày 03/11.

## Kết quả kiểm tra lịch sử

Key `HERE_API` đã xác nhận gọi được HERE Traffic v7 Flow. Endpoint này trả trạng thái hiện tại, không có tham số truy vấn lịch sử trong reference đang công bố. `confidence` thuộc nhóm historical chỉ mô tả cơ sở ước tính của tốc độ hiện tại, không biến response thành chuỗi dữ liệu các ngày trước.

Traffic Analytics là sản phẩm lịch sử riêng và yêu cầu license. Bảng coverage công khai tại thời điểm kiểm tra chưa liệt kê Việt Nam. Chỉ có API key Flow hiện tại nên **chưa xác nhận được quyền tải lịch sử cho tài khoản**; không ghi nhận một HTTP 403 giả định, không kết luận mọi hợp đồng HERE đều không có Việt Nam. Không tìm được đường tải lịch sử Việt Nam đã được xác minh với credential hiện có, nên triển khai watcher theo yêu cầu người dùng.

- https://docs.here.com/traffic-analytics/docs/readme
- https://docs.here.com/traffic-analytics/docs/get-started
- https://docs.here.com/traffic-api/reference/traffic-api-v7-getflow
- https://docs.here.com/traffic-api/docs/flow

## Đã triển khai và kiểm chứng

- EC2 hiện có, timer riêng `capstone-here.timer`, **mỗi 15 phút**, độc lập với 3 nhóm TomTom.
- Vùng đầu tiên: Bến Thành, tâm 10.7722 / 106.698, bán kính 1.000 m. Một request mỗi chu kỳ; không bật advancedFeatures.
- Giới hạn phần mềm **3.200 attempted requests/tháng UTC**, không phải xác nhận allowance của gói HERE. Config tại `infra/aws/here_watcher.json`; override bằng `HERE_MONTHLY_REQUEST_CAP` trong `.env` server.
- Dừng cùng đợt thu hiện tại: **2026-11-23 13:38:58 UTC**. Expiry service đã thêm bước dừng HERE trước backup/shutdown, không kéo dài thời gian EC2.
- Mẫu đầu lúc **2026-11-03 07:55:03 UTC / 14:55 Việt Nam**, sourceUpdated 07:53:28 UTC: **292 observations**, **291 geometry keys**, 235 real-time và 57 historical, 0 rejected.
- Hai mục trong batch có cùng geometry key nhưng payload khác. Giữ riêng bằng item hash; không gọi 292 observations là 292 đoạn vật lý/client FL. Cần xử lý xung đột và đối chiếu định danh khi xây dataset.
- Replay lại cùng raw batch: `already_ingested`, count observation không tăng. HERE timer và TomTom timer đều active sau triển khai. Ngân sách ban đầu 2: 1 request probe cũ + 1 lần watcher.
- SSM deployment/verification: `c7ad00e1-5178-41f1-907b-046628f10b3e`.

## Dữ liệu và chống mất/trùng

Migration additive `database/init/002_here_watcher.sql` tạo ba bảng riêng:

| Bảng | Nội dung |
| --- | --- |
| `here_ingestion_runs` | Run ID, vùng, scheduler slot, thời gian thu/cập nhật nguồn, HTTP/status, raw payload, hash, số inserted/duplicate/rejected |
| `here_flow_segments` | Geometry MultiLineString theo từng link, tên/chiều dài, geometry hash và first/last seen |
| `here_flow_observations` | Speed/free-flow/uncapped đã đổi m/s → km/h; confidence, data basis, jam factor, traversability, nguồn/run/hash |

Giữ `source_updated_at` và `collected_at` riêng. `slot_start` là bucket của scheduler, không được dùng thay thời gian quan sát; mẫu chạy thủ công đầu tiên có thể lệch lưới. Shape giữ riêng các link, không nối qua một đoạn giả giữa các geometry rời nhau; thứ tự/hướng được giữ trong hash.

Sau HTTP 200, lưu envelope gzip nguyên bản đã loại key nếu bị echo, bằng atomic rename vào `/var/lib/capstone-traffic/here/raw/*.pending.json.gz` **trước DB ingest**. DB commit xong mới đổi thành `.stored.json.gz`. Pending files được replay trước lượt fetch tiếp theo. PostgreSQL backup hiện tại chứa cả raw payload và bảng chuẩn hóa; file spool là lớp khôi phục thêm.

Khử trùng theo run ID và `(geometry key, source_updated_at, item hash)`. Khóa chính không NULL. Batch ghi transaction; lỗi một row dùng savepoint và có rejected count, raw vẫn còn để kiểm tra. HTTP/network errors chỉ log loại lỗi/status, không in URL có API key. Budget reserve trước request và một receipt mỗi area/slot tránh retry dồn. Không tự ghi tốc độ 0 khi mất nguồn.

Điều này giúp khôi phục dữ liệu **đã nhận được**; không thể lấy lại các snapshot realtime đã bỏ lỡ trong thời gian nguồn/mạng ngừng nếu không có archive. Watcher bắt đầu tạo lịch sử từ hôm nay, không tự bù các tuần trước.

## Theo dõi và replay

Trên EC2:

```bash
sudo systemctl status capstone-here.timer capstone-here.service
sudo journalctl -u capstone-here.service -n 30 --no-pager
sudo cat /var/lib/capstone-traffic/here/status.json
sudo cat /var/lib/capstone-traffic/here/request-budget.json
```

Replay một raw batch đã lưu không gọi API:

```bash
cd /opt/capstone-traffic
sudo docker compose -f docker-compose.yml -f infra/aws/compose.here.yml \
  --profile here run --rm --no-deps here_collector \
  --replay /raw/RUN_ID.stored.json.gz
```

Local deploy entrypoint: `python infra/aws/deploy_here_watcher_ssm.py`. Key được mã hóa RSA trước khi gửi SSM, không nằm trong command history. `.env` server chỉ được merge key/cap HERE; các key khác và DB password được giữ. Main deploy allowlist đã thêm HERE để lần deploy TomTom sau không xóa key này.

Kiểm tra local: `python -m unittest discover -s tests -p test_here_watcher.py -v` trong `.venv`, 4 tests pass; normalize lại toàn bộ mẫu thật 292 items pass. Kiểm tra live DB/replay đã hoàn thành trên EC2.

## Ghép OSM và TomTom sau thu thập

HERE hiện lưu riêng, chưa tự thêm client hoặc đổi nhãn trong benchmark TomTom. Geometry hash chỉ là định danh nội bộ của geometry, không bảo đảm provider segment ID ổn định qua các phiên bản. Dùng OSM làm road topology/metadata và làm nền spatial matching có xét hướng/overlap; lưu match confidence và map version. Không gán đoạn gần nhất theo khoảng cách một cách mù, không coi OSM node là cảm biến có lịch sử speed.

Chỉ đưa HERE vào train khi đã kiểm tra mapping, duplicate geometry, freshness, nguồn ước tính real-time/historical và split theo thời gian. Các benchmark cũ giữ nguyên snapshot.
