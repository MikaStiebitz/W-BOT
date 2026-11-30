"""Find the gondola in the camera picture from its two belts - no marker needed.

The belts are dark straight lines from the pulleys down to the gondola. In a top-down view of the
plane the belts run in (about 30 mm in front of the board), the direction of each belt is found by
scanning rays from its pulley: the ray along the belt is the darkest over its first ~200 mm. The
gondola hangs where both belts end: the left belt reaches the left attach point (pen + (-s, h)), the
right one the right attach point (pen + (s, h)). Both conditions are linear in the pen position, so
two belt directions give the pen directly. Tilt of the gondola is ignored (a few mm).

The belts only give a rough position (a small angle error over a 700 mm belt, motor positions
measured to a few cm). The fine position comes from the pen itself: the pens stand perpendicular to
the board, so the cap of the pen in the writing slot sits right above the pen tip. It is found by its
colour (the colour of the active revolver slot) inside the dark gondola body near the rough position,
which keeps ink of the same colour on the board out of it.
"""
from __future__ import annotations

import math

import cv2
import numpy as np

from ..config import Config
from .geometry import BoardCamera

BELT_Z = 30.0
ANCHOR_Z = 41.0
PX_PER_MM = 1.0
CAP_Z = 50.0               # back end of the pens (the caps) in front of the board; settable per camera
CAP_PX_PER_MM = 2.0


def _darkness(view: np.ndarray) -> np.ndarray:
    m = view.min(axis=2).astype(np.float32) if view.ndim == 3 else view.astype(np.float32)
    bg = cv2.blur(cv2.dilate(m, np.ones((25, 25), np.uint8)), (9, 9))
    return np.clip(bg - m, 0, 255)


def _ray_score(dark: np.ndarray, p0: np.ndarray, ang: float, r0: float, r1: float) -> float:
    d = np.array([math.sin(ang), -math.cos(ang)])          # image coords: y grows downwards; ang 0 = straight down
    d[1] = -d[1]
    rs = np.arange(r0, r1, 2.0)
    pts = p0[None] + rs[:, None] * d[None]
    xi, yi = np.round(pts[:, 0]).astype(int), np.round(pts[:, 1]).astype(int)
    h, w = dark.shape
    ok = (xi >= 0) & (xi < w) & (yi >= 0) & (yi < h)
    if ok.sum() < 0.8 * len(rs):
        return 0.0
    return float(np.median(dark[yi[ok], xi[ok]]))


def _belt_candidates(dark: np.ndarray, p0: np.ndarray, side: int, r0: float = 70.0, r1: float = 260.0,
                     n: int = 8) -> list[tuple[float, float]]:
    """Dark rays leaving a pulley: [(angle, contrast), ...], strongest first (angle in radians from
    straight down, + = towards the board centre, parabolically refined).

    Several, not just the darkest: the belt's free end hangs straight down from the pulley and cables
    run nearby, and they are often darker than the belt to the gondola. The caller picks the pair."""
    angs = np.radians(np.arange(-15.0, 85.0, 0.4)) * side
    sc = np.array([_ray_score(dark, p0, a, r0, r1) for a in angs])
    med, step = float(np.median(sc)), angs[1] - angs[0]
    peaks = [i for i in range(len(sc)) if sc[i] > med and (i == 0 or sc[i] >= sc[i - 1])
             and (i == len(sc) - 1 or sc[i] >= sc[i + 1])]
    out = []
    for i in sorted(peaks, key=lambda k: -sc[k])[:n]:
        best = angs[i]
        if 0 < i < len(sc) - 1:
            a, b, c = sc[i - 1], sc[i], sc[i + 1]
            den = a - 2 * b + c
            if den < 0:
                best += 0.5 * (a - c) / den * step
        out.append((float(best), float(sc[i] - med)))
    return out


def _segment_score(dark: np.ndarray, p0: np.ndarray, p1: np.ndarray, skip: float = 70.0, end_gap: float = 25.0) -> float:
    """Median darkness along a belt from the pulley ``p0`` to its end ``p1`` (pixels).

    A real belt is dark over its whole length and ends at the gondola. The hanging belt end or a cable
    only coincides with the first part: the line through it misses the other belt, the solved gondola
    lands somewhere on the white board and the rest of the segment is light."""
    v = p1 - p0
    length = float(np.hypot(*v))
    if length < skip + end_gap + 20:
        return 0.0
    rs = np.arange(skip, length - end_gap, 2.0)
    pts = p0[None] + rs[:, None] * (v / length)[None]
    xi, yi = np.round(pts[:, 0]).astype(int), np.round(pts[:, 1]).astype(int)
    h, w = dark.shape
    ok = (xi >= 0) & (xi < w) & (yi >= 0) & (yi < h)
    if ok.sum() < 0.8 * len(rs):
        return 0.0
    return float(np.median(dark[yi[ok], xi[ok]]))


