"""Bonus A — Scale-invariant landmark geometry checker (read-only).

Implements `dms_lab.student_extensions.protocol.Extension` with `X_GEOM_*` rules:
- `X_GEOM_EDGE_CROSSING`: detects *proper* intersections between non-adjacent edges
  in a skeleton cluster (CLRS Ch. 33). Touching endpoints or collinear overlap
  from closed eyes / closed lips are NOT flagged.
- `X_GEOM_ID_ORDER`: detects swapped point IDs / reversed progression along the
  face-aligned coordinate frame (robust to head roll and scale).
- `X_GEOM_INNER_OUTSIDE_OUTER`: detects visible/occluded `moitrong` (42-49) points
  lying strictly outside the `moingoai` (30-41) contour beyond a scale-normalized
  boundary tolerance (Hormann & Agathos 2001).

All tolerances are dimensionless fractions of the face scale (inter-ocular outer
corner distance p14-p26, falling back to face bbox width or cluster span) — no
hard-coded pixel thresholds are used.
"""
from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass

from dms_lab.report import Issue
from dms_lab.student_extensions.protocol import ExtensionContext

Point2D = tuple[float, float]


@dataclass(frozen=True)
class LandmarkPt:
    point_id: int
    x: float
    y: float
    visibility: str
    skeleton: str
    image_name: str
    task_id: str


def _parse_float(val: str | float | int | None) -> float | None:
    if val is None or val == "":
        return None
    try:
        v = float(val)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _dist(a: Point2D, b: Point2D) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _cross(ax: float, ay: float, bx: float, by: float) -> float:
    return ax * by - ay * bx


def _point_to_segment_dist(p: Point2D, a: Point2D, b: Point2D) -> float:
    vx, vy = b[0] - a[0], b[1] - a[1]
    wx, wy = p[0] - a[0], p[1] - a[1]
    len2 = vx * vx + vy * vy
    if len2 <= 1e-12:
        return _dist(p, a)
    t = max(0.0, min(1.0, (wx * vx + wy * vy) / len2))
    proj = (a[0] + t * vx, a[1] + t * vy)
    return _dist(p, proj)


def _point_to_line_signed_dist(p: Point2D, a: Point2D, b: Point2D) -> float:
    vx, vy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(vx, vy)
    if length <= 1e-12:
        return 0.0
    return _cross(vx, vy, p[0] - a[0], p[1] - a[1]) / length


def proper_segment_intersect(
    a: Point2D,
    b: Point2D,
    c: Point2D,
    d: Point2D,
    *,
    scale: float,
    eps_rel: float = 0.005,
) -> bool:
    """Return True iff segments AB and CD have a *proper* interior crossing.

    Endpoints touching, overlapping collinearly, or lying within `eps_rel * scale`
    of the opposite segment's supporting line return False so closed eyes and
    closed lips (where upper and lower contours coincide) are never flagged.
    """
    if scale <= 1e-9:
        return False
    eps = eps_rel * scale

    # Fast AABB rejection
    if (
        max(a[0], b[0]) < min(c[0], d[0]) - eps
        or max(c[0], d[0]) < min(a[0], b[0]) - eps
        or max(a[1], b[1]) < min(c[1], d[1]) - eps
        or max(c[1], d[1]) < min(a[1], b[1]) - eps
    ):
        return False

    # Degenerate zero-length segments cannot properly cross
    if _dist(a, b) <= eps or _dist(c, d) <= eps:
        return False

    # Signed perpendicular distances from each endpoint to the opposite line
    d_c = _point_to_line_signed_dist(c, a, b)
    d_d = _point_to_line_signed_dist(d, a, b)
    if not ((d_c > eps and d_d < -eps) or (d_c < -eps and d_d > eps)):
        return False

    d_a = _point_to_line_signed_dist(a, c, d)
    d_b = _point_to_line_signed_dist(b, c, d)
    return (d_a > eps and d_b < -eps) or (d_a < -eps and d_b > eps)


def point_in_polygon(p: Point2D, poly: list[Point2D]) -> bool:
    """Ray-casting / even-odd rule for arbitrary simple or non-convex polygons."""
    n = len(poly)
    if n < 3:
        return False
    px, py = p
    inside = False
    x1, y1 = poly[-1]
    for x2, y2 in poly:
        if (y1 > py) != (y2 > py):
            x_int = x1 + (py - y1) * (x2 - x1) / (y2 - y1)
            if px < x_int:
                inside = not inside
        x1, y1 = x2, y2
    return inside


def min_dist_to_polygon(p: Point2D, poly: list[Point2D]) -> float:
    n = len(poly)
    if n == 0:
        return float("inf")
    if n == 1:
        return _dist(p, poly[0])
    return min(_point_to_segment_dist(p, poly[i], poly[(i + 1) % n]) for i in range(n))


