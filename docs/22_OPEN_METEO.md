# Thu Open-Meteo cho các điểm TomTom — 06/11/2026

Đã triển khai watcher trên EC2 hiện tại, lưu PostgreSQL/PostGIS và hiển thị trên https://3.107.21.103. Không cần API key. Chưa thêm các biến thời tiết vào GRU và chưa đổi output dự đoán tốc độ hoặc lịch huấn luyện.

## Vị trí và lịch thu

90 điểm đang hoạt động được gán vào 16 ô gom truy vấn rộng 0,1° (khoảng 11 km). Đây là lựa chọn gom request ban đầu, có thể bỏ sót mưa cục bộ; không phải 90 trạm đo độc lập hoặc lưới chính xác của mô hình Open-Meteo. Lưu riêng tâm truy vấn và tọa độ ô mô hình API trả về.

Watcher chạy ở phút **12, 27, 42, 57 mỗi giờ**, trước các lượt TomTom 00/15/30/45 khoảng ba phút. Mỗi lượt tối đa 16 request, tương đương 1.536/ngày nếu đủ 96 lượt. Có trần cục bộ **2.000/ngày, 50.000/tháng UTC, 100/giờ**, đếm cả request thất bại trước khi gửi. Không retry cùng ô trong cùng slot; 401/403/429 đặt marker pause bền vững. Bộ đếm này chỉ bao phủ watcher này, không biết request từ ứng dụng khác dùng chung IP.

Giữ deadline hiện có `2026-11-23T13:38:58+00:00`. Timer expiry đã bao gồm dừng weather trước backup/shutdown. HERE vẫn dừng.

## Các trường đã lưu

| Trường chuẩn hóa | Đơn vị / ý nghĩa |
|---|---|
| `temperature_c` | Nhiệt độ không khí ở 2 m, °C |
| `relative_humidity_pct` | Độ ẩm tương đối ở 2 m, % |
| `precipitation_mm` | Tổng giáng thủy trong `interval_seconds`, mm |
| `rain_mm` | Mưa trong `interval_seconds`, mm |
| `wind_speed_kmh` | Tốc độ gió ở 10 m, km/h |
| `weather_code` | Mã thời tiết WMO |
| `observed_at` | Thời điểm current do API trả về, UTC |
| `collected_at` | Thời điểm watcher nhận response, UTC |
| `interval_seconds` | Khoảng tích lũy/thời gian dữ liệu do API trả về, hiện 900 giây |
| `model_latitude`, `model_longitude` | Tọa độ ô mô hình API chọn |

Giữ raw JSON, SHA256, HTTP/status, run UUID, slot và cell để audit. Đây là **ước tính thời tiết từ mô hình**, không phải quan trắc trạm tại giao lộ. NULL được giữ NULL; không đổi dữ liệu thiếu thành 0. Mưa 0 là giá trị hợp lệ khi nguồn thực sự trả 0.

## Database và tính sẵn có theo thời gian

- `weather_cells`: geometry tâm ô EPSG:4326.
- `weather_point_assignments`: cấu hình gán điểm vào ô có phiên bản và thời điểm có trên hệ thống.
- `weather_ingestion_runs`: mỗi lần gọi, trạng thái và raw response.
- `weather_observations`: dữ liệu chuẩn hóa, khóa chống duplicate `(cell_id,observed_at,payload_sha256)`.
- `traffic_weather_latest`: lấy thời tiết đã biết tại mốc TomTom mới nhất.

View yêu cầu assignment đã tồn tại; **cả thời điểm nguồn lẫn thời điểm thu thời tiết phải ≤ mốc thu TomTom**, độ trễ của cả hai không quá 45 phút. Không lấy một response mới thu gán ngược cho các mốc cũ. Chất lượng TomTom còn phải đạt confidence ≥0,7 và tốc độ hợp lệ. Cờ eligible thể hiện tính sẵn có để chuẩn bị feature; chưa đưa dữ liệu vào pipeline train.

Raw envelope được spool gzip vào volume trước khi ghi DB; commit thành công mới đổi pending sang stored. Nếu DB lỗi, lượt sau replay pending; không phải gọi API lại để lấy cùng payload. Request UUID và constraint giúp replay không nhân đôi. Cần backup cả DB và volume nếu muốn giữ spool ngoài EC2.

## Xem và vận hành

Trên web, chọn một điểm ở **Bản đồ trực tiếp** để xem ô thời tiết mới nhất, thời điểm nguồn/thu và trạng thái có weather trước mốc TomTom. Giá trị card là current mới nhất, có thể khác dòng as-of dùng cho mốc TomTom; bảng view thể hiện chính xác dòng ghép. Tab **Database** có nhóm **Thời tiết**, mỗi bảng xem tối đa 10 dòng từ DB thực.

```bash
cd /home/tuan/Documents/School/261/DACN/capstone-fl-traffic
.venv/bin/python infra/aws/inspect_database_ssm.py --table weather_observations
.venv/bin/python infra/aws/inspect_database_ssm.py --table traffic_weather_latest
.venv/bin/python infra/aws/inspect_database_ssm.py --table weather_ingestion_runs
```

Trên EC2:

```bash
sudo systemctl status capstone-weather.timer --no-pager
sudo journalctl -u capstone-weather.service -n 30 --no-pager
# Dừng thu khi cần
sudo systemctl disable --now capstone-weather.timer
sudo systemctl stop capstone-weather.service
```

`data/scripts/prepare_weather_grid.py` tạo grid từ cấu hình nhóm TomTom; `collect_open_meteo.py` thu dữ liệu; `database/init/006_open_meteo.sql` định nghĩa storage/view. `infra/aws/deploy_context_data_ssm.py` là deployer đang dùng. Ba kiểm thử offline bao phủ đơn vị, NULL, thời gian tương lai/cũ, số không hợp lệ, giữ counter, cùng slot và pause.

## Khi đưa vào thực nghiệm

Bắt đầu có lịch sử watcher từ ngày 06/11. Chưa backfill thời tiết các tuần trước. Chỉ so sánh mô hình tốc độ-only với tốc độ+weather trên **cùng giao của những mốc có weather**, cùng split thời gian/seed/client; scaler fit train, thêm mask thiếu, không nội suy qua ranh giới split. Nhiều điểm dùng cùng ô weather không tạo thêm quan trắc thời tiết độc lập. Dữ liệu archive/reanalysis có thể dùng cho một thí nghiệm hồi cứu riêng nhưng không được coi là thông tin đã biết theo thời gian thực tại mốc dự đoán.

Attribution: [Weather data by Open-Meteo.com](https://open-meteo.com/), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [Tài liệu current weather](https://open-meteo.com/en/docs), [điều khoản API phi thương mại](https://open-meteo.com/en/terms), [giấy phép dữ liệu](https://open-meteo.com/en/licence).
