"""Reproducible evaluation benchmark for Bonus A (Geometry) and Bonus C (Eye Signal).

Measures TP, FP, FN, TN, Precision, Recall, F1, and runtime across stratified
valid, invalid, and adversarial boundary cases, plus public clean/corrupt fixtures.
Writes JSON summary to `submission/bonus/benchmark_results.json`.

Run with:
    python -m submission.bonus.eval_benchmark
"""
from __future__ import annotations

import csv
import json
import time
from pathlib import Path

from dms_lab.config import load_config
from dms_lab.student_extensions.protocol import ExtensionContext
from submission.bonus.eye_signal_checker import EXTENSION as EYE_EXT
from submission.bonus.geometry_checker import EXTENSION as GEOM_EXT
from submission.bonus.test_bonus import (
    make_canonical_landmarks,
    make_ctx,
    make_state_rows,
    swap_points,
)

REPO_ROOT = Path(__file__).resolve().parents[2]


def _metrics(cases: list[dict]) -> dict:
    tp = sum(1 for c in cases if c["expected_positive"] and c["predicted_positive"])
    fp = sum(1 for c in cases if (not c["expected_positive"]) and c["predicted_positive"])
    fn = sum(1 for c in cases if c["expected_positive"] and (not c["predicted_positive"]))
    tn = sum(1 for c in cases if (not c["expected_positive"]) and (not c["predicted_positive"]))
    prec = tp / (tp + fp) if (tp + fp) else 1.0
    rec = tp / (tp + fn) if (tp + fn) else 1.0
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0
    return {
        "n_cases": len(cases),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": round(prec, 4),
        "recall": round(rec, 4),
        "f1": round(f1, 4),
        "fpr": round(fpr, 4),
        "fp_cases": [c["id"] for c in cases if (not c["expected_positive"]) and c["predicted_positive"]],
        "fn_cases": [c["id"] for c in cases if c["expected_positive"] and (not c["predicted_positive"])],
    }