def _face_scale(pts: dict[int, LandmarkPt], face_row: dict | None) -> float:
    """Estimate scale reference in pixels: prefer inter-ocular p14-p26, then face bbox, then point span."""
    if 14 in pts and 26 in pts:
        d = _dist((pts[14].x, pts[14].y), (pts[26].x, pts[26].y))
        if d > 1e-6:
            return d
    if face_row:
        x1 = _parse_float(face_row.get("x1"))
        x2 = _parse_float(face_row.get("x2"))
        y1 = _parse_float(face_row.get("y1"))
        y2 = _parse_float(face_row.get("y2"))
        if None not in (x1, x2, y1, y2):
            span = max(abs(x2 - x1), abs(y2 - y1))
            if span > 1e-6:
                return span * 0.5  # approx inter-ocular ratio (~0.5 of face width)
    if len(pts) >= 2:
        xs = [p.x for p in pts.values()]
        ys = [p.y for p in pts.values()]
        diag = math.hypot(max(xs) - min(xs), max(ys) - min(ys))
        if diag > 1e-6:
            return diag * 0.5
    return 0.0


def _face_axes(pts: dict[int, LandmarkPt]) -> tuple[Point2D, Point2D]:
    """Return unit (u_right, u_down) face-aligned axes from eye line (fallback: image axes)."""
    if 14 in pts and 26 in pts:
        dx = pts[26].x - pts[14].x
        dy = pts[26].y - pts[14].y
        norm = math.hypot(dx, dy)
        if norm > 1e-6:
            ux, uy = dx / norm, dy / norm
            # In image coords (+x right, +y down), rotating u_right by +90 deg gives (-uy, ux) = down
            return (ux, uy), (-uy, ux)
    return (1.0, 0.0), (0.0, 1.0)


def _proj(p: Point2D, axis: Point2D) -> float:
    return p[0] * axis[0] + p[1] * axis[1]


# Anatomical ordered sub-chains per skeleton: (point_id sequence, direction: "right" | "left" | "down")
# Left/right are in image coordinates per Bai 3 / skeleton50.yaml.
ORDERED_CHAINS: tuple[tuple[str, tuple[int, ...], str], ...] = (
    ("longmaytrai", (0, 1, 2, 3, 4), "right"),
    ("longmayphai", (5, 6, 7, 8, 9), "right"),
    ("songmui", (10, 11, 12, 13), "down"),
    ("mattrai", (14, 15, 16, 17, 18), "right"),
    ("mattrai", (18, 19, 20, 21, 14), "left"),
    ("matphai", (22, 23, 24, 25, 26), "right"),
    ("matphai", (26, 27, 28, 29, 22), "left"),
    ("moingoai", (30, 31, 32, 33, 34, 35, 36), "right"),
    ("moingoai", (36, 37, 38, 39, 40, 41, 30), "left"),
    ("moitrong", (42, 43, 44, 45, 46), "right"),
    ("moitrong", (46, 47, 48, 49, 42), "left"),
)

# Corner pairs that must keep strictly positive order along face u_right: (left_id, right_id, skeleton)
CORNER_PAIRS: tuple[tuple[int, int, str], ...] = (
    (14, 18, "mattrai"),
    (22, 26, "matphai"),
    (30, 36, "moingoai"),
    (42, 46, "moitrong"),
)