def _solve_pen(anchors, angles, s: float, h: float) -> np.ndarray | None:
    """Pen from the two belt directions: (p + (-s, h) - A_L) x d_L = 0 and (p + (s, h) - A_R) x d_R = 0."""
    rows, rhs = [], []
    for anchor, ang, off in ((anchors[0], angles[0], (-s, h)), (anchors[1], angles[1], (s, h))):
        d = np.array([math.sin(ang), -math.cos(ang)])          # board coords: y up, belt goes down
        a = np.asarray(anchor, float) - np.asarray(off, float)
        rows.append([d[1], -d[0]])
        rhs.append(a[0] * d[1] - a[1] * d[0])
    A = np.array(rows)
    if abs(np.linalg.det(A)) < 1e-3:
        return None
    return np.linalg.solve(A, np.array(rhs))


def _locate_belts(cfg: Config, geom: BoardCamera, img: np.ndarray) -> dict:
    """{pen: [x, y], belts: [[ax, ay, ex, ey], ...], contrast, ok} in board mm, from the belts alone."""
    g, b = cfg.geometry, cfg.board
    top = max(g.anchor_left[1], g.anchor_right[1]) + 60
    rect = (-150.0, -80.0, b.width_mm + 150.0, top)
    view = geom.rectify(img, rect, PX_PER_MM, border=(255, 255, 255), z=BELT_Z)
    dark = _darkness(view)
    to_px = lambda x, y: np.array([(x - rect[0]) * PX_PER_MM, (rect[3] - y) * PX_PER_MM])   # noqa: E731
    # the pulleys sit ~41 mm in front of the board, the belts' lower ends ~30 mm: express the pulley
    # centres in the belt plane so both ends of each belt are seen consistently
    anchors = [geom.to_board(geom.to_image([a], ANCHOR_Z), BELT_Z)[0] for a in (g.anchor_left, g.anchor_right)]
    s, h = g.attach_half_spacing_mm, g.attach_height_mm
    cands = [_belt_candidates(dark, to_px(*anchors[0]), 1), _belt_candidates(dark, to_px(*anchors[1]), -1)]
    best = None                                  # (score, pen, contrasts)
    for al, cl in cands[0]:
        for ar, cr in cands[1]:
            pen = _solve_pen(anchors, (al, ar), s, h)
            if pen is None or not (-50 <= pen[0] <= b.width_mm + 50 and -50 <= pen[1] <= b.height_mm):
                continue
            ends = (to_px(pen[0] - s, pen[1] + h), to_px(pen[0] + s, pen[1] + h))
            score = min(_segment_score(dark, to_px(*anchors[0]), ends[0]),
                        _segment_score(dark, to_px(*anchors[1]), ends[1]))
            if best is None or score > best[0]:
                best = (score, pen, (cl, cr))
    if best is None:                             # nothing plausible: report the darkest pair (diagnostics)
        al, cl = cands[0][0] if cands[0] else (0.0, 0.0)
        ar, cr = cands[1][0] if cands[1] else (0.0, 0.0)
        pen = _solve_pen(anchors, (al, ar), s, h)
        res: dict = {"contrast": [round(cl, 1), round(cr, 1)], "ok": False}
        if pen is None:
            res["error"] = "The belts run parallel: no gondola hanging on them?"
            return res
    else:
        pen = best[1]
        res = {"contrast": [round(c, 1) for c in best[2]], "ok": False, "belt_score": round(best[0], 1)}
    contrasts = list(res["contrast"])
    res["pen"] = [round(float(pen[0]), 1), round(float(pen[1]), 1)]
    res["belts"] = [[*map(float, anchors[0]), float(pen[0] - s), float(pen[1] + h)],
                    [*map(float, anchors[1]), float(pen[0] + s), float(pen[1] + h)]]
    inside = -50 <= pen[0] <= b.width_mm + 50 and -50 <= pen[1] <= b.height_mm
    strong = min(contrasts) >= 12.0 and res.get("belt_score", 0.0) >= 12.0
    res["ok"] = bool(inside and strong)
    if not inside:
        res["error"] = "The belts meet outside the board: the gondola was not found."
    elif not strong:
        res["error"] = "The belts are hard to see in the picture (too little contrast)."
    return res


def _hex_hsv(hex_color: str) -> tuple[int, int, int] | None:
    try:
        h = hex_color.lstrip("#")
        bgr = np.uint8([[[int(h[4:6], 16), int(h[2:4], 16), int(h[0:2], 16)]]])
    except (ValueError, IndexError, AttributeError):
        return None
    hh, ss, vv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)[0, 0]
    return int(hh), int(ss), int(vv)