def eval_geometry() -> dict:
    cases: list[dict] = []

    def run_case(cid: str, desc: str, expected_pos: bool, lm: list[dict], faces: list[dict]) -> None:
        ctx = make_ctx(landmarks=lm, faces=faces)
        t0 = time.perf_counter()
        issues = GEOM_EXT.run(ctx)
        dt_ms = (time.perf_counter() - t0) * 1000.0
        cases.append(
            {
                "id": cid,
                "desc": desc,
                "expected_positive": expected_pos,
                "predicted_positive": len(issues) > 0,
                "rules": sorted({i.rule_id for i in issues}),
                "runtime_ms": round(dt_ms, 3),
            }
        )

    # --- Valid cases (negative = should NOT flag) ---
    for idx, (sc, roll) in enumerate([(0.35, 0), (1.0, 0), (2.5, 0), (1.0, 22), (1.0, -25), (0.5, 15)], 1):
        lm, f = make_canonical_landmarks(scale=sc, roll_deg=roll)
        run_case(f"G_VAL_{idx:02d}", f"valid frontal/tilted scale={sc} roll={roll}", False, lm, f)

    lm, f = make_canonical_landmarks(left_eye_closed=True, right_eye_closed=True, lips_closed=True)
    run_case("G_VAL_07_T06_closed_all", "valid closed eyes + closed lips (T06)", False, lm, f)

    lm, f = make_canonical_landmarks(left_eye_closed=True, right_eye_closed=True, lips_closed=True, scale=2.4, roll_deg=18)
    run_case("G_VAL_08_T06_closed_scaled_tilted", "valid closed eyes + closed lips scaled 2.4x tilted", False, lm, f)

    lm, f = make_canonical_landmarks(mouth_open_scale=2.0)
    run_case("G_VAL_09_wide_yawn", "valid wide yawn mouth", False, lm, f)

    lm, f = make_canonical_landmarks()
    for r in lm:
        if int(r["point_id"]) >= 30:
            r["visibility"] = "outside"
            r["x"] = ""
            r["y"] = ""
    run_case("G_VAL_10_mask_outside", "valid masked mouth (outside points)", False, lm, f)

    lm, f = make_canonical_landmarks()
    for r in lm:
        if int(r["point_id"]) in (15, 16, 17, 19, 20, 21):
            r["visibility"] = "occluded"
    run_case("G_VAL_11_hand_occluded_eye", "valid occluded eye with estimated coordinates", False, lm, f)

    # Adversarial valid boundary case: extreme profile perspective fold on right eyebrow
    # (simulated slight 2D foreshortening pullback at outer edge)
    lm, f = make_canonical_landmarks(scale=1.0)
    by_id = {int(r["point_id"]): r for r in lm}
    by_id[9]["x"] = f"{float(by_id[8]['x']) - 4.5:.3f}"  # severe 3D profile wrap-back
    run_case("G_VAL_12_extreme_profile_fold", "adversarial valid extreme profile wrap-back (expected FP stress test)", False, lm, f)

    # --- Invalid cases (positive = SHOULD flag) ---
    lm, f = make_canonical_landmarks()
    swap_points(lm, 16, 20)
    run_case("G_INV_01_T07_eye_top_bot_swap", "swapped p16<->p20 on open eye (T07)", True, lm, f)

    lm, f = make_canonical_landmarks(scale=0.35)
    swap_points(lm, 16, 20)
    run_case("G_INV_02_T07_eye_swap_small_scale", "swapped p16<->p20 at 0.35x scale", True, lm, f)

    lm, f = make_canonical_landmarks(scale=3.0)
    swap_points(lm, 23, 25)
    run_case("G_INV_03_T07_right_eye_swap_large_scale", "swapped p23<->p25 at 3.0x scale", True, lm, f)

    lm, f = make_canonical_landmarks(left_eye_closed=True)
    swap_points(lm, 15, 17)
    run_case("G_INV_04_T07_closed_eye_order_swap", "swapped p15<->p17 on flat closed eye", True, lm, f)

    lm, f = make_canonical_landmarks()
    swap_points(lm, 14, 18)
    run_case("G_INV_05_eye_corners_inverted", "inverted eye corners p14<->p18", True, lm, f)

    lm, f = make_canonical_landmarks()
    swap_points(lm, 1, 3)
    run_case("G_INV_06_eyebrow_order_swap", "swapped eyebrow IDs p1<->p3", True, lm, f)

    lm, f = make_canonical_landmarks()
    swap_points(lm, 11, 13)
    run_case("G_INV_07_nose_order_swap", "swapped nose bridge IDs p11<->p13", True, lm, f)

    lm, f = make_canonical_landmarks(mouth_open_scale=1.5)
    swap_points(lm, 32, 40)
    run_case("G_INV_08_outer_lip_bowtie", "swapped p32<->p40 creating bowtie crossing", True, lm, f)

    lm, f = make_canonical_landmarks()
    swap_points(lm, 30, 36)
    run_case("G_INV_09_mouth_corners_inverted", "inverted mouth corners p30<->p36", True, lm, f)

    for idx, sc in enumerate((0.4, 1.0, 2.8), 10):
        lm, f = make_canonical_landmarks(scale=sc)
        inter_ocular = 136.0 * sc
        for r in lm:
            if int(r["point_id"]) == 44:
                r["y"] = f"{float(r['y']) - 0.10 * inter_ocular:.3f}"
        run_case(f"G_INV_{idx:02d}_T08_inner_out_scale_{sc}", f"inner lip p44 outside outer lip at {sc}x scale (T08)", True, lm, f)

    lm, f = make_canonical_landmarks(lips_closed=True)
    for r in lm:
        if int(r["point_id"]) == 48:
            r["y"] = f"{float(r['y']) + 12.0:.3f}"
    run_case("G_INV_13_T08_closed_lip_inner_excursion", "closed lips with inner lip p48 misplaced below slit", True, lm, f)

    # Adversarial subtle FN case: inner lip excursion only 0.012*scale (< 0.02*scale boundary tolerance)
    lm, f = make_canonical_landmarks(scale=1.0)
    for r in lm:
        if int(r["point_id"]) == 44:
            # Place just 1.5 px above outer lip p33 (0.011*scale < 0.02*scale tolerance)
            p33_y = next(float(x["y"]) for x in lm if int(x["point_id"]) == 33)
            r["y"] = f"{p33_y - 1.5:.3f}"
    run_case("G_INV_14_subtol_inner_excursion", "subtle 1.5px inner lip excursion inside 2% margin (expected FN stress test)", True, lm, f)

    summary = _metrics(cases)
    summary["mean_runtime_ms"] = round(sum(c["runtime_ms"] for c in cases) / len(cases), 3)
    return {"summary": summary, "cases": cases}


