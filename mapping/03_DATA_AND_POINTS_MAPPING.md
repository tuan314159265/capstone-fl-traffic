# BẢN ĐỒ ÁNH XẠ DỮ LIỆU & 45 ĐIỂM QUAN TRẮC CỦA TRỌNG (DATA & POINTS MAPPING)

> **Mã tài liệu**: `mapping/03_DATA_AND_POINTS_MAPPING.md`  
> **Người thực hiện**: Trọng (Server & Đánh giá)  
> **Mục tiêu**: Ánh xạ chi tiết 45 điểm quan trắc giao thông thuộc quyền sở hữu của Trọng với cấp đường (FRC), ô thời tiết (Open-Meteo), và segment key liên kết.

---

## 1. Bản đồ Phân bổ 45 Điểm theo Nhóm Thu thập

```mermaid
pie title Phân bổ 45 Điểm của Trọng theo Nhóm thu
    "Khu vực Bến Thành (ben_thanh)" : 8
    "HCMC Bổ sung D (extra_1)" : 7
    "HCMC Bổ sung E (extra_2)" : 7
    "HCMC Bổ sung F (extra_3)" : 8
    "Nhóm Giao thông HCMC (traffic)" : 8
    "Nhóm Dòng chảy HCMC (traffic_flow)" : 7
```

---

## 2. Bảng Danh mục Chi tiết 45 Điểm của Trọng

