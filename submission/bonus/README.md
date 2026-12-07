# Bonus Extensions — Nhóm 46 (Hướng A: Geometry & Hướng C: Eye Signal)

Hai bộ checker **chỉ đọc (read-only)** tuân thủ giao diện `Extension` trong `dms_lab/student_extensions/protocol.py`, sử dụng mã luật tiền tố `X_`, chạy trực tiếp qua `python -m dms_lab.student_extensions.run`, không sửa dữ liệu đầu vào và không gửi dữ liệu ra dịch vụ ngoài.

---

## 1. Tài liệu kỹ thuật tham khảo & Nguyên lý thiết kế

### Hướng A — Geometry (`submission/bonus/geometry_checker.py`)
- **Tài liệu đã đọc:**
  1. Cormen, Leiserson, Rivest & Stein (CLRS), *Introduction to Algorithms* (3rd/4th ed.), Ch. 33 — *Computational Geometry (Determining whether any pair of segments intersects)*.
  2. Hormann & Agathos (2001), *The point in polygon problem for arbitrary polygons*, Computational Geometry 20(3), 131–144.
  3. Chuẩn 50 điểm mốc / 7 cụm của khóa học (`config/skeleton50.yaml`, `STUDENT_LAB.md §4.3`).
- **Quy tắc (`X_GEOM_*`) và tính bất biến theo kích thước mặt:**
  - Tham chiếu kích thước `scale` lấy từ khoảng cách hai khoé mắt ngoài $\|p_{26} - p_{14}\|$ (fallback sang bề rộng face box hoặc đường chéo cụm điểm). Mọi sai số đều là tỉ lệ không thứ nguyên theo `scale` — **không dùng ngưỡng pixel cố định**.
  - Hệ trục cục bộ khuôn mặt `(u_right, u_down)` xoay theo vector $p_{14} \to p_{26}$ để chịu được nghiêng đầu (head roll ±25°).
  - `X_GEOM_EDGE_CROSSING` (`error`): phát hiện **giao cắt thực sự (proper intersection)** giữa hai cạnh không kề nhau bằng khoảng cách vuông góc có dấu vượt quá `0.005 * scale`. Các cạnh chạm đầu mút hoặc chồng đồng tuyến (mắt nhắm khít, môi khép kín — ca T06) **không bị báo nhầm**.
  - `X_GEOM_ID_ORDER` (`error`): phát hiện đảo thứ tự điểm (đảo khoé mắt/khoé miệng, đảo thứ tự trên cung mi/lông mày/sống mũi dọc trục cục bộ với sai số `0.06 * chain_span`), bắt được cả trường hợp đảo ID trên mắt nhắm/môi khép phẳng (T07).
  - `X_GEOM_INNER_OUTSIDE_OUTER` (`error`): phát hiện điểm thuộc `moitrong` (`42–49`) nằm ngoài đa giác `moingoai` (`30–41`) vượt quá biên dung sai `0.02 * scale` (T08). Kiểm tra khoảng cách tới biên trước phép point-in-polygon nên môi khép kín có diện tích đa giác ≈ 0 vẫn không báo nhầm.

### Hướng C — Eye Signal: EAR & PERCLOS Proxy (`submission/bonus/eye_signal_checker.py`)
- **Tài liệu đã đọc:**
  1. Soukupová & Čech (2016), *Real-Time Eye Blink Detection using Facial Landmarks*, Computer Vision Winter Workshop (CVWW 2016) — công thức 6-point EAR:
     $$\text{EAR} = \frac{\|p_{a1} - p_{b1}\| + \|p_{a2} - p_{b2}\|}{2 \, \|p_{c1} - p_{c2}\|}$$
     sử dụng đúng ánh xạ trong `config/skeleton50.yaml` (`left`: góc `[14, 18]`, cặp dọc `[[15, 21], [17, 19]]`; `right`: góc `[22, 26]`, cặp dọc `[[23, 29], [25, 27]]`).
  2. Dinges & Grace (1998, NHTSA P80) & *PERCLOS Review* (2023, PMC10108649) — định nghĩa P80 (tỉ lệ thời gian mí che ≥ 80%, tương ứng `eye=closed` trong guideline) và giới hạn cửa sổ đo chuẩn 60 giây.
