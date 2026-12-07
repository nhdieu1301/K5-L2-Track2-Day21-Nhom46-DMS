"""Unit & integration tests for Group 46 Bonus A (Geometry) and Bonus C (Eye Signal).

Run with:
    python -m pytest -q submission/bonus/test_bonus.py
"""
from __future__ import annotations

import copy
import csv
import math
from pathlib import Path

import pytest

from dms_lab.config import load_config
from dms_lab.student_extensions import run as ext_run
from dms_lab.student_extensions.protocol import Extension, ExtensionContext
from submission.bonus.eye_signal_checker import (
    EXTENSION as EYE_EXT,
    EyePoint,
    compute_clip_perclos,
    compute_ear,
)
from submission.bonus.geometry_checker import (
    EXTENSION as GEOM_EXT,
    proper_segment_intersect,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


# ---------------------------------------------------------------------------
# Pure geometric test-fixture builders (in-memory dict rows only; no media)
# ---------------------------------------------------------------------------
def make_canonical_landmarks(
    *,
    clip_id: str = "t01",
    source_frame: int = 20,
    face_uid: str = "t01-drv",
    scale: float = 1.0,
    roll_deg: float = 0.0,
    left_eye_closed: bool = False,
    right_eye_closed: bool = False,
    lips_closed: bool = False,
    mouth_open_scale: float = 1.0,
) -> tuple[list[dict], list[dict]]:
    """Build a valid 50-point landmark set + face bbox around center (320, 240)."""
    cx, cy = 320.0, 240.0
    cfg = load_config()
    pt_to_sk = cfg.point_to_skeleton

    # Canonical coordinates around origin (inter-ocular outer p14..p26 = 136 px at scale=1)
    raw: dict[int, tuple[float, float]] = {}

    # Eyebrows: 0..4 (left), 5..9 (right)
    for i, x in enumerate((-74.0, -60.5, -47.0, -33.5, -20.0)):
        y = -28.0 - 5.0 * math.sin(math.pi * i / 4.0)
        raw[i] = (x, y)
    for i, x in enumerate((20.0, 33.5, 47.0, 60.5, 74.0)):
        y = -28.0 - 5.0 * math.sin(math.pi * i / 4.0)
        raw[5 + i] = (x, y)

    # Nose bridge: 10..13
    for i, y in enumerate((-5.0, 12.0, 29.0, 46.0)):
        raw[10 + i] = (0.0, y)

    # Left eye: 14..21 (corners -68 and -24 -> span 44; open height ~ 14 -> EAR ~ 0.31)
    def build_eye(start_id: int, x0: float, x4: float, closed: bool) -> None:
        xs = [x0 + (x4 - x0) * k / 4.0 for k in range(5)]
        dy_top = 0.0 if closed else 7.5
        dy_mid = 0.0 if closed else 9.5
        dy_bot = 0.0 if closed else 6.5
        raw[start_id + 0] = (xs[0], 0.0)
        raw[start_id + 1] = (xs[1], -dy_top)
        raw[start_id + 2] = (xs[2], -dy_mid)
        raw[start_id + 3] = (xs[3], -dy_top)
        raw[start_id + 4] = (xs[4], 0.0)
        raw[start_id + 5] = (xs[3], dy_bot)
        raw[start_id + 6] = (xs[2], dy_bot + (0.0 if closed else 1.5))
        raw[start_id + 7] = (xs[1], dy_bot)

    build_eye(14, -68.0, -24.0, left_eye_closed)
    build_eye(22, 24.0, 68.0, right_eye_closed)

    # Outer lip 30..41 and inner lip 42..49 around y = 78
    my = 78.0
    if lips_closed:
        for i in range(7):
            x = -36.0 + 72.0 * i / 6.0
            raw[30 + i] = (x, my)
        for i in range(1, 6):
            x = 36.0 - 72.0 * i / 6.0
            raw[36 + i] = (x, my)
        for i in range(5):
            x = -26.0 + 52.0 * i / 4.0
            raw[42 + i] = (x, my)
        for i in range(1, 4):
            x = 26.0 - 52.0 * i / 4.0
            raw[46 + i] = (x, my)
    else:
        ho_top = 11.0 * mouth_open_scale
        ho_bot = 13.0 * mouth_open_scale
        hi_top = 5.0 * mouth_open_scale
        hi_bot = 6.5 * mouth_open_scale
        for i in range(7):
            x = -36.0 + 72.0 * i / 6.0
            t = math.sin(math.pi * i / 6.0)
            raw[30 + i] = (x, my - ho_top * t)
        for i in range(1, 6):
            x = 36.0 - 72.0 * i / 6.0
            t = math.sin(math.pi * i / 6.0)
            raw[36 + i] = (x, my + ho_bot * t)
        for i in range(5):
            x = -24.0 + 48.0 * i / 4.0
            t = math.sin(math.pi * i / 4.0)
            raw[42 + i] = (x, my - hi_top * t)
        for i in range(1, 4):
            x = 24.0 - 48.0 * i / 4.0
            t = math.sin(math.pi * i / 4.0)
            raw[46 + i] = (x, my + hi_bot * t)

    rad = math.radians(roll_deg)
    cos_r, sin_r = math.cos(rad), math.sin(rad)

    lm_rows: list[dict] = []
    xs_all, ys_all = [], []
    for pid in range(50):
        rx, ry = raw[pid]
        sx, sy = rx * scale, ry * scale
        tx = cx + sx * cos_r - sy * sin_r
        ty = cy + sx * sin_r + sy * cos_r
        xs_all.append(tx)
        ys_all.append(ty)
        lm_rows.append(
            {
                "clip_id": clip_id,
                "source_frame": str(source_frame),
                "face_uid": face_uid,
                "role": "driver",
                "group_id": "1",
                "skeleton": pt_to_sk[pid],
                "point_id": str(pid),
                "x": f"{tx:.3f}",
                "y": f"{ty:.3f}",
                "visibility": "visible",
                "visibility_reason": "none",
                "source_object_id": f"0:{pid}",
                "image_name": f"{clip_id}_f{source_frame:05d}.png",
                "task_id": "1",
                "width": "1280",
                "height": "960",
            }
        )

    pad = 35.0 * scale
    face_rows = [
        {
            "clip_id": clip_id,
            "source_frame": str(source_frame),
            "image_name": f"{clip_id}_f{source_frame:05d}.png",
            "face_uid": face_uid,
            "role": "driver",
            "group_id": "1",
            "x1": f"{min(xs_all) - pad:.2f}",
            "y1": f"{min(ys_all) - pad:.2f}",
            "x2": f"{max(xs_all) + pad:.2f}",
            "y2": f"{max(ys_all) + pad:.2f}",
            "width": "1280",
            "height": "960",
            "n_boxes": "1",
            "task_id": "1",
            "source_object_id": "0:0",
        }
    ]
    return lm_rows, face_rows


def make_state_rows(
    *,
    clip_id: str = "t01",
    n_frames: int = 480,
    eye_by_frame: dict[int, tuple[str, str, str]] | None = None,
    obs_by_frame: dict[int, str] | None = None,
) -> list[dict]:
    eye_by_frame = eye_by_frame or {}
    obs_by_frame = obs_by_frame or {}
    rows: list[dict] = []
    for f in range(n_frames):
        obs = obs_by_frame.get(f, "observed")
        el, er, e = eye_by_frame.get(f, ("open", "open", "open"))
        rows.append(
            {
                "clip_id": clip_id,
                "driver_id": "drv-t01",
                "task_frame": str(f),
                "source_frame": str(f),
                "pts_ms": f"{f * 1000.0 / 30.0:.3f}",
                "end_pts_ms": f"{(f + 1) * 1000.0 / 30.0:.3f}",
                "visible_track": "1" if obs == "observed" else "0",
                "obs": obs,
                "explicit": "1" if f == 0 else "0",
                "eye_left": el if obs == "observed" else "unknown",
                "eye_right": er if obs == "observed" else "unknown",
                "eye": e if obs == "observed" else "unknown",
                "mouth": "closed",
                "head": "front",
                "gaze": "road",
                "review_reason": "none",
                "can_review": "false",
                "yawn_event": "false",
                "eyes_closed_event": "false",
                "phone_event": "false",
            }
        )
    return rows


def swap_points(lm_rows: list[dict], pid_a: int, pid_b: int) -> None:
    by_id = {int(r["point_id"]): r for r in lm_rows}
    ra, rb = by_id[pid_a], by_id[pid_b]
    ra["x"], rb["x"] = rb["x"], ra["x"]
    ra["y"], rb["y"] = rb["y"], ra["y"]


def make_ctx(
    *,
    states: list[dict] | None = None,
    landmarks: list[dict] | None = None,
    faces: list[dict] | None = None,
    events: list[dict] | None = None,
) -> ExtensionContext:
    return ExtensionContext(
        work_dir=REPO_ROOT / "work",
        cfg=load_config(),
        states=states or [],
        landmarks=landmarks or [],
        faces=faces or [],
        events=events or [],
    )


# ---------------------------------------------------------------------------
# Protocol conformance & read-only guarantees
# ---------------------------------------------------------------------------
def test_extensions_implement_protocol_and_prefix() -> None:
    for ext in (GEOM_EXT, EYE_EXT):
        assert isinstance(ext, Extension)
        assert ext.rule_ids
        assert all(rid.startswith("X_") for rid in ext.rule_ids)


def test_extensions_are_strictly_read_only() -> None:
    lm, faces = make_canonical_landmarks()
    states = make_state_rows(n_frames=60)
    lm_copy, faces_copy, states_copy = copy.deepcopy(lm), copy.deepcopy(faces), copy.deepcopy(states)
    ctx = make_ctx(states=states, landmarks=lm, faces=faces)
    GEOM_EXT.run(ctx)
    EYE_EXT.run(ctx)
    assert lm == lm_copy
    assert faces == faces_copy
    assert states == states_copy


# ---------------------------------------------------------------------------
# Bonus A — Geometry tests (T06, T07, T08, scale invariance, head roll)
# ---------------------------------------------------------------------------
def test_geom_t06_closed_eyes_and_closed_lips_produce_zero_flags() -> None:
    lm, faces = make_canonical_landmarks(left_eye_closed=True, right_eye_closed=True, lips_closed=True)
    issues = GEOM_EXT.run(make_ctx(landmarks=lm, faces=faces))
    assert issues == []


def test_geom_proper_segment_intersect_touching_vs_crossing() -> None:
    # Touching / collinear segments must NOT trigger proper crossing
    assert not proper_segment_intersect((0, 0), (10, 0), (5, 0), (15, 0), scale=100.0)
    assert not proper_segment_intersect((0, 0), (10, 0), (10, 0), (20, 5), scale=100.0)
    # True X-crossing must trigger
    assert proper_segment_intersect((0, 0), (20, 20), (0, 20), (20, 0), scale=100.0)


@pytest.mark.parametrize("scale", [0.35, 1.0, 3.2])
@pytest.mark.parametrize("roll_deg", [-25.0, 0.0, 25.0])
def test_geom_valid_across_scales_and_head_roll(scale: float, roll_deg: float) -> None:
    lm, faces = make_canonical_landmarks(scale=scale, roll_deg=roll_deg, mouth_open_scale=1.6)
    issues = GEOM_EXT.run(make_ctx(landmarks=lm, faces=faces))
    assert issues == []


def test_geom_masked_outside_mouth_produces_zero_flags() -> None:
    lm, faces = make_canonical_landmarks()
    for r in lm:
        if int(r["point_id"]) >= 30:
            r["visibility"] = "outside"
            r["x"] = ""
            r["y"] = ""
    assert GEOM_EXT.run(make_ctx(landmarks=lm, faces=faces)) == []


def test_geom_t07_swapped_open_eye_ids_flags_crossing() -> None:
    lm, faces = make_canonical_landmarks()
    swap_points(lm, 16, 20)  # top mid eyelid swapped with bottom mid eyelid -> proper crossing
    issues = GEOM_EXT.run(make_ctx(landmarks=lm, faces=faces))
    assert any(i.rule_id == "X_GEOM_EDGE_CROSSING" and i.field == "mattrai" for i in issues)


def test_geom_t07_swapped_closed_eye_ids_flags_id_order() -> None:
    lm, faces = make_canonical_landmarks(left_eye_closed=True)
    swap_points(lm, 15, 17)  # swapped horizontal order on a flat closed eye
    issues = GEOM_EXT.run(make_ctx(landmarks=lm, faces=faces))
    assert any(i.rule_id == "X_GEOM_ID_ORDER" and i.field == "mattrai" for i in issues)


def test_geom_swapped_outer_lip_bowtie_flags_crossing() -> None:
    lm, faces = make_canonical_landmarks(mouth_open_scale=1.4)
    swap_points(lm, 32, 40)
    issues = GEOM_EXT.run(make_ctx(landmarks=lm, faces=faces))
    assert any(i.rule_id == "X_GEOM_EDGE_CROSSING" and i.field == "moingoai" for i in issues)


@pytest.mark.parametrize("scale", [0.35, 1.0, 3.2])
def test_geom_t08_inner_lip_outside_outer_lip_scale_invariant(scale: float) -> None:
    lm, faces = make_canonical_landmarks(scale=scale)
    # Push inner upper lip center p44 outside moingoai by 0.12 * inter-ocular scale
    inter_ocular = 136.0 * scale
    for r in lm:
        if int(r["point_id"]) == 44:
            r["y"] = f"{float(r['y']) - 0.12 * inter_ocular:.3f}"
    issues = GEOM_EXT.run(make_ctx(landmarks=lm, faces=faces))
    assert any(i.rule_id == "X_GEOM_INNER_OUTSIDE_OUTER" and i.field == "moitrong" for i in issues)


# ---------------------------------------------------------------------------
# Bonus C — Eye signal tests (T18 EAR validity, T19 PERCLOS coverage & caveat)
# ---------------------------------------------------------------------------
def test_eye_t18_non_visible_point_returns_none_no_false_positive() -> None:
    lm, faces = make_canonical_landmarks(left_eye_closed=True)
    # Mark one eyelid point occluded; even if state says open, EAR must be None -> no mismatch flag
    for r in lm:
        if int(r["point_id"]) == 15:
            r["visibility"] = "occluded"
    states = make_state_rows(n_frames=60, eye_by_frame={20: ("open", "open", "open")})
    pts = {
        int(r["point_id"]): EyePoint(int(r["point_id"]), float(r["x"]), float(r["y"]), r["visibility"], r["image_name"])
        for r in lm
    }
    ear_val, status = compute_ear(pts, [14, 18], [[15, 21], [17, 19]])
    assert ear_val is None
    assert status == "missing_or_not_visible"
    issues = EYE_EXT.run(make_ctx(states=states, landmarks=lm, faces=faces))
    assert not any(i.rule_id == "X_EYE_EAR_MISMATCH" for i in issues)


def test_eye_t18_zero_denominator_returns_none_and_emits_invalid_flag() -> None:
    lm, faces = make_canonical_landmarks()
    # Collapse left eye corners p14 and p18 to identical coordinates while visible
    by_id = {int(r["point_id"]): r for r in lm}
    by_id[18]["x"] = by_id[14]["x"]
    by_id[18]["y"] = by_id[14]["y"]
    issues = EYE_EXT.run(make_ctx(landmarks=lm, faces=faces))
    assert any(i.rule_id == "X_EYE_EAR_INVALID" and i.field == "eye_left" for i in issues)


def test_eye_ear_scale_and_roll_invariance() -> None:
    cfg = load_config()
    spec = cfg.skeleton_raw["ear"]["left"]
    vals = []
    for scale, roll in ((0.4, 0.0), (1.0, 18.0), (2.8, -22.0)):
        lm, _ = make_canonical_landmarks(scale=scale, roll_deg=roll)
        pts = {
            int(r["point_id"]): EyePoint(int(r["point_id"]), float(r["x"]), float(r["y"]), r["visibility"], "")
            for r in lm
        }
        v, st = compute_ear(pts, spec["corners"], spec["pairs"])
        assert st == "ok" and v is not None
        vals.append(v)
    assert max(vals) - min(vals) < 1e-3


def test_eye_ear_mismatch_detected_both_directions() -> None:
    # Left eye landmarks closed (EAR~0) while state says open; right eye landmarks open (EAR~0.31) while state says closed
    lm, faces = make_canonical_landmarks(left_eye_closed=True, right_eye_closed=False)
    states = make_state_rows(n_frames=60, eye_by_frame={20: ("open", "closed", "unknown")})
    issues = EYE_EXT.run(make_ctx(states=states, landmarks=lm, faces=faces))
    mismatches = {i.field for i in issues if i.rule_id == "X_EYE_EAR_MISMATCH"}
    assert mismatches == {"eye_left", "eye_right"}


def test_eye_t19_perclos_low_coverage_returns_insufficient_and_flags() -> None:
    # 120 out of 480 frames occluded -> coverage = 75% < 80%
    eye_map = {f: ("occluded", "occluded", "occluded") for f in range(120)}
    states = make_state_rows(n_frames=480, eye_by_frame=eye_map)
    p = compute_clip_perclos(states, fps=30.0)
    assert p["perclos_proxy"] is None
    assert p["status"] == "insufficient"
    assert p["is_short_clip_proxy"] is True
    assert "60s" in p["caveat"]
    issues = EYE_EXT.run(make_ctx(states=states))
    assert any(i.rule_id == "X_EYE_PERCLOS_LOW_COVERAGE" for i in issues)


def test_eye_t19_perclos_zero_valid_frames_no_crash() -> None:
    obs_map = {f: "outside" for f in range(480)}
    states = make_state_rows(n_frames=480, obs_by_frame=obs_map)
    p = compute_clip_perclos(states, fps=30.0)
    assert p["valid_frames"] == 0
    assert p["perclos_proxy"] is None
    assert p["status"] == "insufficient"


def test_eye_perclos_short_clip_valid_and_event_gap() -> None:
    # 480 frames (16 s), 100% coverage, 100 closed frames (~20.8%)
    eye_map = {f: ("closed", "closed", "closed") for f in range(100, 200)}
    states = make_state_rows(n_frames=480, eye_by_frame=eye_map)
    p = compute_clip_perclos(states, fps=30.0)
    assert p["status"] == "proxy_short_clip"
    assert p["is_short_clip_proxy"] is True
    assert abs(p["perclos_proxy"] - (100 / 480)) < 1e-6

    # Without eyes_closed event -> X_EYE_PERCLOS_EVENT_GAP review flag
    issues_gap = EYE_EXT.run(make_ctx(states=states, events=[]))
    assert any(i.rule_id == "X_EYE_PERCLOS_EVENT_GAP" for i in issues_gap)

    # With eyes_closed event -> 0 flags
    events = [{"clip_id": "t01", "event": "eyes_closed", "start": "100", "end": "199", "status": "confirmed"}]
    issues_ok = EYE_EXT.run(make_ctx(states=states, events=events))
    assert issues_ok == []


# ---------------------------------------------------------------------------
# End-to-end runner integration on normalized CSV directory
# ---------------------------------------------------------------------------
def test_cli_runner_executes_both_extensions(tmp_path: Path) -> None:
    norm_dir = tmp_path / "norm"
    norm_dir.mkdir()
    lm, faces = make_canonical_landmarks()
    swap_points(lm, 16, 20)  # seed a geometry crossing
    states = make_state_rows(n_frames=120, eye_by_frame={f: ("unknown", "unknown", "unknown") for f in range(40)})

    def write_csv(name: str, rows: list[dict]) -> None:
        with (norm_dir / name).open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)

    write_csv("states.csv", states)
    write_csv("landmarks.csv", lm)
    write_csv("faces.csv", faces)
    (norm_dir / "events.csv").write_text("clip_id,driver_id,event,start,end,status\n", encoding="utf-8")

    out_a = tmp_path / "out_a"
    out_c = tmp_path / "out_c"
    assert ext_run.main(["--module", "submission.bonus.geometry_checker", "--input", str(norm_dir), "--out", str(out_a)]) == 0
    assert ext_run.main(["--module", "submission.bonus.eye_signal_checker", "--input", str(norm_dir), "--out", str(out_c)]) == 0
    assert (out_a / "issues.csv").exists() and (out_a / "report.html").exists()
    assert (out_c / "issues.csv").exists() and (out_c / "report.html").exists()
