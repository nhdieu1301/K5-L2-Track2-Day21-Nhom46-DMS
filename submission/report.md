# Báo cáo Lab Day 21 — Gán nhãn DMS & Kiểm tra chất lượng (Nhóm 46 · gói `day21-g01`)

---

## 1. Phạm vi dữ liệu và quy trình

- **Dữ liệu đầu vào (`day21-g01`, `guideline_version=dms-lab-v1.1`):**
  - 3 clip tổng hợp CFR 30 fps, dài 16,0 s (`480` frame/clip, `0..479`), `driver_id=drv-g01`, `license_id=CC0-synthetic`, `permission_ref=perm-synth-0001`:
    - `g01-c1` (`synthetic_rgb`, kịch bản `fatigue`)
    - `g01-c2` (`simulated_gray`, kịch bản `distraction` — ghi đúng `simulated_gray`, **không** diễn giải là ảnh NIR thật)
    - `g01-c3` (`synthetic_rgb`, kịch bản `occlusion`)
  - 12 ảnh mốc khuôn mặt (50 điểm / 7 cụm skeleton = `600` điểm): 9 ảnh trích từ 3 clip tổng hợp (3 ảnh/clip) và 3 ảnh khuôn mặt người thật từ dataset công khai **LaPa** (`g01-c1r`: quay nghiêng, `g01-c2r`: kính râm che khuất, `g01-c3r`: biểu cảm/há miệng; `LaPa-non-commercial-teaching`), chỉ dùng trong phạm vi bài lab, không phát lại hay commit ảnh.
- **Quy trình thực hiện:** A (`c1`), B (`c2`), C (`c3`) gán nhãn độc lập trên CVAT cục bộ; D gán **độc lập** bản thứ hai của `g01-c1` và 3 ảnh tổng hợp (`--replica 2`) không xem bài của A. E kiểm tra annotations-only, xóa thông tin `<username>`/`<email>` trong `<owner>`/`<assignee>` của `annotations.xml` vào thư mục mới (giữ nguyên bản gốc chỉ đọc), rồi chạy `normalize` → `check` → review/sửa trên CVAT → `normalize`/`check` lượt `after` → `compare --intersect` → 2 checker Bonus (A & C) → `qc`.

---

## 2. Kết quả kiểm tra trước và sau sửa lỗi (`before` → `after`)

### 2.1. Tổng hợp flag tự động (`dms_lab check`)

| Chỉ số | Lượt `before` | Lượt `after` | Biến động |
|---|---:|---:|---|
| Tổng số flag | **18** | **3** | Giảm 15 flag (-83,3%) |
| `blocker` | `0` | `0` | Đạt 0 blocker cả hai lượt |
| `error` | **8** | **0** | Sửa sạch 100% lỗi cấu trúc |
| `review` | **10** | **3** | Còn 3 cờ review hợp lệ đã có bằng chứng |