- **Quy tắc (`X_EYE_*`) và kiểm soát mẫu số / phạm vi diễn giải:**
  - **Không tính EAR trên điểm khuất hoặc mẫu số suy biến (T18):** nếu bất kỳ điểm nào trong 6 điểm mắt không phải `visible` (`occluded`/`outside`/thiếu) hoặc khoảng cách ngang hai khoé mắt suy biến ($\le \max(10^{-3}\text{ px}, 0.02 \cdot \text{scale})$), `compute_ear()` trả về `None` (không bao giờ trả giá trị vô nghĩa).
  - `X_EYE_EAR_INVALID` (`review`): chỉ phát khi cả 6 điểm đều đánh dấu `visible` nhưng mẫu số ngang suy biến.
  - `X_EYE_EAR_MISMATCH` (`review`): đối chiếu chéo giữa `EAR` của ảnh anchor và nhãn `eye_left`/`eye_right` trong `states.csv` tại cùng `(clip_id, source_frame)` với vùng đệm `(0.14, 0.26)` (báo review khi `open` mà `EAR <= 0.14`, hoặc `closed` mà `EAR >= 0.26`).
  - `X_EYE_PERCLOS_LOW_COVERAGE` (`review`, T19): mẫu số PERCLOS proxy chỉ tính các frame `obs == "observed"` và `eye in {open, half, closed}` (loại trừ `unknown`, `occluded`, `outside`, `deleted`). Nếu `valid_frames == 0` hoặc `coverage < 80%`, trả `perclos_proxy = None`, `status = "insufficient"` và phát flag review.
  - `X_EYE_PERCLOS_EVENT_GAP` (`review`): khi `coverage >= 80%` và `perclos_proxy >= 15%` (với ≥ 16 frame `closed`) nhưng `events.csv` có 0 sự kiện `eyes_closed`, đề nghị reviewer kiểm tra xem có bỏ sót biên sự kiện hay chỉ là chớp mắt nhanh.
  - **Cảnh báo cửa sổ ngắn:** mọi clip dài < 60 s (như clip 16 s của lab) đều được gắn cờ `is_short_clip_proxy = True` và lưu caveat rõ ràng: **chỉ là PERCLOS proxy trên cửa sổ ngắn, không được diễn giải như PERCLOS chuẩn 60 s của NHTSA**.

---

## 2. Lệnh tái lập (chạy từ thư mục gốc repo)

```bash
# 1. Chạy unit tests (28 ca valid + invalid + CLI runner)
python -m pytest -q submission/bonus/test_bonus.py

# 2. Chạy benchmark định lượng (Precision/Recall/F1/FPR + đối chứng fixtures/public)
python -m submission.bonus.eval_benchmark

# 3. Chạy 2 checker trên dữ liệu đã chuẩn hoá (ví dụ work/after hoặc work/fx_clean)
python -m dms_lab.student_extensions.run --module submission.bonus.geometry_checker --input work/after --out reports/x_geom
python -m dms_lab.student_extensions.run --module submission.bonus.eye_signal_checker --input work/after --out reports/x_eye
```

---

## 3. Kết quả thực nghiệm & Đối chứng

Chi tiết từng ca lưu tại `submission/bonus/benchmark_results.json`.

### 3.1. Bộ unit test & benchmark tổng hợp (có cả ca hợp lệ, ca lỗi và ca biên đối kháng)

| Hướng Bonus | Unit tests (`pytest`) | Số ca benchmark | TP | FP | FN | TN | Precision | Recall | F1 | FPR | Thời gian TB / ca |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **A — Geometry** (`X_GEOM_*`) | 16 passed | 26 | 13 | 1 | 1 | 11 | **0.929** | **0.929** | **0.929** | 0.083 | 0.97 ms |
| **C — Eye signal** (`X_EYE_*`) | 12 passed | 18 | 8 | 2 | 2 | 6 | **0.800** | **0.800** | **0.800** | 0.250 | 0.92 ms |

