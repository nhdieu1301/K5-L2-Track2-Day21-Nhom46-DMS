"""Bonus C — Eye signal checker: 6-point EAR & short-window PERCLOS proxy (read-only).

Implements `dms_lab.student_extensions.protocol.Extension` with `X_EYE_*` rules:
- `X_EYE_EAR_MISMATCH`: flags contradictions between landmark-derived 6-point EAR
  (Soukupová & Čech, CVWW 2016; point mapping from `config/skeleton50.yaml`) and
  the frame-level discrete eye label (`eye_left` / `eye_right`) in `states.csv`.
- `X_EYE_EAR_INVALID`: flags degenerate eye-corner denominators when all 6 points
  are marked `visible` (invalid denominator -> EAR is `None`, never a bogus float).
- `X_EYE_PERCLOS_LOW_COVERAGE`: computes per-clip PERCLOS proxy (P80 proxy using
  `eye == "closed"`, i.e., >= 80% eyelid closure per lab guideline). When valid
  observable eye coverage < 80% (or denominator == 0), marks status `"insufficient"`
  with `perclos_proxy = None` and emits a review flag.
- `X_EYE_PERCLOS_EVENT_GAP`: when coverage >= 80% and `perclos_proxy >= 0.15`
  (with >= 16 closed frames) yet zero `eyes_closed` events exist in `events.csv`,
  requests reviewer verification (missed event vs frequent short blinks).

Caveat enforced everywhere: a 16-second clip yields a short-window PERCLOS proxy
only and is NEVER interpreted as a standard 60-second NHTSA PERCLOS measurement.
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass

from dms_lab.report import Issue
from dms_lab.student_extensions.protocol import ExtensionContext

OBSERVABLE_EYE_STATES = frozenset({"open", "half", "closed"})


@dataclass(frozen=True)
class EyePoint:
    point_id: int
    x: float | None
    y: float | None
    visibility: str
    image_name: str


def _parse_float(val: str | float | int | None) -> float | None:
    if val is None or val == "":
        return None
    try:
        v = float(val)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _dist(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def compute_ear(
    points_by_id: dict[int, EyePoint],
    corners: list[int] | tuple[int, int],
    pairs: list[list[int]] | tuple[tuple[int, int], ...],
    *,
    min_denom_px: float = 1e-3,
    min_denom_rel_scale: float = 0.02,
    face_scale: float | None = None,
) -> tuple[float | None, str]:
    """Compute 6-point EAR per Soukupová & Čech (2016).

    Returns `(ear_value, status)`:
    - `(float, "ok")` when all 6 points are `visible` with finite coords and valid denominator.
    - `(None, "missing_or_not_visible")` when any point is missing, non-finite, `occluded`, or `outside`.
    - `(None, "invalid_denominator")` when all 6 points are `visible` yet the corner distance is degenerate.
    """
    if len(corners) != 2 or not pairs:
        return None, "invalid_mapping"
    req_ids = [int(corners[0]), int(corners[1])] + [int(p) for pair in pairs for p in pair]
    for pid in req_ids:
        pt = points_by_id.get(pid)
        if pt is None or pt.visibility != "visible" or pt.x is None or pt.y is None:
            return None, "missing_or_not_visible"

    c1 = points_by_id[int(corners[0])]
    c2 = points_by_id[int(corners[1])]
    assert c1.x is not None and c1.y is not None and c2.x is not None and c2.y is not None
    denom = _dist((c1.x, c1.y), (c2.x, c2.y))
    min_denom = max(min_denom_px, (min_denom_rel_scale * face_scale) if (face_scale and face_scale > 0) else 0.0)
    if denom <= min_denom:
        return None, "invalid_denominator"

    vert_sum = 0.0
    for a_id, b_id in pairs:
        pa = points_by_id[int(a_id)]
        pb = points_by_id[int(b_id)]
        assert pa.x is not None and pa.y is not None and pb.x is not None and pb.y is not None
        vert_sum += _dist((pa.x, pa.y), (pb.x, pb.y))
    ear = vert_sum / (len(pairs) * denom)
    return ear, "ok"


def compute_clip_perclos(
    state_rows: list[dict],
    *,
    fps: float = 30.0,
    min_coverage: float = 0.80,
    standard_window_s: float = 60.0,
) -> dict:
    """Compute a clip-level PERCLOS (P80) proxy with strict denominator & coverage guards.

    - Only frames with `obs == "observed"` and `eye in {"open", "half", "closed"}`
      enter the denominator (`valid_frames`). `unknown`, `occluded`, `outside`,
      `no_track`, and `deleted` frames are excluded.
    - If `valid_frames == 0` or `valid_frames / total_frames < min_coverage`,
      returns `perclos_proxy = None` and `status = "insufficient"`.
    - Clips shorter than 60 s are explicitly tagged as short-window proxies.
    """
    clip_id = str(state_rows[0].get("clip_id", "")) if state_rows else ""
    total_frames = len(state_rows)
    valid_frames = 0
    closed_frames = 0
    for r in state_rows:
        if str(r.get("obs", "")) != "observed":
            continue
        eye_val = str(r.get("eye", "")).strip()
        if eye_val in OBSERVABLE_EYE_STATES:
            valid_frames += 1
            if eye_val == "closed":
                closed_frames += 1

    coverage = (valid_frames / total_frames) if total_frames > 0 else 0.0
    duration_s = (total_frames / fps) if fps > 0 else 0.0
    is_short = duration_s < standard_window_s
    caveat = (
        f"Short clip ({duration_s:.1f}s < {standard_window_s:.0f}s): PERCLOS proxy only; "
        "do NOT interpret as standard 60s NHTSA PERCLOS."
        if is_short
        else "Standard window (>= 60s) PERCLOS proxy."
    )

    if total_frames == 0 or valid_frames == 0 or coverage < min_coverage:
        return {
            "clip_id": clip_id,
            "total_frames": total_frames,
            "valid_frames": valid_frames,
            "closed_frames": closed_frames,
            "coverage": coverage,
            "perclos_proxy": None,
            "status": "insufficient",
            "duration_s": duration_s,
            "is_short_clip_proxy": is_short,
            "caveat": caveat,
        }

    return {
        "clip_id": clip_id,
        "total_frames": total_frames,
        "valid_frames": valid_frames,
        "closed_frames": closed_frames,
        "coverage": coverage,
        "perclos_proxy": closed_frames / valid_frames,
        "status": "proxy_short_clip" if is_short else "ok",
        "duration_s": duration_s,
        "is_short_clip_proxy": is_short,
        "caveat": caveat,
    }


def _face_scale_from_eye_pts(pts: dict[int, EyePoint], face_row: dict | None) -> float | None:
    p14, p26 = pts.get(14), pts.get(26)
    if (
        p14 is not None
        and p26 is not None
        and p14.visibility == "visible"
        and p26.visibility == "visible"
        and p14.x is not None
        and p14.y is not None
        and p26.x is not None
        and p26.y is not None
    ):
        d = _dist((p14.x, p14.y), (p26.x, p26.y))
        if d > 1e-6:
            return d
    if face_row:
        x1, x2 = _parse_float(face_row.get("x1")), _parse_float(face_row.get("x2"))
        if x1 is not None and x2 is not None and abs(x2 - x1) > 1e-6:
            return abs(x2 - x1) * 0.5
    return None


class EyeSignalChecker:
    """Read-only EAR & PERCLOS proxy extension (Bonus C)."""

    name = "bonus_c_eye_signal"
    rule_ids = (
        "X_EYE_EAR_MISMATCH",
        "X_EYE_EAR_INVALID",
        "X_EYE_PERCLOS_LOW_COVERAGE",
        "X_EYE_PERCLOS_EVENT_GAP",
    )

    def __init__(
        self,
        *,
        ear_closed_max: float = 0.14,
        ear_open_min: float = 0.26,
        min_coverage: float = 0.80,
        perclos_gap_min: float = 0.15,
        min_closed_frames_for_gap: int = 16,
    ) -> None:
        self.ear_closed_max = ear_closed_max
        self.ear_open_min = ear_open_min
        self.min_coverage = min_coverage
        self.perclos_gap_min = perclos_gap_min
        self.min_closed_frames_for_gap = min_closed_frames_for_gap

    def summarize_signals(self, ctx: ExtensionContext) -> dict:
        """Return pure diagnostic summaries (EAR per anchor frame + PERCLOS proxy per clip)."""
        ear_cfg = ctx.cfg.skeleton_raw.get("ear", {})
        fps = ctx.cfg.fps_num / ctx.cfg.fps_den if ctx.cfg.fps_den else 30.0

        face_by_key: dict[tuple[str, str, str], dict] = {}
        for f in ctx.faces:
            face_by_key[(str(f.get("clip_id", "")), str(f.get("source_frame", "")), str(f.get("group_id", "")))] = f

        lm_groups: dict[tuple[str, str, str, str], dict[int, EyePoint]] = defaultdict(dict)
        for r in ctx.landmarks:
            try:
                pid = int(r["point_id"])
            except (KeyError, TypeError, ValueError):
                continue
            key = (
                str(r.get("clip_id", "")),
                str(r.get("source_frame", "")),
                str(r.get("face_uid", "")),
                str(r.get("group_id", "")),
            )
            lm_groups[key][pid] = EyePoint(
                point_id=pid,
                x=_parse_float(r.get("x")),
                y=_parse_float(r.get("y")),
                visibility=str(r.get("visibility", "")).strip(),
                image_name=str(r.get("image_name", "")),
            )

        ear_rows: list[dict] = []
        for (clip_id, src_frame, face_uid, group_id), pts in sorted(lm_groups.items()):
            fscale = _face_scale_from_eye_pts(pts, face_by_key.get((clip_id, src_frame, group_id)))
            rec = {"clip_id": clip_id, "source_frame": src_frame, "face_uid": face_uid}
            for side in ("left", "right"):
                spec = ear_cfg.get(side)
                if not spec:
                    rec[f"ear_{side}"] = None
                    rec[f"ear_{side}_status"] = "no_mapping"
                    continue
                val, st = compute_ear(pts, spec["corners"], spec["pairs"], face_scale=fscale)
                rec[f"ear_{side}"] = round(val, 4) if val is not None else None
                rec[f"ear_{side}_status"] = st
            ear_rows.append(rec)

        states_by_clip: dict[str, list[dict]] = defaultdict(list)
        for r in ctx.states:
            states_by_clip[str(r.get("clip_id", ""))].append(r)

        perclos_by_clip = {
            cid: compute_clip_perclos(rows, fps=fps, min_coverage=self.min_coverage)
            for cid, rows in sorted(states_by_clip.items())
        }
        return {"ear": ear_rows, "perclos": perclos_by_clip}

    def run(self, ctx: ExtensionContext) -> list[Issue]:
        issues: list[Issue] = []
        ear_cfg = ctx.cfg.skeleton_raw.get("ear", {})
        fps = ctx.cfg.fps_num / ctx.cfg.fps_den if ctx.cfg.fps_den else 30.0

        # Index states by (clip_id, source_frame)
        state_by_frame: dict[tuple[str, str], dict] = {}
        states_by_clip: dict[str, list[dict]] = defaultdict(list)
        for r in ctx.states:
            cid = str(r.get("clip_id", ""))
            sf = str(r.get("source_frame", ""))
            state_by_frame[(cid, sf)] = r
            states_by_clip[cid].append(r)

        # Index faces and landmarks
        face_by_key: dict[tuple[str, str, str], dict] = {}
        for f in ctx.faces:
            face_by_key[(str(f.get("clip_id", "")), str(f.get("source_frame", "")), str(f.get("group_id", "")))] = f

        lm_groups: dict[tuple[str, str, str, str], dict[int, EyePoint]] = defaultdict(dict)
        for r in ctx.landmarks:
            try:
                pid = int(r["point_id"])
            except (KeyError, TypeError, ValueError):
                continue
            key = (
                str(r.get("clip_id", "")),
                str(r.get("source_frame", "")),
                str(r.get("face_uid", "")),
                str(r.get("group_id", "")),
            )
            lm_groups[key][pid] = EyePoint(
                point_id=pid,
                x=_parse_float(r.get("x")),
                y=_parse_float(r.get("y")),
                visibility=str(r.get("visibility", "")).strip(),
                image_name=str(r.get("image_name", "")),
            )

        # 1. EAR checks per anchor image / face
        for (clip_id, src_frame, face_uid, group_id), pts in sorted(lm_groups.items()):
            fscale = _face_scale_from_eye_pts(pts, face_by_key.get((clip_id, src_frame, group_id)))
            st_row = state_by_frame.get((clip_id, src_frame))
            sample_pt = next(iter(pts.values()))
            ev_ref = sample_pt.image_name or f"{clip_id}:f{src_frame}"
            frame_val: int | str = int(src_frame) if src_frame.isdigit() else src_frame

            for side in ("left", "right"):
                spec = ear_cfg.get(side)
                if not spec:
                    continue
                ear_val, status = compute_ear(pts, spec["corners"], spec["pairs"], face_scale=fscale)
                field_name = f"eye_{side}"
                if status == "invalid_denominator":
                    issues.append(
                        Issue(
                            rule_id="X_EYE_EAR_INVALID",
                            severity="review",
                            clip_id=clip_id,
                            source_frame_start=frame_val,
                            source_frame_end=frame_val,
                            face_uid=face_uid,
                            point_id=spec["corners"][0],
                            field=field_name,
                            observed=f"EAR=None (degenerate corner distance between p{spec['corners'][0]} and p{spec['corners'][1]})",
                            expected="non-degenerate horizontal eye corner span when all 6 eye landmarks are visible",
                            evidence_ref=ev_ref,
                        )
                    )
                    continue
                if ear_val is None or st_row is None or str(st_row.get("obs", "")) != "observed":
                    continue

                eye_label = str(st_row.get(field_name, "")).strip()
                if eye_label == "open" and ear_val <= self.ear_closed_max:
                    issues.append(
                        Issue(
                            rule_id="X_EYE_EAR_MISMATCH",
                            severity="review",
                            clip_id=clip_id,
                            source_frame_start=frame_val,
                            source_frame_end=frame_val,
                            face_uid=face_uid,
                            point_id=spec["corners"][0],
                            field=field_name,
                            observed=f"{field_name}=open but 6-point EAR={ear_val:.3f} <= {self.ear_closed_max:.2f}",
                            expected=f"EAR > {self.ear_closed_max:.2f} for open eye, or verify state/landmark alignment",
                            evidence_ref=ev_ref,
                        )
                    )
                elif eye_label == "closed" and ear_val >= self.ear_open_min:
                    issues.append(
                        Issue(
                            rule_id="X_EYE_EAR_MISMATCH",
                            severity="review",
                            clip_id=clip_id,
                            source_frame_start=frame_val,
                            source_frame_end=frame_val,
                            face_uid=face_uid,
                            point_id=spec["corners"][0],
                            field=field_name,
                            observed=f"{field_name}=closed but 6-point EAR={ear_val:.3f} >= {self.ear_open_min:.2f}",
                            expected=f"EAR < {self.ear_open_min:.2f} for closed eye, or verify state/landmark alignment",
                            evidence_ref=ev_ref,
                        )
                    )

        # 2. PERCLOS proxy checks per video clip
        eyes_closed_events_by_clip: dict[str, int] = defaultdict(int)
        for ev in ctx.events:
            if str(ev.get("event", "")) == "eyes_closed":
                eyes_closed_events_by_clip[str(ev.get("clip_id", ""))] += 1

        for clip_id, rows in sorted(states_by_clip.items()):
            p = compute_clip_perclos(rows, fps=fps, min_coverage=self.min_coverage)
            frame_nums = [int(r["source_frame"]) for r in rows if str(r.get("source_frame", "")).isdigit()]
            f_start: int | str = min(frame_nums) if frame_nums else ""
            f_end: int | str = max(frame_nums) if frame_nums else ""

            if p["status"] == "insufficient":
                issues.append(
                    Issue(
                        rule_id="X_EYE_PERCLOS_LOW_COVERAGE",
                        severity="review",
                        clip_id=clip_id,
                        source_frame_start=f_start,
                        source_frame_end=f_end,
                        field="eye",
                        observed=(
                            f"PERCLOS proxy=insufficient: valid_eye={p['valid_frames']}/{p['total_frames']} "
                            f"(coverage={p['coverage']:.1%} < {self.min_coverage:.0%}; {p['caveat']})"
                        ),
                        expected=f"observable eye coverage >= {self.min_coverage:.0%} before computing PERCLOS proxy",
                        evidence_ref=f"{clip_id}:states",
                    )
                )
            elif (
                p["perclos_proxy"] is not None
                and p["perclos_proxy"] >= self.perclos_gap_min
                and p["closed_frames"] >= self.min_closed_frames_for_gap
                and eyes_closed_events_by_clip.get(clip_id, 0) == 0
            ):
                issues.append(
                    Issue(
                        rule_id="X_EYE_PERCLOS_EVENT_GAP",
                        severity="review",
                        clip_id=clip_id,
                        source_frame_start=f_start,
                        source_frame_end=f_end,
                        field="eyes_closed_event",
                        observed=(
                            f"PERCLOS proxy={p['perclos_proxy']:.1%} "
                            f"({p['closed_frames']}/{p['valid_frames']} valid frames closed, coverage={p['coverage']:.1%}) "
                            f"with 0 eyes_closed events ({p['caveat']})"
                        ),
                        expected="verify whether sustained closure (>=16 frames) was missed or all closures are short blinks",
                        evidence_ref=f"{clip_id}:events",
                    )
                )

        return issues


EXTENSION = EyeSignalChecker()