**Chi tiết xử lý 18 flag lượt `before` (ghi đầy đủ trong `qc/review_log.csv`):**
- `BAD_GROUP` (`1` error) + `MISSING_POINT_ID` (`7` error) ở `g01-c1r`: do box `face` và 7 cụm bị tách thành 2 group (`group 6` và `group 7`). Một lỗi gốc sinh 8 flag — A gộp lại thành 1 group duy nhất trên CVAT → **8/8 `fixed`**, hết sạch error ở lượt `after`.
- `REVIEW_FLAG` (`1` review) ở `g01-c1` frame `467`: `review_reason=partial_event` nhưng `can_review=false` → A bật `can_review=true` → **`fixed`**.
- `EVENT_DURATION` (`1` review) ở `g01-c1` frame `468..479`: `eyes_closed` dài 12 frame chạm biên cuối clip (`partial_end=1`), được công cụ ghi `pending` đúng theo §4.2 → **`false_positive`** (giữ nguyên ở `after`).
- `VISIBILITY_MIN` (`4` review) ở `g01-c2r`: B kiểm tra ảnh thật, thấy 2 lông mày lộ trên gọng kính nên sửa `longmaytrai`/`longmayphai` sang `visible` (**2 `fixed`**); giữ `mattrai`/`matphai` là `occluded` kèm `visibility_reason=sunglasses` do ước lượng được vị trí mắt qua dáng kính và bảo toàn tọa độ chấm LaPa (**2 `false_positive`** có bằng chứng).
- `OUTSIDE_REASON` (`2` review) + `VISIBILITY_MIN` (`2` review) ở `g01-c3_f00095.png`: khẩu trang che kín miệng (`moingoai`, `moitrong` đặt `outside`) nhưng quên `visibility_reason` → C thêm `visibility_reason=mask` (và thêm `mask` cho 2 điểm `occluded` của `songmui`) → **4/4 `fixed`**.
- **Lỗi ẩn phát hiện qua rà soát timeline thủ công (không do `check` tự báo):** ở lượt `before`, `g01-c3` có 4 đoạn `occluded` (`70..99`, `164..177`, `217..246`, `349..381`, tổng **107 frame**) đang để `review_reason=none`, `can_review=false` và `event=false`. Đối chiếu §4.1–4.2 và `fixtures/public/clean` (frame `95..119`), C đã sửa toàn bộ 107 frame này sang `review_reason=occlusion`, `can_review=true` và `yawn_event`/`eyes_closed_event`/`phone_event`/`gaze` = `unknown` ở lượt `after`.

### 2.2. Tỉ lệ lỗi đã xác nhận theo từng tầng (mẫu số tách riêng)

> Theo mục 7.2 guideline, không cộng gộp mẫu số giữa tầng frame state, điểm landmark và sự kiện.

| Tầng kiểm tra | Mẫu số (`sample_n`) | Lỗi xác nhận `before` (tỉ lệ) | Lỗi xác nhận `after` (tỉ lệ) | Lỗi nghiêm trọng chưa phân xử |
|---|---:|---:|---:|---:|
| `A_state_frames` | `1440` (3 × 480) | `108` (`7,50%`) | `1` (`0,07%`) | `0` |
| `A_landmark_points` | `600` (12 × 50) | `45` (`7,50%`) | `1` (`0,17%`) | `0` |
| `B_events` | `4` (3 confirmed + 1 pending) | `0` (`0,00%`) | `0` (`0,00%`) | `0` |

*(Ghi chú tính trung thực ở lượt `after`: vẫn ghi nhận 2 lỗi nhỏ không chặn — frame `467` của `g01-c1` bật `partial_event` sớm 1 frame trước `468` và 1 điểm `occluded` của `mattrai` trên `g01-c1r` còn `visibility_reason=none`. Cả hai đều ở mức rất nhỏ ≤ `0,17%`, không ảnh hưởng sự kiện hay cấu trúc.)*

---

## 3. Đo đồng thuận độc lập và phân xử bất đồng (`c1` vs `c1-r2`)

Kết quả từ `python -m dms_lab compare --ref work/after --pred work/overlap --intersect --out qc/agreement.json` (chỉ đo trên phần giao: clip `g01-c1` và 3 ảnh tổng hợp; đây là **mức đồng thuận giữa 2 annotator A và D**, không phải accuracy so với gold):

- **Events:** `TP = 2`, `FP = 0`, `FN = 0`, **`F1 = 1,000`** (`eyes_closed` `18..33` và `278..293` trùng khớp tuyệt đối `tIoU = 1,0`, `start_err = 0`, `end_err = 0`; cả hai đều đánh dấu `468..479` là `pending`).
- **Landmarks (3 ảnh tổng hợp = 150 điểm):** `points_expected = 150`, **`point_errors = 0`** (`150/150` đạt dung sai ±5 px), **`NME = 0,00589`**.
- **States:** `frames = 480`, `frames_any_error = 70`, `frame_error_rate = 14,58%`.
  - Mọi trường `eye_left`, `eye_right`, `eye`, `mouth`, `head`, `yawn_event`, `eyes_closed_event`, `phone_event` đều đồng thuận **100%** (`Cohen's kappa = 1,0` trên các trường đa lớp).
  - Toàn bộ 70 frame sai khác nằm ở duy nhất trường **`gaze`** (`agreement = 85,42%`): trên các đoạn mắt `closed`/`half` (`17..35`, `230..248`, `277..296`, `468..479`), **A** giữ `gaze=road` còn **D** chuyển sang `gaze=unknown`.

