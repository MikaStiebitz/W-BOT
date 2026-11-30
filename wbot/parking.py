"""Where the gondola waits after a drawing: next to it, not on top of it.

The gondola body hangs above its pen (the belts grip it ``attach_height_mm`` higher), so a
pen just below the drawing would still hide it. Every candidate spot is checked with the
body's rough outline; the first choice is the configured park position when it already
leaves the drawing visible, else the free spot closest to where the pen stopped.
"""
from __future__ import annotations

import numpy as np

from .config import Config

HALF_WIDTH_MM = 80.0      # body half width around the pen
BELOW_MM = 30.0           # body below the pen tip
ABOVE_EXTRA_MM = 30.0     # body above the belt grip
GRID_MM = 10.0


def park_rect(cfg: Config) -> tuple[float, float, float, float]:
    """Permitted pen positions for parking: the safe area, capped at ``park_max_y_mm``."""
    x0, y0, x1, y1 = cfg.safe_rect()
    top = cfg.motion.park_max_y_mm
    if top is not None:
        y1 = max(y0, min(y1, float(top)))
    return x0, y0, x1, y1


def _footprint(cfg: Config) -> tuple[float, float, float, float]:
    """Body outline relative to the pen: (left, below, right, above) as offsets."""
    up = float(cfg.geometry.attach_height_mm) + ABOVE_EXTRA_MM
    return -HALF_WIDTH_MM, -BELOW_MM, HALF_WIDTH_MM, up


def _overlap(px: np.ndarray, py: np.ndarray, fp, box) -> np.ndarray:
    """Area (mm^2) the body at pen (px, py) covers of ``box``."""
    w = np.clip(np.minimum(px + fp[2], box[2]) - np.maximum(px + fp[0], box[0]), 0, None)
    h = np.clip(np.minimum(py + fp[3], box[3]) - np.maximum(py + fp[1], box[1]), 0, None)
    return w * h


def park_spot(cfg: Config, bounds: tuple[float, float, float, float] | None,
              end: tuple[float, float] | None = None) -> tuple[float, float]:
    """Pen position to park at after drawing ``bounds`` (x0, y0, x1, y1). ``end`` = where the pen stopped."""
    rect = park_rect(cfg)
    px0, py0 = cfg.motion.park_position
    home = (min(max(float(px0), rect[0]), rect[2]), min(max(float(py0), rect[1]), rect[3]))
    if bounds is None or not cfg.motion.park_beside_drawing:
        return home
    c = float(cfg.motion.park_clearance_mm)
    box = (bounds[0] - c, bounds[1] - c, bounds[2] + c, bounds[3] + c)
    fp = _footprint(cfg)
    if _overlap(np.array([home[0]]), np.array([home[1]]), fp, box)[0] <= 0:
        return home
    xs = np.unique(np.append(np.arange(rect[0], rect[2], GRID_MM), rect[2]))
    ys = np.unique(np.append(np.arange(rect[1], rect[3], GRID_MM), rect[3]))
    # spots right at the drawing's sides (the grid alone may step past the tightest fit)
    xs = np.unique(np.clip(np.append(xs, [box[0] - fp[2], box[2] - fp[0]]), rect[0], rect[2]))
    ys = np.unique(np.clip(np.append(ys, [box[1] - fp[3], box[3] - fp[1]]), rect[1], rect[3]))
    gx, gy = np.meshgrid(xs, ys)
    gx, gy = gx.ravel(), gy.ravel()
    cover = _overlap(gx, gy, fp, box)
    ref = np.asarray(end if end is not None else home, float)
    dist = np.hypot(gx - ref[0], gy - ref[1])
    best = np.lexsort((dist, np.round(cover, -2)))[0]       # least hidden first, then the shortest way
    return float(gx[best]), float(gy[best])


__all__ = ["park_spot", "park_rect"]