class GeometryChecker:
    """Read-only scale-invariant landmark geometry extension (Bonus A)."""

    name = "bonus_a_geometry"
    rule_ids = (
        "X_GEOM_EDGE_CROSSING",
        "X_GEOM_ID_ORDER",
        "X_GEOM_INNER_OUTSIDE_OUTER",
    )

    def __init__(
        self,
        *,
        crossing_eps_rel: float = 0.005,
        order_rev_rel: float = 0.06,
        inner_margin_rel: float = 0.02,
    ) -> None:
        self.crossing_eps_rel = crossing_eps_rel
        self.order_rev_rel = order_rev_rel
        self.inner_margin_rel = inner_margin_rel

    def run(self, ctx: ExtensionContext) -> list[Issue]:
        issues: list[Issue] = []

        face_by_key: dict[tuple[str, str, str], dict] = {}
        for f in ctx.faces:
            key = (str(f.get("clip_id", "")), str(f.get("source_frame", "")), str(f.get("group_id", "")))
            face_by_key[key] = f

        grouped: dict[tuple[str, str, str, str], dict[int, LandmarkPt]] = defaultdict(dict)
        for r in ctx.landmarks:
            vis = str(r.get("visibility", "")).strip()
            if vis == "outside":
                continue
            x = _parse_float(r.get("x"))
            y = _parse_float(r.get("y"))
            if x is None or y is None:
                continue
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
            grouped[key][pid] = LandmarkPt(
                point_id=pid,
                x=x,
                y=y,
                visibility=vis,
                skeleton=str(r.get("skeleton", "")),
                image_name=str(r.get("image_name", "")),
                task_id=str(r.get("task_id", "")),
            )

        for (clip_id, src_frame, face_uid, group_id), pts in sorted(grouped.items()):
            face_row = face_by_key.get((clip_id, src_frame, group_id))
            scale = _face_scale(pts, face_row)
            if scale <= 1e-6:
                continue
            sample_pt = next(iter(pts.values()))
            ev_ref = sample_pt.image_name or f"{clip_id}:f{src_frame}"
            frame_val: int | str = int(src_frame) if src_frame.isdigit() else src_frame

            # 1. Proper edge crossings within every skeleton (especially closed clusters)
            issues.extend(self._check_crossings(ctx, clip_id, frame_val, face_uid, ev_ref, pts, scale))

            # 2. Swapped IDs / reversed progression along face-aligned axes
            issues.extend(self._check_id_order(clip_id, frame_val, face_uid, ev_ref, pts, scale))

            # 3. Inner lip (moitrong) outside outer lip (moingoai)
            issues.extend(self._check_inner_in_outer(clip_id, frame_val, face_uid, ev_ref, pts, scale))

        return issues

    def _check_crossings(
        self,
        ctx: ExtensionContext,
        clip_id: str,
        frame_val: int | str,
        face_uid: str,
        ev_ref: str,
        pts: dict[int, LandmarkPt],
        scale: float,
    ) -> list[Issue]:
        found: list[Issue] = []
        for sk_name, sk in ctx.cfg.skeletons.items():
            edges = sk.edges
            active_edges = [(u, v) for (u, v) in edges if u in pts and v in pts]
            crossings: list[tuple[tuple[int, int], tuple[int, int]]] = []
            for i in range(len(active_edges)):
                u1, v1 = active_edges[i]
                p1, p2 = (pts[u1].x, pts[u1].y), (pts[v1].x, pts[v1].y)
                for j in range(i + 1, len(active_edges)):
                    u2, v2 = active_edges[j]
                    # Adjacent edges share a vertex and are not self-intersections
                    if u1 in (u2, v2) or v1 in (u2, v2):
                        continue
                    p3, p4 = (pts[u2].x, pts[u2].y), (pts[v2].x, pts[v2].y)
                    if proper_segment_intersect(p1, p2, p3, p4, scale=scale, eps_rel=self.crossing_eps_rel):
                        crossings.append(((u1, v1), (u2, v2)))
            if crossings:
                pair_desc = ", ".join(f"({a[0]}-{a[1]} x {b[0]}-{b[1]})" for a, b in crossings[:3])
                first_pt = crossings[0][0][0]
                found.append(
                    Issue(
                        rule_id="X_GEOM_EDGE_CROSSING",
                        severity="error",
                        clip_id=clip_id,
                        source_frame_start=frame_val,
                        source_frame_end=frame_val,
                        face_uid=face_uid,
                        point_id=first_pt,
                        field=sk_name,
                        observed=f"{len(crossings)} proper edge crossing(s) in {sk_name}: {pair_desc}",
                        expected=f"non-crossing contour in {sk_name} (scale={scale:.1f}px)",
                        evidence_ref=ev_ref,
                    )
                )
        return found

    def _check_id_order(
        self,
        clip_id: str,
        frame_val: int | str,
        face_uid: str,
        ev_ref: str,
        pts: dict[int, LandmarkPt],
        scale: float,
    ) -> list[Issue]:
        found: list[Issue] = []
        u_right, u_down = _face_axes(pts)
        # Check if p14 and p26 themselves are inverted left-to-right in image space (e.g. swapped eyes)
        # Only flag corners against local face axis when eye axis is consistent, else use image x.
        if 14 in pts and 26 in pts and (pts[26].x - pts[14].x) < -0.15 * scale:
            u_right, u_down = (1.0, 0.0), (0.0, 1.0)
            found.append(
                Issue(
                    rule_id="X_GEOM_ID_ORDER",
                    severity="error",
                    clip_id=clip_id,
                    source_frame_start=frame_val,
                    source_frame_end=frame_val,
                    face_uid=face_uid,
                    point_id=14,
                    field="mattrai_matphai",
                    observed=f"p14.x={pts[14].x:.1f} > p26.x={pts[26].x:.1f} (left/right eye landmarks inverted)",
                    expected="mattrai (14-21) left of matphai (22-29) in image coordinates",
                    evidence_ref=ev_ref,
                )
            )

        flagged_skeletons: set[str] = set()
        # Corner inversion check (e.g., swapping p14 <-> p18 or p30 <-> p36)
        for left_id, right_id, sk_name in CORNER_PAIRS:
            if left_id in pts and right_id in pts:
                pl = _proj((pts[left_id].x, pts[left_id].y), u_right)
                pr = _proj((pts[right_id].x, pts[right_id].y), u_right)
                if pr - pl < -self.order_rev_rel * scale:
                    flagged_skeletons.add(sk_name)
                    found.append(
                        Issue(
                            rule_id="X_GEOM_ID_ORDER",
                            severity="error",
                            clip_id=clip_id,
                            source_frame_start=frame_val,
                            source_frame_end=frame_val,
                            face_uid=face_uid,
                            point_id=left_id,
                            field=sk_name,
                            observed=f"inverted corners p{left_id} vs p{right_id} along face axis (delta={(pr - pl) / scale:.3f} scale)",
                            expected=f"p{left_id} left of p{right_id} in image coordinates",
                            evidence_ref=ev_ref,
                        )
                    )

        # Monotonic progression along sub-chains (catches swapped interior IDs even on closed eyes/lips)
        for sk_name, chain, direction in ORDERED_CHAINS:
            if sk_name in flagged_skeletons:
                continue
            present = [pid for pid in chain if pid in pts]
            if len(present) < 3:
                continue
            axis = u_down if direction == "down" else u_right
            sign = -1.0 if direction == "left" else 1.0
            projs = [sign * _proj((pts[pid].x, pts[pid].y), axis) for pid in present]
            chain_span = max(projs) - min(projs)
            if chain_span <= 0.05 * scale:
                # Chain foreshortened (e.g., extreme profile yaw); skip to avoid false positives
                continue
            tol = max(self.order_rev_rel * chain_span, 0.015 * scale)
            inversions = []
            for k in range(len(present) - 1):
                drop = projs[k] - projs[k + 1]
                if drop > tol:
                    inversions.append((present[k], present[k + 1], drop / chain_span))
            if inversions:
                flagged_skeletons.add(sk_name)
                a_id, b_id, rel_drop = inversions[0]
                found.append(
                    Issue(
                        rule_id="X_GEOM_ID_ORDER",
                        severity="error",
                        clip_id=clip_id,
                        source_frame_start=frame_val,
                        source_frame_end=frame_val,
                        face_uid=face_uid,
                        point_id=a_id,
                        field=sk_name,
                        observed=f"reversed ID order p{a_id}->p{b_id} in {sk_name} (reversal={rel_drop:.2f} of chain span)",
                        expected=f"monotonic {direction} order along {sk_name} {list(chain)}",
                        evidence_ref=ev_ref,
                    )
                )
        return found

    def _check_inner_in_outer(
        self,
        clip_id: str,
        frame_val: int | str,
        face_uid: str,
        ev_ref: str,
        pts: dict[int, LandmarkPt],
        scale: float,
    ) -> list[Issue]:
        outer_ids = list(range(30, 42))
        inner_ids = list(range(42, 50))
        if not all(pid in pts for pid in outer_ids):
            return []
        outer_poly: list[Point2D] = [(pts[pid].x, pts[pid].y) for pid in outer_ids]
        margin = self.inner_margin_rel * scale
        outside_pts: list[tuple[int, float]] = []
        for pid in inner_ids:
            if pid not in pts:
                continue
            q = (pts[pid].x, pts[pid].y)
            d_edge = min_dist_to_polygon(q, outer_poly)
            if d_edge <= margin:
                # On or within normalized tolerance of outer contour (covers tightly closed lips)
                continue
            if not point_in_polygon(q, outer_poly):
                outside_pts.append((pid, d_edge / scale))
        if not outside_pts:
            return []
        desc = ", ".join(f"p{pid} (+{rel:.3f} scale)" for pid, rel in outside_pts[:4])
        return [
            Issue(
                rule_id="X_GEOM_INNER_OUTSIDE_OUTER",
                severity="error",
                clip_id=clip_id,
                source_frame_start=frame_val,
                source_frame_end=frame_val,
                face_uid=face_uid,
                point_id=outside_pts[0][0],
                field="moitrong",
                observed=f"{len(outside_pts)} inner lip point(s) outside moingoai: {desc}",
                expected=f"moitrong (42-49) inside or on moingoai (30-41) within {self.inner_margin_rel:.3f}*scale",
                evidence_ref=ev_ref,
            )
        ]


EXTENSION = GeometryChecker()