**Phân xử bất đồng (Adjudication):**
- Đối chiếu trực tiếp với fixture chuẩn của khóa học (`fixtures/public/clean`: đoạn `30..49` khi `eye=closed` vẫn giữ `gaze=road`, không chuyển sang `unknown` khi không có vật che mắt), A, D và E thống nhất **chốt theo bản của A (`gaze=road`)** cho bản cuối `after` và xác nhận `reference_ok: true`.

---

## 4. Phân tích các ca khó tiêu biểu & Kiểm chứng chéo bằng Bonus A/C

- **Clip `g01-c1` (`fatigue`):**
  - Mắt bất đối xứng (`140..147`, 8f): `eye_left=closed`, `eye_right=open` → tổng hợp `eye=unknown`, `review_reason=asymmetric`, `can_review=true`. Kiểm chứng bằng Bonus C tại anchor `f143`: `EAR_left = 0,000`, `EAR_right = 0,342` (khớp tuyệt đối).
  - Ngáp sát ngưỡng (`331..359`, 29f): thiếu 1 frame so với ngưỡng `≥ 30 frame` → giữ `mouth=yawn` nhưng `yawn_event=false`.
  - Chớp mắt ngắn (`193..195`, 3f): `eyes_closed_event=false`; hai đoạn nhắm mắt `18..33` (16f) và `278..293` (16f) đạt ngưỡng → `confirmed` (`EAR` tại `f24`, `f292` ≈ `0,000–0,003`); đoạn `468..479` (12f) chạm biên cuối clip → `pending` (`partial_end=1`).
- **Clip `g01-c2` (`distraction`, `simulated_gray`):**
  - Tài xế ra khỏi khung hình (`118..125`, 8f): đặt track `outside` → normalizer ghi `unknown`, không nối nhãn qua.
  - Phân biệt `head=down/gaze=other` (`55..79`, 25f) với `head=down/gaze=phone` (`267..295`, 29f — sát ngưỡng 30f nên `phone_event=false`) và `head=right/gaze=side` (`162..180`, `211..228`).
- **Clip `g01-c3` (`occlusion`):**
  - Đoạn nhắm mắt bẫy 15 frame (`15..29`): đúng 0,5 s nhưng chưa vượt > 0,5 s (`≥ 16 frame`) → `eyes_closed_event=false`.
  - Bốn đoạn che khuất: khẩu trang (`70..99`, `349..381`), tay che mắt trái (`164..177`), kính râm che cả 2 mắt (`217..246`) đều được sửa sang `review_reason=occlusion`, `can_review=true` và đặt event tương ứng = `unknown`; đoạn ngáp `282..311` (30f) → `yawn` confirmed.
  - Kiểm chứng Bonus C: tại `f170` (tay che mắt trái) `EAR_left = None`, `EAR_right = 0,293`; tại `f217` (kính râm) cả hai `EAR = None`; tại `f95` (khẩu trang) `EAR = 0,314 / 0,307`.
- **3 ảnh thật LaPa (`g01-c1r`, `g01-c2r`, `g01-c3r`):**
  - `g01-c1r` (quay nghiêng): gộp 1 group duy nhất, đặt `longmayphai`/`matphai` là `outside` + `visibility_reason=pose`.
  - `g01-c2r` (kính râm): lông mày lộ trên gọng kính đặt `visible`, 2 mắt sau kính đặt `occluded` + `sunglasses` để bảo toàn tọa độ ước lượng.
  - `g01-c3r` (biểu cảm): đủ 50/50 điểm `visible`, 0 cờ hình học (Bonus A) và `EAR = 0,226 / 0,206` (Bonus C).
