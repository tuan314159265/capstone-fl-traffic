# Khảo sát nguồn bổ sung và cách ghép dữ liệu — 02/11/2026

Mục tiêu: dự báo tốc độ đại diện của từng đoạn đường tại mốc t+15 phút. Thời tiết và sự kiện là đầu vào bổ sung. Nếu đổi thành trung bình tốc độ trong toàn khoảng 15 phút thì phải tạo nhãn mới; một lần poll TomTom không đo trung bình liên tục trong khoảng đó.

## Cập nhật mẫu thật ngày 03/11/2026

- `HERE_API` đã được thêm trong `.env`. `python data/scripts/probe_here.py` gọi một request bằng curl; key được truyền qua stdin config, không nằm trong argv/log/artifacts. Kết quả lúc 03:24:46 UTC: HTTP 200, sourceUpdated 03:23:28 UTC, **292 flow items** quanh Bến Thành bán kính 1 km. Có **229 real-time**, **63 historical** theo confidence của HERE; 292 items đều có shape. Không coi chúng là 292 client FL hoặc 292 tốc độ đo trực tiếp độc lập.
- HERE trả speed/freeFlow theo m/s, script đổi sang km/h. Theo [HERE Flow](https://docs.here.com/traffic-api/docs/flow): confidence >0.7 là real-time, 0.5<confidence<=0.7 là historical, 0<confidence<=0.5 là speed-limit based. Không áp dụng filter confidence của TomTom một cách máy móc cho HERE.
- Mẫu HERE: `data/raw/here_probe/20261103T032443Z/{summary.json,here.json,normalized.json}`. Ví dụ Duong Khanh Hoi: speed 18 km/h, free-flow khoảng 29 km/h, jam factor 2.3, confidence 0.95. Chưa map-match sang TomTom, chưa ghi DB/train hay chạy lịch thu mới.
- Curl Open-Meteo ví dụ Berlin trả HTTP 200. Mẫu Bến Thành cũng HTTP 200, valid 03:15 UTC (10:15 Việt Nam): 30.7°C, humidity 63%, wind 11.4 km/h, precipitation 0.1 mm trong interval 900 giây. Đây là output mô hình thời tiết. Mẫu: `data/raw/source_survey/20261103T032503Z/`.
- Đã cài OSMnx 2.1.1 trong `.venv` qua `requirements-geo.txt` và chạy `.venv/bin/python data/scripts/extract_osm_street.py`. Script dùng bbox nhỏ quanh Võ Văn Ngân (Thủ Đức), giữ hướng cạnh và filter tên Unicode. Toàn bbox có 1.941 node/4.327 cạnh có hướng. Phần tên Võ Văn Ngân có **75 cạnh có hướng và 42 endpoint node**; không diễn giải 42 node là 42 giao lộ độc lập hoặc 42 client có chuỗi speed.
- Graph artifacts: `data/raw/osm_streets/20261103T032728Z/` gồm `area.graphml`, `nodes.csv`, `nodes.geojson`, `edges.geojson`, `summary.json`. Cạnh hai chiều có thể xuất hiện hai lần theo hướng. Khác phạm vi không gian: mẫu HERE/Weather ở Bến Thành, graph mới ở Võ Văn Ngân; chưa thể join ba mẫu này thành dataset cùng vùng.
- Đã kiểm tra số record, phép đổi speed m/s→km/h, số feature GeoJSON, cú pháp script và whitespace diff. Không có training run mới trong đợt thử API này.

## Bằng chứng lấy mẫu trực tiếp

Đã chạy `data/scripts/probe_public_sources.py` trên hai API công khai, không cần key, không ghi DB và chưa đưa vào train.

Artifacts tại `data/raw/source_survey/20261102_feasibility/`: `survey.json`, `weather.json`, `osm.json`. Raw không commit Git; mỗi payload có SHA-256, endpoint, request và thời gian fetch trong manifest.

| Nguồn | Kết quả thực tế |
| --- | --- |
| Open-Meteo | HTTP 200, lấy lúc 08:33:28 UTC ngày 02/11. Current valid time 08:30 UTC: 28,5°C, 77% độ ẩm, 0,1 mm precipitation trong interval 900 giây, gió 2,9 km/h. Có 72 mốc theo giờ từ 01/11 đến 03/11, gồm cả lịch sử gần và dự báo tương lai; không phải 72 mẫu lịch sử hợp lệ cho backtest. Bảy biến hourly không có null trong mẫu này. |
| OSM/Overpass | HTTP 200, 544 OSM ways có geometry trong bbox 10.768–10.778 N, 106.692–106.704 E quanh Bến Thành. Tag lanes có 244/544, oneway có 237/544, maxspeed có 77/544. Số ways không phải số client FL hoặc số đoạn giao thông đã match. |

Lưới thời tiết được trả về tại 10.790861, 106.71088, khác tọa độ yêu cầu 10.7722, 106.698. Đây là output mô hình khí tượng trên lưới, không phải trạm tại giao lộ. Tài liệu Open-Meteo nêu dữ liệu 15 phút ngoài các vùng hỗ trợ độ phân giải cao được nội suy từ hourly. Không diễn giải việc nhiều node có cùng thời tiết là nhiều phép đo độc lập.

## Các nguồn có thể cung cấp gì

| Nguồn | Dữ liệu/trường hữu ích | Truy cập đã xác nhận | Cách dùng trong bài toán |
| --- | --- | --- | --- |
| TomTom Flow, đang chạy | currentSpeed, freeFlowSpeed, currentTravelTime, freeFlowTravelTime, confidence, roadClosure, frc, geometry | Collector/DB hiện có; hai key local đã cấu hình | Speed label và history. Các trường còn lại có thể làm feature sau khi audit chất lượng, chỉ dùng giá trị đã có tại t. |
| Open-Meteo | precipitation/rain (mm), temperature (°C), humidity (%), wind speed, weather code, visibility (m), valid time, grid coordinate | Đã lấy mẫu 200 tại Bến Thành | Join theo weather cell và thời điểm. Ưu tiên mưa, nhiệt độ, độ ẩm; thêm missing mask/age. |
| OpenStreetMap | osm way/node ID, geometry, highway, lanes, oneway, maxspeed, surface, bridge/tunnel nếu có | Đã lấy mẫu 200; các tag nhiều giá trị thiếu | Metadata tĩnh, topology để chia node và match nguồn. maxspeed là giới hạn tốc độ được gắn tag, không phải tốc độ thực tế. |
| HERE Traffic | current speed, free-flow, jam factor, confidence, traversability, geometry/location reference; incidents | API công bố; tài liệu coverage liệt kê Việt Nam. Chưa có key, chưa xác nhận đoạn ở TP.HCM trả dữ liệu | Nguồn speed thứ hai để đối chiếu cùng segment/time. Giữ riêng cột và provenance; chỉ hợp nhất sau kiểm định. |
| INRIX | segment speed, historical average/reference speed, travel time, congestion bucket; incidents | API cần token; chưa có credential, chưa xác minh phủ TP.HCM hoặc quyền lưu/nghiên cứu | Vai trò giống HERE nếu có quyền và coverage. Chưa đưa vào kế hoạch thu tự động. |
| Waze for Cities | jams: speedKMH hoặc speed, delay, length, level, geometry; alerts: type/subtype, location, pubMillis, reliability/confidence; irregularities: speed/regularSpeed, severity, timestamps | Cần Partner Hub và managed area được duyệt. Local WAZE_DATA_FEED_URL chưa có giá trị | Feature sự kiện, closure, jam gần segment; speed chỉ có ở một số sự kiện, không mặc định là chuỗi đầy đủ. Feed rỗng/lỗi không đồng nghĩa đường thông thoáng. |
| Google Routes | duration, staticDuration, distanceMeters, polyline; speedReadingIntervals NORMAL/SLOW/TRAFFIC_JAM nếu yêu cầu traffic-aware | Chưa có key. Policies hạn chế lưu/cache phần lớn response và cần kiểm tra quyền dùng cho ML | Đối chiếu ETA/traffic theo tuyến nếu được phép. Không gán route ETA hoặc category thành speed label của một đoạn. |
| Goong Directions v2 | route/leg/step distance, duration, geometry/polyline, directions | Tài liệu chính thức xác nhận schema; local chưa có key. Chưa xác nhận đây là live traffic speed hoặc quyền lưu/train | Routing/ETA crosscheck nếu cần. Dịch vụ autocomplete/geocode/place chỉ hỗ trợ vị trí; chưa có bằng chứng chúng bổ sung dynamic speed. |
| Cổng giao thông TP.HCM | UI có camera, sự cố, đóng đường và trạng thái giao thông | Xem được terms; chưa xác nhận API mở có hợp đồng schema và quyền tái sử dụng | Chỉ tích hợp khi có dataset/feed được cấp phép. Camera không trực tiếp sinh speed/count label nếu chưa có pipeline đo và kiểm định. |

Credential status ở trên chỉ kiểm tra các tên biến thường dùng trong `.env` local, không chứng minh tài khoản chưa tồn tại ở nơi khác.

## Cách ghép đề xuất

```mermaid
flowchart LR
    A[TomTom speed history] --> J[Join theo segment và prediction origin]
    B[Weather snapshots theo ô lưới] --> J
    C[OSM static road metadata] --> J
    D[Waze events khi được cấp feed] --> J
    J --> Q[Quality gate và missing masks]
    Q --> S[Snapshot có version và split thời gian]
    S --> M[GRU hoặc FL model]
    M --> Y[Speed tại t + 15 phút]
```

Giữ client theo segment/edge partition hiện tại. Weather cell, nguồn provider và tài khoản API là metadata/mapping, không tự tạo thêm client FL.

Một record feature minh họa:

```
segment_id, prediction_origin,
speed_history[8], hour_sin, hour_cos, weekday,
precipitation_mm, temperature_c, humidity_pct,
weather_available_at, weather_valid_at, weather_age_min, weather_missing,
road_class, lanes, lanes_missing, oneway, maxspeed, maxspeed_missing,
incident_count, incident_feed_available,
target_speed_at_t_plus_15
```

1. **Speed:** giữ target TomTom để benchmark có cùng ý nghĩa. Không tăng số mẫu độc lập khi bổ sung nhiều nguồn cho cùng segment/time.
2. **Weather:** lưu `fetched_at/available_at`, `valid_at`, `interval_seconds`, `model/grid` và raw units. Khi dự báo tại t, chỉ chọn record `available_at <= t`; có thể chọn forecast valid ở t+15 nếu forecast đó đã có trước t. Không lấy thời tiết đã sửa bằng dữ liệu tương lai của reanalysis rồi báo kết quả như dự báo online. Hourly precipitation thường là tổng giờ trước, không phải intensity tại một phút; không sao chép tổng mưa một giờ thành bốn tổng mưa 15 phút độc lập.
3. **OSM:** map TomTom geometry sang road graph bằng hình học/hướng/overlap, lưu match distance/score và version OSM. Tag thiếu giữ NULL/mask; không tự mặc định missing lanes=1 hoặc maxspeed thành measured speed. Một OSM way có thể cần chia tại các node giao nhau và theo hướng.
4. **Events:** ghép theo geometry ảnh hưởng và thời gian đã biết. Một feed fetch thành công nhưng không có event chỉ cho biết không có report phù hợp trong feed, không chứng minh không có ùn tắc. Lỗi feed phải để missing. Waze jam speed có sampling bias vì tập trung ở đoạn bị chậm; không thay thế nhãn TomTom tùy tiện.
5. **HERE/INRIX:** thu overlap tại cùng segment/time trước; đo sai khác theo giờ/loại đường/mức ùn tắc. Giữ từng nguồn riêng và đơn vị riêng, không average các confidence khác thang đo. Nếu thiếu ground truth độc lập, chỉ kết luận độ nhất quán giữa provider, không kết luận provider nào chính xác hơn.

## Orchestrator nhẹ cho EC2 hiện tại

Không cần thêm Kafka/Airflow cho 30 điểm. Dùng scheduler hiện có, một adapter/job độc lập cho mỗi nguồn và PostgreSQL để giữ run/checkpoint. Đây là thiết kế, chưa deploy lịch mới.

- Weather: ban đầu fetch mỗi giờ theo vài vị trí đại diện; dedup theo grid thực tế. Lưu cả lần fetch và các valid times; không gọi một lần cho mỗi traffic observation.
- OSM: snapshot ban đầu và cập nhật khi đổi vùng/node; không poll mỗi 15 phút.
- Waze: khi có quyền, theo cadence feed và budget, job độc lập với TomTom.
- HERE/INRIX: chỉ bật sau khi xác nhận coverage/retention/quota; thu shadow overlap trước.

Bảng đề xuất: `ingestion_runs`, `source_payloads`, `weather_cells`, `weather_values`, `segment_weather_mapping`, `road_metadata_versions`, `segment_source_matches`. Giữ `traffic_observations` và `provider_events` đã có. Các bảng mới cần migration riêng và schema version trước khi ghi thật.

Mỗi lần fetch lưu raw bất biến theo license, hash và run status trước normalize; retry có backoff/quota, key chống trùng phải non-null; lỗi parse ghi quarantine và số record bị loại. DB batch ghi transaction, checkpoint chỉ tiến sau commit. Dữ liệu đã nhận có thể replay từ raw, nhưng mẫu realtime bị bỏ lỡ khi mạng/provider down có thể không lấy lại được nếu nguồn không có archive; báo coverage thiếu thay vì hứa không mất dữ liệu tuyệt đối.

## Thứ tự thực nghiệm

- A: model hiện tại — 3 input gồm speed, sin(hour), cos(hour).
- B: A + precipitation + temperature + humidity + weather_missing/age; kiểm tra ablation mưa riêng.
- C: B + road metadata/missing masks nếu spatial matching đạt yêu cầu.
- D: C + incident features sau khi có feed.

Code hiện tại cố định `GRUBackbone(input_dim=3)` và builder chỉ sinh ba feature. Chưa có weather/OSM join trong model; cần đổi feature schema/input_dim và version checkpoint trước khi chạy B/C. So sánh cùng client, thời gian target, seeds và split; báo số mẫu giao nhau cùng kết quả trên toàn tập khả dụng để tránh thiên lệch do loại missing. Báo riêng MAE lúc mưa/không mưa và worst-node. Chưa có bằng chứng thời tiết sẽ làm MAE tốt hơn.

## Nguồn chính thức

- Open-Meteo API/units/time semantics: https://open-meteo.com/en/docs
- Historical forecast và lựa chọn archived runs: https://open-meteo.com/en/docs/historical-forecast-api
- OSM Overpass: https://wiki.openstreetmap.org/wiki/Overpass_API
- OSM license: https://www.openstreetmap.org/copyright
- HERE flow: https://docs.here.com/traffic-api/docs/how-to-request-flow-data
- HERE coverage công bố cho Traffic Vector Tile: https://docs.here.com/traffic-api/docs/traffic-vector-tile-traffic
- INRIX speed: https://docs.inrix.com/traffic/speed/
- Waze feed và đơn vị: https://support.google.com/waze/partners/answer/10618035?hl=en
- Waze schema: https://support.google.com/waze/partners/answer/13458165?hl=en
- Google Routes traffic categories: https://developers.google.com/maps/documentation/routes/traffic_on_polylines
- Google Routes policies: https://developers.google.com/maps/documentation/routes/policies
- Goong v2 schema: https://help.goong.io/kb/rest-api-v2/directions-rest-api-v2/directions-v2/
- HCMC terms: https://giaothong.hochiminhcity.gov.vn/TermOfUse/
