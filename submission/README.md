# Day 21 Submission — Nhóm 46 (gói `day21-g01`)

## Phiên bản công cụ & guideline

- **CVAT:** `CVAT 2.75.0` *(cập nhật nếu nhóm dùng bản khác)*
- **Toolkit:** `dms_lab 1.1.0`
- **Guideline / Schema:** `dms-lab-v1.1` (`bai3-v1+lab-v1.1`, 50 điểm mốc / 7 cụm skeleton)
- **Python:** `3.12.10` (Windows)
- **Gói dữ liệu:** `day21-g01` (`g01-c1`, `g01-c2`, `g01-c3` + 3 ảnh thật LaPa `g01-c1r`, `g01-c2r`, `g01-c3r`; `driver_id=drv-g01`)

## Lệnh chạy lại kết quả

Các lệnh được chạy từ thư mục gốc repo sau khi kích hoạt `.venv` và giải nén gói nhóm `day21-g01-package.zip` (không commit media hay `.env`):

```bash
# 1. Chuẩn bị & kiểm tra môi trường
python -m dms_lab prepare --manifest data/manifests/clips.csv --out data/prepared --seed 21
python -m dms_lab preflight --config config/lab.yaml --cvat on

# 2. Tạo task trên CVAT từng thành viên (dry-run trước, rồi --apply)
python -m dms_lab create-tasks --clips c1 --apply              # Thành viên A
python -m dms_lab create-tasks --clips c2 --apply              # Thành viên B
python -m dms_lab create-tasks --clips c3 --apply              # Thành viên C
python -m dms_lab create-tasks --clips c1 --replica 2 --apply  # Thành viên D (độc lập)

# 3. Xuất annotations-only lượt 1 (before) và kiểm tra sau khi gom 6 ZIP (đã làm sạch <owner>/<assignee>)
python -m dms_lab export --out exports/before
python -m dms_lab normalize --input exports/before --out work/before
python -m dms_lab check --input work/before --out reports/before

# 4. Sửa lỗi đã xác nhận trên CVAT, xuất lại lượt 2 (after) và chạy kiểm tra lại
python -m dms_lab export --out exports/after
python -m dms_lab normalize --input exports/after --out work/after
python -m dms_lab check --input work/after --out reports/after

# 5. Xuất bản gán độc lập (-r2) và đo đồng thuận trên phần chung (clip c1 + 3 ảnh tổng hợp)
python -m dms_lab export --replica 2 --out exports/overlap
python -m dms_lab normalize --input exports/overlap --out work/overlap
python -m dms_lab compare --ref work/after --pred work/overlap --intersect --out qc/agreement.json

# 6. Sinh phiếu QC và ra quyết định Release / Hold / Rework theo mẫu số từng tầng
python -m dms_lab qc --form-template qc/qc_form.csv
python -m dms_lab qc --input qc/qc_input_after.yaml --before qc/qc_input_before.yaml --out qc/qc_summary.json

# 7. Chạy 2 checker Bonus (A: Geometry & C: Eye signal) + tests + benchmark
python -m pytest -q submission/bonus/test_bonus.py
python -m submission.bonus.eval_benchmark
python -m dms_lab.student_extensions.run --module submission.bonus.geometry_checker --input work/after --out reports/x_geom
python -m dms_lab.student_extensions.run --module submission.bonus.eye_signal_checker --input work/after --out reports/x_eye
```

## Bảng đóng góp thành viên

| Thành viên | Vai trò | Đóng góp |
|---|---|---|
| A | Annotator `c1` | Gán clip `g01-c1` (`fatigue`) và 4 ảnh landmark (`g01-c1`, `g01-c1r`); sửa các flag xác nhận trên CVAT cho lượt `after`; tham gia phân xử bất đồng `c1` và ghi nhận ca khó `c1`. |
| B | Annotator `c2` | Gán clip `g01-c2` (`distraction`) và 4 ảnh landmark (`g01-c2`, `g01-c2r`); sửa các flag xác nhận trên CVAT cho lượt `after`; hỗ trợ review chéo flag `c3` và ghi nhận ca khó `c2`. |
| C | Annotator `c3` | Gán clip `g01-c3` (`occlusion`) và 4 ảnh landmark (`g01-c3`, `g01-c3r`); sửa các flag xác nhận trên CVAT cho lượt `after`; hỗ trợ review chéo flag `c2` và ghi nhận ca khó `c3`. |
| D | Annotator độc lập + Reviewer | Gán độc lập clip `g01-c1` và 3 ảnh tổng hợp (`--replica 2`) không xem bản của A; xuất 2 ZIP `overlap`; rà soát `reports/before/report.html`, lập `qc/review_log.csv`, chủ trì phân xử bất đồng `c1` và duyệt `qc/qc_form.csv`. |
| E | Lead · Data Engineer / QC / Report | Cấu hình repo/môi trường, chạy kiểm trên `fixtures/public/`, làm sạch PII trong các ZIP và gom 6 ZIP `before`/`after` + 2 ZIP `overlap`, chạy `normalize`/`check`/`compare`/`qc`, xây dựng & thực nghiệm 2 checker Bonus (A — Geometry, C — Eye Signal), tổng hợp `submission/report.md`, `submission/README.md` và kiểm soát an toàn trước khi gắn tag `day21-submission`. |

## Cấu trúc thư mục bài nộp

- `manifest/`: `clips.csv`, `frame_map.csv` của gói `day21-g01`
- `exports/before/`, `exports/after/`, `exports/overlap/`: 6 + 6 + 2 file ZIP annotations-only đã kiểm sạch thông tin cá nhân
- `normalized/`: toàn bộ đầu ra từ `normalize` trên `exports/after/`
- `qc/`: `before/`, `after/`, `review_log.csv`, `agreement.json`, `qc_form.csv`, `qc_summary.json`
- `report.md`: báo cáo tổng kết ca khó, số liệu trước/sau, phân xử và hạn chế
- `bonus/`: Bonus A (`geometry_checker.py`), Bonus C (`eye_signal_checker.py`), unit tests (`test_bonus.py`), benchmark (`eval_benchmark.py`, `benchmark_results.json`) và báo cáo FP/FN (`README.md`)