- Trên các ca chuẩn (loại trừ 6 ca biên đối kháng thiết kế riêng để khảo sát FP/FN):
  - **Bonus A** đạt **100% Precision & 100% Recall** trên 24/24 ca chuẩn (bao gồm T06 mắt nhắm/môi khép, T07 đảo ID mở & nhắm, T08 môi trong ra ngoài môi ngoài ở nhiều tỉ lệ `0.35×`–`3.0×` và góc nghiêng `±25°`).
  - **Bonus C** đạt **100% Precision & 100% Recall** trên 14/14 ca chuẩn (bao gồm T18 điểm `occluded`/`outside`/mẫu số = 0 và T19 `coverage < 80%`/0 frame hợp lệ).

### 3.2. Đối chứng trên `fixtures/public/` (`fx_clean` và `fx_corrupt`)

| Fixture | Geometry flags | Eye signal flags | `EAR` (frame 20 / 70) | PERCLOS proxy (`fx01`, 4.0 s) |
|---|---:|---:|---|---|
| `fixtures/public/clean` | `0` | `0` | `L=0.3214, R=0.3214` / `L=0.3214, R=0.3214` | `21.8%` (24/110 valid, coverage `91.7%`, `proxy_short_clip`) |
| `fixtures/public/corrupt` | `0` | `0` | `L=0.3214, R=None (missing p27)` / `L=0.3214, R=0.3214` | `24.5%` (27/110 valid, coverage `91.7%`, `proxy_short_clip`) |

- Trên `fx_corrupt` frame 20 (lỗi C6 bị thiếu điểm `27`), `compute_ear` trả `None` (`missing_or_not_visible`) cho mắt phải thay vì gây crash hay tính sai EAR, đồng thời vẫn tính bình thường mắt trái (`0.3214`).
- Không có cảnh báo thừa nào trên cả hai fixture (không trùng lặp các luật nền của `dms_lab check`).

---

## 4. Phân tích False Positive (FP) và False Negative (FN)

### Hướng A — Geometry
- **FP (`G_VAL_12_extreme_profile_fold`):** Khi khuôn mặt quay nghiêng cực mạnh (> 60° yaw), hiệu ứng phối cảnh 3D có thể làm điểm đầu ngoài lông mày/môi gập ngược nhẹ trên mặt phẳng 2D trong khi chiều rộng chiếu ngang chưa nhỏ hơn `0.05 * scale`, gây cờ giả `X_GEOM_ID_ORDER`.
  - *Hướng khắc phục:* Dùng tỉ lệ bất đối xứng khoảng cách `nose-to-eye` làm chỉ báo yaw lớn để nới ngưỡng `order_rev_rel` trên mặt quay nghiêng.
- **FN (`G_INV_14_subtol_inner_excursion`):** Điểm môi trong `p44` nhô ra ngoài `moingoai` chỉ `1.5 px` (`0.011 * scale`), nhỏ hơn biên dung sai `0.02 * scale` dùng để tránh FP khi môi khép kín có sai số lượng tử hoá pixel.
  - *Đánh đổi:* Hạ biên xuống `0.005 * scale` sẽ bắt được lệch 1–2 px nhưng tăng FP mạnh trên các ảnh môi khép kín hoặc ảnh độ phân giải thấp; mức `0.02 * scale` giữ 0 FP cho ca T06.

### Hướng C — Eye Signal
- **FP 1 (`E_VAL_07_narrow_open_eye_stress`):** Người có khe mắt tự nhiên hẹp (`EAR ≈ 0.123`) khi đang mở mắt bình thường sẽ bị kích hoạt `X_EYE_EAR_MISMATCH`.
  - *Hướng khắc phục:* Mức độ cờ luôn đặt là `review` (không phải `error` cứng); trong hệ thống thực tế nên chuẩn hoá EAR theo baseline mắt mở của từng tài xế (`EAR / EAR_open_median`).