def eval_eye_signal() -> dict:
    cases: list[dict] = []

    def run_case(
        cid: str,
        desc: str,
        expected_pos: bool,
        *,
        states: list[dict] | None = None,
        lm: list[dict] | None = None,
        faces: list[dict] | None = None,
        events: list[dict] | None = None,
    ) -> None:
        ctx = make_ctx(states=states, landmarks=lm, faces=faces, events=events)
        t0 = time.perf_counter()
        issues = EYE_EXT.run(ctx)
        dt_ms = (time.perf_counter() - t0) * 1000.0
        cases.append(
            {
                "id": cid,
                "desc": desc,
                "expected_positive": expected_pos,
                "predicted_positive": len(issues) > 0,
                "rules": sorted({i.rule_id for i in issues}),
                "runtime_ms": round(dt_ms, 3),
            }
        )

    # --- Valid cases ---
    lm, f = make_canonical_landmarks()
    st = make_state_rows(n_frames=480)
    run_case("E_VAL_01_open_consistent", "open landmarks + open state, 100% coverage", False, states=st, lm=lm, faces=f)

    lm, f = make_canonical_landmarks(left_eye_closed=True, right_eye_closed=True)
    st = make_state_rows(n_frames=480, eye_by_frame={x: ("closed", "closed", "closed") for x in range(10, 40)})
    ev = [{"clip_id": "t01", "event": "eyes_closed", "start": "10", "end": "39", "status": "confirmed"}]
    run_case("E_VAL_02_closed_consistent_with_event", "closed landmarks + closed state + event", False, states=st, lm=lm, faces=f, events=ev)

    lm, f = make_canonical_landmarks(left_eye_closed=True)
    for r in lm:
        if int(r["point_id"]) == 15:
            r["visibility"] = "occluded"
    st = make_state_rows(n_frames=480, eye_by_frame={20: ("open", "open", "open")})
    run_case("E_VAL_03_T18_occluded_eye_none", "occluded eyelid point -> EAR=None, no mismatch (T18)", False, states=st, lm=lm, faces=f)

    lm, f = make_canonical_landmarks(left_eye_closed=True)
    for r in lm:
        if int(r["point_id"]) in range(14, 22):
            r["visibility"] = "outside"
            r["x"] = ""
            r["y"] = ""
    st = make_state_rows(n_frames=480, eye_by_frame={20: ("occluded", "open", "occluded")})
    run_case("E_VAL_04_T18_sunglasses_outside", "outside eye points -> EAR=None (T18)", False, states=st, lm=lm, faces=f)

    # Half-open eye (EAR ~ 0.19) with state half -> valid
    lm, f = make_canonical_landmarks()
    by_id = {int(r["point_id"]): r for r in lm}
    for pid, dy in ((15, -4.0), (16, -4.5), (17, -4.0), (19, 4.0), (20, 4.5), (21, 4.0)):
        by_id[pid]["y"] = f"{float(by_id[14]['y']) + dy:.3f}"
    st = make_state_rows(n_frames=480, eye_by_frame={20: ("half", "open", "half")})
    run_case("E_VAL_05_half_eye_deadband", "half-closed eye EAR~0.18 with eye_left=half", False, states=st, lm=lm, faces=f)

    # 85% coverage (>= 80%) valid
    st = make_state_rows(n_frames=480, eye_by_frame={x: ("unknown", "unknown", "unknown") for x in range(72)})
    run_case("E_VAL_06_coverage_85pct_ok", "85% valid eye coverage passes threshold", False, states=st)

    # Adversarial valid FP stress test 1: naturally narrow open eye (EAR ~ 0.125)
    lm, f = make_canonical_landmarks()
    by_id = {int(r["point_id"]): r for r in lm}
    for pid, dy in ((15, -2.7), (16, -3.0), (17, -2.7), (19, 2.7), (20, 3.0), (21, 2.7)):
        by_id[pid]["y"] = f"{float(by_id[14]['y']) + dy:.3f}"
    st = make_state_rows(n_frames=480, eye_by_frame={20: ("open", "open", "open")})
    run_case("E_VAL_07_narrow_open_eye_stress", "naturally narrow open eye EAR=0.123 (expected FP stress test)", False, states=st, lm=lm, faces=f)

    # Adversarial valid FP stress test 2: 12 rapid 7-frame blinks (84 closed frames = 17.5%, legitimately 0 events >=16f)
    blink_map = {}
    for b in range(12):
        for k in range(7):
            blink_map[b * 35 + k] = ("closed", "closed", "closed")
    st = make_state_rows(n_frames=480, eye_by_frame=blink_map)
    run_case("E_VAL_08_frequent_short_blinks_stress", "12 rapid 7-frame blinks, 0 events (expected FP review flag)", False, states=st, events=[])

    # --- Invalid cases ---
    lm, f = make_canonical_landmarks(left_eye_closed=True)
    st = make_state_rows(n_frames=480, eye_by_frame={20: ("open", "open", "open")})
    run_case("E_INV_01_ear_closed_state_open", "EAR=0.00 vs eye_left=open contradiction", True, states=st, lm=lm, faces=f)

    lm, f = make_canonical_landmarks(left_eye_closed=False, right_eye_closed=False)
    st = make_state_rows(n_frames=480, eye_by_frame={20: ("closed", "closed", "closed")})
    run_case("E_INV_02_ear_open_state_closed", "EAR=0.31 vs eye=closed contradiction", True, states=st, lm=lm, faces=f)

    lm, f = make_canonical_landmarks(scale=2.5, roll_deg=-20, right_eye_closed=True)
    st = make_state_rows(n_frames=480, eye_by_frame={20: ("open", "open", "open")})
    run_case("E_INV_03_ear_mismatch_scaled_tilted", "right eye mismatch at 2.5x scale & -20 deg roll", True, states=st, lm=lm, faces=f)

    lm, f = make_canonical_landmarks()
    by_id = {int(r["point_id"]): r for r in lm}
    by_id[18]["x"] = by_id[14]["x"]
    by_id[18]["y"] = by_id[14]["y"]
    run_case("E_INV_04_T18_zero_denom", "visible eye corners collapsed -> EAR=None invalid denominator (T18)", True, lm=lm, faces=f)

    st = make_state_rows(n_frames=480, eye_by_frame={x: ("occluded", "occluded", "occluded") for x in range(120)})
    run_case("E_INV_05_T19_coverage_75pct", "75% coverage < 80% -> PERCLOS insufficient (T19)", True, states=st)

    st = make_state_rows(n_frames=480, obs_by_frame={x: "outside" for x in range(200)})
    run_case("E_INV_06_T19_outside_coverage_58pct", "58% coverage due to outside track -> insufficient (T19)", True, states=st)

    st = make_state_rows(n_frames=480, obs_by_frame={x: "outside" for x in range(480)})
    run_case("E_INV_07_T19_zero_valid_frames", "0 valid eye frames -> insufficient (T19)", True, states=st)

    st = make_state_rows(n_frames=480, eye_by_frame={x: ("closed", "closed", "closed") for x in range(100, 190)})
    run_case("E_INV_08_perclos_high_no_event", "18.8% closed frames (90f) with 0 eyes_closed events", True, states=st, events=[])

    # Adversarial subtle FN case: eye_left=closed labeled when EAR=0.22 (inside 0.14..0.26 deadband)
    lm, f = make_canonical_landmarks()
    by_id = {int(r["point_id"]): r for r in lm}
    for pid, dy in ((15, -4.8), (16, -5.2), (17, -4.8), (19, 4.8), (20, 5.2), (21, 4.8)):
        by_id[pid]["y"] = f"{float(by_id[14]['y']) + dy:.3f}"
    st = make_state_rows(n_frames=480, eye_by_frame={20: ("closed", "open", "unknown")})
    run_case("E_INV_09_deadband_subtle_mismatch", "subtle eye_left=closed with EAR=0.218 inside deadband (expected FN)", True, states=st, lm=lm, faces=f)

    # Adversarial subtle FN case 2: missed single 20-frame closed event (4.2% PERCLOS < 15% gap threshold)
    st = make_state_rows(n_frames=480, eye_by_frame={x: ("closed", "closed", "closed") for x in range(50, 70)})
    run_case("E_INV_10_short_missed_event_below_15pct", "missed 20f event (4.2% PERCLOS < 15% review threshold, expected FN)", True, states=st, events=[])

    summary = _metrics(cases)
    summary["mean_runtime_ms"] = round(sum(c["runtime_ms"] for c in cases) / len(cases), 3)
    return {"summary": summary, "cases": cases}