- **2 checker Bonus trên `work/after`:** Bonus A (Geometry) = **`0` flag**, Bonus C (Eye Signal) = **`0` flag** (PERCLOS proxy 16 s: `c1 = 9,96%`, `c2 = 1,48%`, `c3 = 3,44%`, độ phủ `90,8%–98,3%`, đều gắn caveat cửa sổ ngắn `< 60 s`). Chi tiết thuật toán, 28 unit test, benchmark Precision/Recall và phân tích FP/FN nằm ở `submission/bonus/README.md`.

---

## 5. Quyết định QC (`qc/qc_summary.json` & `qc/qc_form.csv`)

- **Lượt `before`:** **`Hold`** — chưa hoàn tất phân xử overlap (`reference_ok=false`, `review_complete=false`), đồng thời tỉ lệ lỗi đã xác nhận ở cả tầng `A_state_frames` (`7,50%`) và `A_landmark_points` (`7,50%`) đều nằm trong khoảng `(5%, 10%]` (mức `Rework (partial)`).
- **Lượt `after`:** **`Release`** — mọi tầng đều ≤ `0,17%` (≪ 5%), `permission_ok=true`, `reference_ok=true`, `guideline_ok=true`, `coverage_ok=true`, `review_complete=true`, `0` lỗi nghiêm trọng chưa phân xử, `0` blocker và `0` error. Toàn bộ 54/54 mục trong `qc/qc_form.csv` đạt `pass`.
- **Phạm vi kết luận:** Quyết định `Release` chỉ áp dụng cho mẫu đã kiểm tra trong gói `day21-g01`, **không** phải kết luận năng lực sản phẩm hay tiêu chuẩn Euro NCAP.

---

## 6. Hạn chế và rủi ro

1. **Tính đại diện của dữ liệu tổng hợp:** Ba video và 9/12 ảnh là nhân vật hoạt hình tổng hợp (`synthetic_rgb` và `simulated_gray`). Kênh `simulated_gray` chỉ là ảnh xám mô phỏng, không tái tạo được đặc tính quang học của camera NIR/IR thật trong cabin (phản xạ tròng kính, biến thiên đồng tử, nhiễu thiếu sáng).
2. **Hạn chế trên 3 ảnh thật LaPa:** Ảnh chụp đời thường ngoài bối cảnh cabin xe và nhãn gốc LaPa không chứa trạng thái `visible`/`occluded` từng điểm; trên `g01-c1r`, việc đặt 13 điểm mắt/lông mày bị khuất sang `outside` tuân thủ guideline che khuất nhưng làm khuyết tọa độ khi đối chiếu vị trí với nhãn gốc LaPa.
3. **Giới hạn của checker tự động và đồng thuận nội bộ:** Cả `dms_lab check` lẫn 2 checker Bonus chỉ phát hiện vi phạm cấu trúc/hình học/tín hiệu chéo và xuất flag cần xem lại, **không đo độ chính xác (`accuracy: not_evaluated`)**. Phép `compare --intersect` chỉ đo đồng thuận giữa A và D trên `g01-c1` và 3 ảnh tổng hợp (chưa có overlap trên `c2`, `c3` hay ảnh thật LaPa), nên sai lệch hệ thống cùng chiều (ví dụ biên `29` vs `30` frame ở `g01-c2`) vẫn cần đối chiếu với gold độc lập để kiểm chứng tuyệt đối.
4. **Giới hạn thời lượng 16 s & quy ước metadata:** Clip dài 16 s chỉ cho phép tính **PERCLOS proxy cửa sổ ngắn**, tuyệt đối không tương đương PERCLOS chuẩn 60 s của NHTSA. Ngoài ra ở `g01-c1`, thuộc tính văn bản `face_uid` trên box `face` bị bỏ trống trong CVAT nên normalizer tự sinh fallback theo tên ảnh + group (`#g3/#g4/#g8/#g9`), cần rà soát bổ sung thành quy tắc bắt buộc trong vòng QC tiếp theo; bản thân schema `dms-lab-v1.1` vẫn là bản đề xuất cần phê duyệt trước khi đưa vào vận hành thực tế.
