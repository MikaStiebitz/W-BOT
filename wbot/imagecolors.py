"""Multicolour image tracing: split an image into the colours of the pens in the revolver.

Every ink pixel (dark or clearly coloured) gets the pen whose colour is closest: coloured
pixels by hue (Lab), grey/black pixels the darkest neutral pen. With fewer pens than
colours in the image, the pens that cover most of the ink are chosen and the rest of the
ink falls back to the nearest of those (or to black when no hue is close).
"""
from __future__ import annotations

import math

import numpy as np

HUE_MATCH_DEG = 70.0          # a coloured pixel takes a coloured pen only this close in hue
NEUTRAL_PEN_CHROMA = 20.0     # pens below this Lab chroma count as black/grey


def to_lab(cv2, rgb: np.ndarray) -> np.ndarray:
    """uint8 RGB -> float Lab (L 0..100, a/b about -128..127)."""
    return cv2.cvtColor(rgb.astype(np.float32) / 255.0, cv2.COLOR_RGB2LAB)


def ink_mask(cv2, rgb: np.ndarray) -> np.ndarray:
    """Pixels that are ink: dark, or clearly coloured (paper is light and grey)."""
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV_FULL).astype(np.float32)
    sat, val = hsv[..., 1] / 255, hsv[..., 2] / 255
    return np.maximum(1 - val, sat * 0.9 * (val > 0.25)) > 0.42


def _pen_props(cv2, pens: list[tuple[int, int, int]]):
    lab = to_lab(cv2, np.array([pens], dtype=np.uint8))[0]
    chroma = np.hypot(lab[:, 1], lab[:, 2])
    hue = np.arctan2(lab[:, 2], lab[:, 1])
    return lab, chroma, hue


def assign(cv2, lab: np.ndarray, pens: list[tuple[int, int, int]], slots: list[int]) -> np.ndarray:
    """Pen slot for every pixel of ``lab`` (any shape + 3), chosen among ``slots``."""
    plab, pchroma, phue = _pen_props(cv2, pens)
    slots = [s for s in slots if 0 <= s < len(pens)]
    if not slots:
        return np.zeros(lab.shape[:-1], dtype=np.int32)
    L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    chroma, hue = np.hypot(a, b), np.arctan2(b, a)
    coloured_px = chroma >= np.maximum(18.0, 40.0 - 0.5 * L)          # dark pixels need more colour to count
    neutral = [s for s in slots if pchroma[s] < NEUTRAL_PEN_CHROMA]
    coloured = [s for s in slots if s not in neutral]
    dark = min(neutral or slots, key=lambda s: plab[s, 0])           # black stand-in: the darkest (neutral) pen
    out = np.full(L.shape, dark, dtype=np.int32)
    if coloured:
        diff = np.stack([np.abs(np.angle(np.exp(1j * (hue - phue[s])))) for s in coloured])
        k = diff.argmin(axis=0)
        near = np.take_along_axis(diff, k[None], 0)[0] <= math.radians(HUE_MATCH_DEG)
        pick = np.array(coloured, dtype=np.int32)[k]
        take = coloured_px & (near | (not neutral))
        out[take] = pick[take]
    return out


def choose_pens(cv2, rgb: np.ndarray, pens: list[tuple[int, int, int]], count: int,
                slots: list[int] | None = None) -> list[int]:
    """The ``count`` pens (of ``slots``) that cover most of the image's ink, most used first."""
    cand = [s for s in (slots if slots is not None else range(len(pens))) if 0 <= s < len(pens)]
    if not cand:
        return []
    k = 400 / max(rgb.shape[:2])
    small = cv2.resize(rgb, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else rgb
    small = cv2.GaussianBlur(small, (3, 3), 0)
    ink = ink_mask(cv2, small)
    if not ink.any():
        return cand[:max(1, count)]
    used = assign(cv2, to_lab(cv2, small)[ink], pens, cand)
    n = {s: int((used == s).sum()) for s in cand}
    order = sorted(cand, key=lambda s: (-n[s], s))
    keep = [s for s in order if n[s] > 0] or order
    return keep[:max(1, count)]


def pen_layers(cv2, rgb: np.ndarray, pens: list[tuple[int, int, int]], slots: list[int]) -> list[tuple[int, np.ndarray]]:
    """[(pen slot, bool mask)] of the ink, one layer per pen that is used."""
    ink = ink_mask(cv2, rgb)
    which = assign(cv2, to_lab(cv2, rgb), pens, slots)
    out = []
    for s in sorted(set(slots)):
        m = ink & (which == s)
        if m.sum() >= 4:
            out.append((s, m))
    return out


def color_paths(cv2, rgb: np.ndarray, paths: list[np.ndarray], pens: list[tuple[int, int, int]],
                slots: list[int], radius_px: int = 3) -> list[int]:
    """Pen slot for every traced path (x, y in pixels of ``rgb``): the ink colour along it."""
    if not slots:
        return [0] * len(paths)
    ink = ink_mask(cv2, rgb)
    which = assign(cv2, to_lab(cv2, rgb), pens, slots)
    ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * radius_px + 1, 2 * radius_px + 1))
    near = {s: cv2.dilate((ink & (which == s)).astype(np.uint8), ker) > 0 for s in slots}
    h, w = ink.shape
    out = []
    for p in paths:
        q = np.asarray(p, float)
        if len(q) > 1:                                     # sample every ~2 px along the path
            seg = np.hypot(*np.diff(q, axis=0).T)
            t = np.concatenate([[0.0], np.cumsum(seg)])
            u = np.arange(0.0, t[-1] + 1e-9, 2.0) if t[-1] > 0 else np.zeros(1)
            q = np.column_stack([np.interp(u, t, q[:, 0]), np.interp(u, t, q[:, 1])])
        xi = np.clip(np.round(q[:, 0]).astype(int), 0, w - 1)
        yi = np.clip(np.round(q[:, 1]).astype(int), 0, h - 1)
        votes = [int(near[s][yi, xi].sum()) for s in slots]
        out.append(slots[int(np.argmax(votes))] if max(votes) > 0 else slots[0])
    return out


__all__ = ["assign", "choose_pens", "pen_layers", "color_paths", "ink_mask", "to_lab"]