def find_cap(geom: BoardCamera, img: np.ndarray, near: tuple[float, float], pen_hex: str,
             cap_z: float = CAP_Z, search_mm: float = 130.0) -> dict | None:
    """Cap of the pen in the writing slot: {pen: [x, y], area_mm2} or None.

    Looks only inside the dark gondola body near ``near`` (the gondola hangs above its pen, so the
    window reaches further up). A pen colour without saturation (black, white, grey) cannot be told
    apart from the body or the board: None."""
    hsv_t = _hex_hsv(pen_hex)
    if hsv_t is None or hsv_t[1] < 80 or hsv_t[2] < 60:
        return None
    px = CAP_PX_PER_MM
    rect = (near[0] - search_mm, near[1] - search_mm, near[0] + search_mm, near[1] + search_mm + 200.0)
    view = geom.rectify(img, rect, px, border=(255, 255, 255), z=cap_z)
    gray = view.min(axis=2).astype(np.float32)
    bg = cv2.blur(cv2.dilate(gray, np.ones((61, 61), np.uint8)), (15, 15))
    raw = (np.clip(bg - gray, 0, 255) > 60).astype(np.uint8)
    body = cv2.morphologyEx(raw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25)))
    n, lab, st, _ = cv2.connectedComponentsWithStats(body)
    if n < 2:
        return None
    k = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
    if st[k, cv2.CC_STAT_AREA] / px ** 2 < 2000.0:          # the gondola body is far bigger than any ink
        return None
    cnts, _ = cv2.findContours((lab == k).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    hull = np.zeros(body.shape, np.uint8)
    cv2.drawContours(hull, [cv2.convexHull(max(cnts, key=cv2.contourArea))], -1, 1, -1)
    hull = cv2.dilate(hull, np.ones((21, 21), np.uint8))
    hsv = cv2.cvtColor(view, cv2.COLOR_BGR2HSV)
    dh = np.abs(((hsv[..., 0].astype(int) - hsv_t[0] + 90) % 180) - 90)
    m = ((dh <= 12) & (hsv[..., 1] >= 70) & (hsv[..., 2] >= 50) & (hull == 1)).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))     # thin ink strokes go away
    n2, _, st2, cen2 = cv2.connectedComponentsWithStats(m)
    best = None
    for j in range(1, n2):
        area = st2[j, cv2.CC_STAT_AREA] / px ** 2
        if 40.0 <= area <= 700.0 and (best is None or area > best[0]):
            best = (area, cen2[j])
    if best is None:
        return None
    c = best[1]
    return {"pen": [round(float(rect[0] + c[0] / px), 1), round(float(rect[3] - c[1] / px), 1)],
            "area_mm2": int(round(best[0]))}


def find_body(cfg: Config, geom: BoardCamera, img: np.ndarray, z: float = CAP_Z) -> dict | None:
    """The gondola body: the biggest compact dark blob on the board. {centre: [x, y], area_mm2} or None.

    Independent of the belts and the motor positions; thin things (belts, cables, ink) are removed
    by an opening wider than they are."""
    b = cfg.board
    rect = (0.0, 0.0, b.width_mm, b.height_mm)
    view = geom.rectify(img, rect, 1.0, border=(255, 255, 255), z=z)
    gray = view.min(axis=2).astype(np.float32)
    bg = cv2.blur(cv2.dilate(gray, np.ones((41, 41), np.uint8)), (9, 9))
    raw = (np.clip(bg - gray, 0, 255) > 60).astype(np.uint8)
    body = cv2.morphologyEx(raw, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15)))
    n, _, st, cen = cv2.connectedComponentsWithStats(body)
    if n < 2:
        return None
    k = 1 + int(np.argmax(st[1:, cv2.CC_STAT_AREA]))
    area = float(st[k, cv2.CC_STAT_AREA])
    if area < 6000.0:
        return None
    c = cen[k]
    return {"centre": [round(float(c[0]), 1), round(float(rect[3] - c[1]), 1)], "area_mm2": round(area)}


def locate(cfg: Config, geom: BoardCamera, img: np.ndarray, pen_hex: str | None = None,
           prior: tuple[float, float] | None = None, cap_z: float = CAP_Z) -> dict:
    """{pen: [x, y], method, belts, contrast, ok, ...} in board mm.

    Rough position from the belts (or ``prior``, where the software believes the pen is, when the
    belts are not readable), then the cap of the active pen (``pen_hex``) for the fine position."""
    res = _locate_belts(cfg, geom, img)
    res["method"] = "belts"
    if not pen_hex:
        return res
    body = find_body(cfg, geom, img, cap_z)
    nears = [body["centre"]] if body else []
    nears += [p for p in (prior, res["pen"] if res.get("ok") else None) if p is not None]
    cap = None
    for near in nears:
        cap = find_cap(geom, img, (float(near[0]), float(near[1])), pen_hex, cap_z)
        if cap is not None:
            break
    if body:
        res["body"] = body["centre"]
    if cap is None:
        if res.get("ok"):
            res["note"] = "The cap of the active pen was not seen: position from the belts only (rough)."
        return res
    g = cfg.geometry
    s, h = g.attach_half_spacing_mm, g.attach_height_mm
    res["belt_pen"] = res.get("pen")
    x, y = cap["pen"]
    res.update(pen=[x, y], method="pen cap", cap_area_mm2=cap["area_mm2"], ok=True)
    res.pop("error", None)
    if res.get("belts"):
        res["belts"] = [[*res["belts"][0][:2], float(x - s), float(y + h)], [*res["belts"][1][:2], float(x + s), float(y + h)]]
    return res