| STT | Query Point ID | Tên Vị trí Nút Giao | Nhóm thu | Cấp đường (FRC) | Đặc tính Lưu thông | Ô Thời tiết (Open-Meteo) | Segment Key Rút gọn |
|:---:|:---|:---|:---:|:---:|:---|:---:|:---|
| 1 | `bt_01:road_point_candidate_01` | Ben Thanh vicinity sample 01 | ben_thanh | FRC3 | Đường nhánh đô thị | `om_107_1066` | `85268cfb...` |
| 2 | `bt_05:road_point_candidate_05` | Ben Thanh vicinity sample 05 | ben_thanh | FRC4 | Đường gom / nội bộ | `om_107_1066` | `4a232bbe...` |
| 3 | `bt_06:road_point_candidate_06` | Ben Thanh vicinity sample 06 | ben_thanh | FRC2 | Trục chính đô thị | `om_107_1067` | `b29d8130...` |
| 4 | `bt_07:road_point_candidate_07` | Ben Thanh vicinity sample 07 | ben_thanh | FRC2 | Trục chính đô thị | `om_107_1067` | `b29d8130...` |
| 5 | `bt_08:road_point_candidate_08` | Ben Thanh vicinity sample 08 | ben_thanh | FRC2 | Trục chính đô thị | `om_107_1067` | `39c942e0...` |
| 6 | `bt_11:road_point_candidate_11` | Ben Thanh vicinity sample 11 | ben_thanh | FRC2 | Trục chính đô thị | `om_107_1066` | `b29d8130...` |
| 7 | `bt_12:road_point_candidate_12` | Ben Thanh vicinity sample 12 | ben_thanh | FRC2 | Trục chính đô thị | `om_107_1066` | `39c942e0...` |
| 8 | `bt_15:road_point_candidate_15` | Ben Thanh vicinity sample 15 | ben_thanh | FRC2 | Trục chính đô thị | `om_107_1066` | `b29d8130...` |
| 9 | `te1_01:road_point` | HCMC bổ sung D01 | extra_1 | FRC2 | Trục chính kết nối | `om_107_1067` | `0ea75d1f...` |
| 10 | `te1_02:road_point` | HCMC bổ sung D02 | extra_1 | FRC3 | Đường kết nối quận | `om_107_1066` | `f5bf036f...` |
| 11 | `te1_07:road_point` | HCMC bổ sung D07 | extra_1 | FRC4 | Đường nội đô | `om_107_1067` | `1138e7c9...` |
| 12 | `te1_08:road_point` | HCMC bổ sung D08 | extra_1 | FRC0 | Đại lộ / Cao tốc chính | `om_106_1068` | `9a986755...` |
| 13 | `te1_09:road_point` | HCMC bổ sung D09 | extra_1 | FRC1 | Trục liên tỉnh / Vành đai | `om_109_1065` | `c11c1e87...` |
| 14 | `te1_11:road_point` | HCMC bổ sung D11 | extra_1 | FRC4 | Đường nội bộ khu dân cư | `om_106_1065` | `7350d06d...` |
| 15 | `te1_12:road_point` | HCMC bổ sung D12 | extra_1 | FRC3 | Đường phân phối | `om_108_1066` | `8f00b136...` |
| 16 | `te2_02:road_point` | HCMC bổ sung E02 | extra_2 | FRC3 | Đường gom | `om_107_1066` | `9b3a45b3...` |
| 17 | `te2_04:road_point` | HCMC bổ sung E04 | extra_2 | FRC4 | Đường nhánh | `om_106_1065` | `ffa6d356...` |
| 18 | `te2_06:road_point` | HCMC bổ sung E06 | extra_2 | FRC1 | Trục chính cấp 1 | `om_108_1066` | `9ecaa443...` |
| 19 | `te2_07:road_point` | HCMC bổ sung E07 | extra_2 | FRC2 | Trục chính cấp 2 | `om_109_1068` | `329a8729...` |
| 20 | `te2_09:road_point` | HCMC bổ sung E09 | extra_2 | FRC1 | Trục chính huyết mạch | `om_107_1067` | `57d84945...` |
| 21 | `te2_14:road_point` | HCMC bổ sung E14 | extra_2 | FRC3 | Đường phân phối khu vực | `om_107_1065` | `98d93e28...` |
| 22 | `te2_15:road_point` | HCMC bổ sung E15 | extra_2 | FRC1 | Trục lộ hướng tâm | `om_108_1068` | `8dc9eba2...` |
| 23 | `te3_01:road_point` | HCMC bổ sung F01 | extra_3 | FRC4 | Đường nội ô | `om_107_1066` | `a738b31f...` |
| 24 | `te3_04:road_point` | HCMC bổ sung F04 | extra_3 | FRC3 | Đường nhánh đô thị | `om_107_1067` | `41de2b32...` |
| 25 | `te3_05:road_point` | HCMC bổ sung F05 | extra_3 | FRC4 | Đường nội bộ | `om_108_1068` | `15957043...` |
| 26 | `te3_06:road_point` | HCMC bổ sung F06 | extra_3 | FRC4 | Đường nội bộ | `om_109_1066` | `359f4fcd...` |
| 27 | `te3_10:road_point` | HCMC bổ sung F10 | extra_3 | FRC4 | Đường nhánh | `om_109_1068` | `e82dd2c8...` |
| 28 | `te3_12:road_point` | HCMC bổ sung F12 | extra_3 | FRC2 | Trục chính đô thị | `om_108_1067` | `57d4f200...` |
| 29 | `te3_13:road_point` | HCMC bổ sung F13 | extra_3 | FRC3 | Đường phân phối | `om_107_1067` | `d18b3a7f...` |
| 30 | `te3_14:road_point` | HCMC bổ sung F14 | extra_3 | FRC4 | Đường nhánh khu dân cư | `om_107_1068` | `e0e47c3e...` |
| 31 | `traffic_01:road_point` | HCMC traffic cohort point 01 | traffic | FRC2 | Trục chính đô thị | `om_107_1066` | `b4b6396b...` |
| 32 | `traffic_02:road_point` | HCMC traffic cohort point 02 | traffic | FRC4 | Đường nhánh | `om_107_1066` | `a041080b...` |
| 33 | `traffic_05:road_point` | HCMC traffic cohort point 05 | traffic | FRC2 | Trục chính đô thị | `om_108_1066` | `60dc06e2...` |
| 34 | `traffic_08:road_point` | HCMC traffic cohort point 08 | traffic | FRC3 | Đường phân phối | `om_107_1066` | `ffad03ad...` |
| 35 | `traffic_09:road_point` | HCMC traffic cohort point 09 | traffic | FRC4 | Đường nhánh | `om_107_1067` | `c1ce8e61...` |
| 36 | `traffic_12:road_point` | HCMC traffic cohort point 12 | traffic | FRC2 | Trục chính đô thị | `om_108_1066` | `d2695be3...` |
| 37 | `traffic_13:road_point` | HCMC traffic cohort point 13 | traffic | FRC2 | Trục chính đô thị | `om_108_1067` | `0fcd1c4c...` |
| 38 | `traffic_15:road_point` | HCMC traffic cohort point 15 | traffic | FRC4 | Đường nội bộ | `om_107_1066` | `2dd58cb9...` |
| 39 | `tf_04:road_point` | HCMC flow cohort point 04 | traffic_flow | FRC1 | Trục chính huyết mạch | `om_106_1065` | `fb2d7492...` |
| 40 | `tf_07:road_point` | HCMC flow cohort point 07 | traffic_flow | FRC4 | Đường nhánh | `om_107_1066` | `37f3f521...` |
| 41 | `tf_08:road_point` | HCMC flow cohort point 08 | traffic_flow | FRC2 | Trục chính đô thị | `om_108_1068` | `4784ffcb...` |
| 42 | `tf_10:road_point` | HCMC flow cohort point 10 | traffic_flow | FRC4 | Đường nhánh | `om_107_1067` | `49bfcfbe...` |
| 43 | `tf_12:road_point` | HCMC flow cohort point 12 | traffic_flow | FRC5 | Ngõ hẻm / Đường nội bộ hẹp | `om_108_1066` | `bf5036e4...` |
| 44 | `tf_14:road_point` | HCMC flow cohort point 14 | traffic_flow | FRC1 | Trục liên vùng | `om_106_1066` | `de09507d...` |
| 45 | `tf_15:road_point` | HCMC flow cohort point 15 | traffic_flow | FRC3 | Đường nhánh | `om_108_1067` | `5bf6c334...` |

---

## 3. Quy tắc Ràng buộc Kỹ thuật cho Dữ liệu của Trọng
1. **Phát hiện Trùng lặp Đoạn đường (Physical Segment Deduplication)**:
   - 45 query points thực tế ánh xạ về **41 segment keys duy nhất**. Một số điểm (như `bt_06`, `bt_07`, `bt_11`, `bt_15`) quan trắc cùng 1 đoạn đường từ các hướng tiếp cận khác nhau.
   - Khi tạo sliding windows cho huấn luyện, hệ thống bắt buộc deduplicate theo cặp `(segment_key, time_slot)` để tránh gán trọng số thiên vị.
2. **Khóa Ánh xạ Thời tiết (Weather Cell Binding)**:
   - Khi tạo feature vector đầu vào, các ô thời tiết tương ứng trong bảng trên được trích xuất nhiệt độ và lượng mưa theo slot thời gian tương ứng từ bảng `weather_observations`.