- **FP 2 (`E_VAL_08_frequent_short_blinks_stress`):** Tài xế chớp mắt nhanh liên tục (12 nhịp × 7 frame = 84 frame `closed`, `PERCLOS proxy = 17.5%`), nhưng mỗi nhịp < 16 frame nên hợp lệ là 0 sự kiện `eyes_closed` — `X_EYE_PERCLOS_EVENT_GAP` vẫn báo review để kiểm tra.
  - *Hướng khắc phục:* Bổ sung kiểm tra độ dài đoạn `closed` liên tục lớn nhất (`max_run >= 16`) nếu muốn thu hẹp phạm vi flag, tuy nhiên giữ mức `review` hiện tại hữu ích để phát hiện lỗi phân mảnh nhãn (mắt nhắm 20 frame bị nhảy 1 frame thành `half` ở giữa).
- **FN 1 (`E_INV_09_deadband_subtle_mismatch`):** Nhãn `eye_left=closed` nhưng `EAR = 0.218` rơi vào vùng đệm `(0.14, 0.26)` nên không bị bắt. Vùng đệm này là đánh đổi có chủ đích để tránh FP cho trạng thái `half` và mắt nheo.
- **FN 2 (`E_INV_10_short_missed_event_below_15pct`):** Bỏ sót đúng 1 sự kiện `eyes_closed` dài 20 frame trong clip 480 frame (`PERCLOS proxy = 4.2% < 15%`) không kích hoạt `X_EYE_PERCLOS_EVENT_GAP` (tuy nhiên ca bỏ sót này vốn đã được luật nền `EVENT_STATE_CONFLICT` trong `dms_lab check` bắt trực tiếp).

---

## 5. Kết quả chạy trên dữ liệu thật của Nhóm 46 (`work/after`)

Chạy trực tiếp cả 2 checker Bonus trên tập dữ liệu đã chuẩn hoá lượt cuối `work/after` (`1440` frame state, `600` điểm mốc trên `12` ảnh, `4` sự kiện):

- **Bonus A (`geometry_checker` → `reports/x_geom`):** **`0` flag** (`0 blocker, 0 error, 0 review`) — xác nhận cả 12 ảnh (gồm cả mắt nhắm `c1@24`, `c1@292`, `c1@143` và 3 ảnh thật LaPa) đều không có cạnh cắt nhau, không đảo thứ tự ID, và `moitrong` nằm gọn trong `moingoai`.
- **Bonus C (`eye_signal_checker` → `reports/x_eye`):** **`0` flag** (`0 blocker, 0 error, 0 review`) — toàn bộ tín hiệu EAR khớp chéo 100% với nhãn state và cả 3 clip đều vượt ngưỡng độ phủ `≥ 80%`:

| Clip | Độ phủ mắt quan sát (`valid/total`) | `closed` frames | PERCLOS proxy (16 s) | Trạng thái & cảnh báo |
|---|---:|---:|---:|---|
| `g01-c1` (`fatigue`) | `472 / 480` (`98,3%`) | `47` | `9,96%` | `proxy_short_clip` (16 s < 60 s, không diễn giải như PERCLOS 60 s) |
| `g01-c2` (`distraction`) | `472 / 480` (`98,3%`) | `7` | `1,48%` | `proxy_short_clip` (16 s < 60 s) |
| `g01-c3` (`occlusion`) | `436 / 480` (`90,8%`) | `15` | `3,44%` | `proxy_short_clip` (16 s < 60 s) |

Một số điểm đối chiếu EAR tiêu biểu trên `work/after`:
- `g01-c1` frame `143` (`asymmetric`: mắt trái `closed`, mắt phải `open`): `EAR_left = 0,0000`, `EAR_right = 0,3422`.
- `g01-c1` frame `24` & `292` (trong 2 sự kiện `eyes_closed`): `EAR_left = 0,0000`, `EAR_right = 0,0027`.
- `g01-c3` frame `170` (tay che mắt trái `outside`): `EAR_left = None (missing_or_not_visible)`, `EAR_right = 0,2932`.
- `g01-c3` frame `217` (kính râm che cả 2 mắt `outside`) & `g01-c2r` (kính râm `occluded`): cả hai `EAR = None`, không phát sinh cờ sai.
- `g01-c3` frame `95` (đeo khẩu trang, 2 mắt mở): `EAR_left = 0,3136`, `EAR_right = 0,3068`.