def eval_public_fixtures() -> dict:
    """Run both extensions on already-normalized public fixtures if present."""
    cfg = load_config()
    out: dict = {}
    for name in ("fx_clean", "fx_corrupt"):
        wdir = REPO_ROOT / "work" / name
        if not wdir.is_dir():
            continue

        def _rd(fn: str) -> list[dict]:
            p = wdir / fn
            return list(csv.DictReader(p.open(newline="", encoding="utf-8"))) if p.exists() else []

        ctx = ExtensionContext(wdir, cfg, _rd("states.csv"), _rd("landmarks.csv"), _rd("faces.csv"), _rd("events.csv"))
        g_issues = GEOM_EXT.run(ctx)
        e_issues = EYE_EXT.run(ctx)
        sig = EYE_EXT.summarize_signals(ctx)
        out[name] = {
            "geometry_flags": len(g_issues),
            "eye_signal_flags": len(e_issues),
            "ear_summary": sig["ear"],
            "perclos_summary": sig["perclos"],
        }
    return out


def main() -> int:
    results = {
        "bonus_a_geometry": eval_geometry(),
        "bonus_c_eye_signal": eval_eye_signal(),
        "public_fixtures_control": eval_public_fixtures(),
    }
    out_path = Path(__file__).resolve().parent / "benchmark_results.json"
    out_path.write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {out_path}")
    for key in ("bonus_a_geometry", "bonus_c_eye_signal"):
        s = results[key]["summary"]
        print(
            f"  {key}: n={s['n_cases']} TP={s['tp']} FP={s['fp']} FN={s['fn']} TN={s['tn']} "
            f"Precision={s['precision']:.3f} Recall={s['recall']:.3f} F1={s['f1']:.3f} "
            f"mean_ms={s['mean_runtime_ms']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
