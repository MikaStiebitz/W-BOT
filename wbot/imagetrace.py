"""Raster image (PNG, JPEG, ...) -> :class:`Drawing`: the pen paths that will be plotted.

Pipeline: decode -> downscale -> split into pen layers (one dark layer, or one layer per
configured pen colour) -> trace each layer -> polylines in board millimetres.

Tracing modes:
    photo    outlines and inner edges of objects from colour/brightness changes (photos, renders)
    lines    centre lines of dark strokes (line art, handwriting, logos)
    outline  contours of dark regions (silhouettes, logos)
    fill     horizontal hatching with the pen's line width (solid areas)
    auto     photo for photos and renders; for two-tone images lines for thin strokes, else outline
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field, replace

import numpy as np

from .config import Config
from .drawing import Drawing, Stroke

MAX_BYTES = 30_000_000
MAX_STROKES = 20_000
MODES = ("auto", "photo", "lines", "outline", "fill")


class ImageError(ValueError):
    """The image cannot be traced (the message is shown to the user)."""


@dataclass
class TraceOptions:
    mode: str = "auto"
    detail: int = 50                 # 0..100: working resolution and path precision
    invert: bool = False             # light ink on a dark background
    use_pen_colors: bool = False     # one layer per pen colour instead of a single dark layer
    colors: int = 0                  # multicolour: how many pens to use (0 = all), the best-fitting ones
    pen_slots: list[int] | None = None   # multicolour: pens allowed (None = every configured pen)
    pen: int = 0                     # pen slot for the single-layer case
    threshold: int | None = None     # 0..255 darkness cut-off, None = automatic
    shade: bool = False              # photo mode: hatch dark areas
    fit_rect: tuple[float, float, float, float] | None = None
    crop: tuple[float, float, float, float] | None = None   # keep only this part: (x0, y0, x1, y1) as fractions 0..1 of the image
    pen_widths_mm: list[float] = field(default_factory=lambda: [2.0, 2.0, 2.0])


@dataclass
class TraceResult:
    drawing: Drawing
    info: dict
    warnings: list[str]


def _imports():
    try:
        import cv2
        from skimage.morphology import skeletonize
        from PIL import Image, ImageOps
    except ImportError as exc:        # pragma: no cover
        raise ImageError("Image import needs the 'imaging' extras: pip install opencv-python-headless scikit-image Pillow") from exc
    return cv2, skeletonize, Image, ImageOps


def decode(data: bytes):
    """Bytes -> RGB uint8 array (transparency becomes white, EXIF rotation applied)."""
    _, _, Image, ImageOps = _imports()
    if len(data) > MAX_BYTES:
        raise ImageError(f"Image file too large ({len(data) / 1e6:.0f} MB, maximum {MAX_BYTES / 1e6:.0f} MB).")
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except Exception as exc:  # noqa: BLE001
        raise ImageError("This file is not a readable image. Use PNG, JPEG, WebP, BMP or GIF.") from exc
    im = ImageOps.exif_transpose(im)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        bg.alpha_composite(im)
        im = bg
    return np.asarray(im.convert("RGB"), dtype=np.uint8)


def crop_rgb(rgb: np.ndarray, crop) -> np.ndarray:
    """Part of the image inside ``crop`` = (x0, y0, x1, y1) as fractions of width and height."""
    x0, y0, x1, y1 = (min(max(float(v), 0.0), 1.0) for v in crop)
    h, w = rgb.shape[:2]
    a, b = int(round(min(x0, x1) * w)), int(round(max(x0, x1) * w))
    c, d = int(round(min(y0, y1) * h)), int(round(max(y0, y1) * h))
    if b - a < 8 or d - c < 8:
        raise ImageError("The crop area is too small.")
    return rgb[c:d, a:b]


def _hex_rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    try:
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except ValueError:
        return 0, 0, 0


# ------------------------------------------------------------------------------ layers
def _layers(rgb: np.ndarray, opts: TraceOptions, pens: list[tuple[int, int, int]],
            slots: list[int] | None = None) -> list[tuple[int, np.ndarray]]:
    """-> [(pen slot, bool mask of ink)]"""
    cv2, *_ = _imports()
    img = cv2.GaussianBlur(rgb, (3, 3), 0)
    if opts.invert:
        img = 255 - img
    gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
    if opts.use_pen_colors and len(pens) > 0:
        from .imagecolors import pen_layers
        return pen_layers(cv2, img, pens, slots if slots is not None else list(range(len(pens))))
    if opts.threshold is not None:
        cut = float(opts.threshold)
    else:
        cut, _ = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        cut = min(max(cut, 60.0), 215.0)
    return [(min(max(opts.pen, 0), max(0, len(pens) - 1)), gray < cut)]


# ------------------------------------------------------------------------------ tracing
_NB = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))


def _skeleton_paths(sk: np.ndarray) -> list[np.ndarray]:
    """Walk a one pixel wide skeleton into polylines (x, y) pixel coordinates, each pixel run once."""
    ys, xs = np.nonzero(sk)
    n = len(ys)
    if n == 0:
        return []
    h, w = sk.shape
    index = np.full((h, w), -1, dtype=np.int64)
    index[ys, xs] = np.arange(n)
    nb = np.full((n, 8), -1, dtype=np.int64)
    for k, (dy, dx) in enumerate(_NB):
        yy, xx = ys + dy, xs + dx
        ok = (yy >= 0) & (yy < h) & (xx >= 0) & (xx < w)
        nb[ok, k] = index[yy[ok], xx[ok]]
    nbl = [[int(j) for j in row if j >= 0] for row in nb]
    # staircase corners: a diagonal link is redundant when both pixels also touch a common pixel
    sets = [set(r) for r in nbl]
    for i in range(n):
        for j in list(nbl[i]):
            if i < j and abs(int(ys[i]) - int(ys[j])) == 1 and abs(int(xs[i]) - int(xs[j])) == 1 and (sets[i] & sets[j]):
                sets[i].discard(j)
                sets[j].discard(i)
    nbl = [sorted(s) for s in sets]
    deg = np.array([len(r) for r in nbl])
    used: set[tuple[int, int]] = set()
    paths: list[list[int]] = []

    def edge(a: int, b: int) -> tuple[int, int]:
        return (a, b) if a < b else (b, a)

    def walk(a: int, b: int) -> list[int]:
        path = [a, b]
        used.add(edge(a, b))
        prev, cur = a, b
        while deg[cur] == 2:
            nxt = [j for j in nbl[cur] if j != prev and edge(cur, j) not in used]
            if not nxt:
                break
            j = nxt[0]
            used.add(edge(cur, j))
            path.append(j)
            prev, cur = cur, j
        return path

    nodes = [i for i in range(n) if deg[i] != 2]
    for a in nodes:
        for b in nbl[a]:
            if edge(a, b) not in used:
                paths.append(walk(a, b))
    for a in range(n):                                  # closed loops without any node
        for b in nbl[a]:
            if edge(a, b) not in used:
                paths.append(walk(a, b))
    xy = np.stack([xs, ys], axis=1).astype(np.float32)
    out = []
    for p in paths:
        if len(p) < 2:
            continue
        q = xy[p]
        if len(q) > 12 and 0 < float(np.hypot(*(q[0] - q[-1]))) <= 3.0:        # a ring that just misses its start
            q = np.vstack([q, q[:1]])
        out.append(q)
    return out


def _smooth(p: np.ndarray, passes: int = 2) -> np.ndarray:
    if len(p) < 4:
        return p
    closed = bool(np.all(p[0] == p[-1]))
    q = p.copy()
    for _ in range(passes):
        if closed:
            core = q[:-1]
            core = (np.roll(core, 1, 0) + 2 * core + np.roll(core, -1, 0)) / 4
            q = np.vstack([core, core[:1]])
        else:
            q[1:-1] = (q[:-2] + 2 * q[1:-1] + q[2:]) / 4
    return q


def _simplify(cv2, p: np.ndarray, eps: float) -> np.ndarray:
    if len(p) < 3:
        return p
    closed = bool(np.all(p[0] == p[-1]))
    core = p[:-1] if closed else p
    out = cv2.approxPolyDP(core.reshape(-1, 1, 2).astype(np.float32), eps, closed).reshape(-1, 2)
    return np.vstack([out, out[:1]]) if closed else out


def _trace_lines(cv2, skeletonize, mask: np.ndarray, eps: float, min_px: float) -> list[np.ndarray]:
    m = mask.astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8))
    sk = skeletonize(m > 0)
    out = []
    for p in _skeleton_paths(sk):
        p = _simplify(cv2, _smooth(p), eps)
        if len(p) >= 2 and float(np.hypot(*np.diff(p, axis=0).T).sum()) >= min_px:
            out.append(p)
    return out


def _trace_outline(cv2, mask: np.ndarray, eps: float, min_px: float) -> list[np.ndarray]:
    m = cv2.morphologyEx(mask.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    cs, _ = cv2.findContours(m, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    out = []
    for c in cs:
        p = c.reshape(-1, 2).astype(np.float32)
        if len(p) < 4:
            continue
        p = np.vstack([p, p[:1]])
        p = _simplify(cv2, _smooth(p), eps)
        if float(np.hypot(*np.diff(p, axis=0).T).sum()) >= min_px:
            out.append(p)
    return out


def _trace_fill(mask: np.ndarray, step_px: float) -> list[np.ndarray]:
    h, w = mask.shape
    out = []
    flip = False
    y = step_px / 2
    while y < h:
        row = mask[int(y)]
        d = np.diff(np.concatenate([[0], row.astype(np.int8), [0]]))
        starts, ends = np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]
        for a, b in zip(starts, ends):
            if b - a >= 2:
                seg = np.array([[a, y], [b - 1, y]], dtype=np.float32)
                out.append(seg[::-1] if flip else seg)
        flip = not flip
        y += step_px
    return out


def _is_thin(mask: np.ndarray, skeleton_len: float) -> bool:
    """Strokes up to ~1.4 % of the image size count as lines (average stroke width = area / centre-line length)."""
    area = float(mask.sum())
    return skeleton_len > 0 and area / skeleton_len <= max(6.0, 0.014 * max(mask.shape))


# ------------------------------------------------------------------------------ main
def trace_image(data: bytes | np.ndarray, cfg: Config, opts: TraceOptions | None = None) -> TraceResult:
    opts = opts or TraceOptions()
    if opts.mode not in MODES:
        raise ImageError(f"Unknown mode '{opts.mode}'.")
    cv2, skeletonize, *_ = _imports()
    rgb = decode(data) if isinstance(data, (bytes, bytearray)) else data
    if opts.crop is not None:
        rgb = crop_rgb(rgb, opts.crop)
    h0, w0 = rgb.shape[:2]
    if min(h0, w0) < 8:
        raise ImageError("The image is too small.")
    if opts.mode == "auto":
        from .imagetrace_edges import looks_like_photo
        if looks_like_photo(cv2, rgb):
            opts = replace(opts, mode="photo")
    detail = min(max(int(opts.detail), 0), 100)
    side = 500 + detail * 10                                  # long side in working pixels: 500..1500
    if opts.mode == "photo":
        side = 1200                                           # edges: fixed scale, detail sets how many
    k = side / max(h0, w0)
    if k < 1.0:
        rgb = cv2.resize(rgb, (max(1, round(w0 * k)), max(1, round(h0 * k))), interpolation=cv2.INTER_AREA)
    h, w = rgb.shape[:2]

    rect = opts.fit_rect or cfg.safe_rect()
    rw, rh = rect[2] - rect[0], rect[3] - rect[1]
    s = min(rw / w, rh / h)                                   # mm per working pixel
    ox = rect[0] + (rw - w * s) / 2
    oy = rect[1] + (rh - h * s) / 2

    pens = [_hex_rgb(c.hex) for c in cfg.colors]
    multi = opts.use_pen_colors and len(pens) > 0
    palette: list[int] | None = None
    if multi:
        from .imagecolors import choose_pens
        allowed = sorted({s for s in (opts.pen_slots if opts.pen_slots is not None else range(len(pens)))
                          if 0 <= s < len(pens)}) or list(range(len(pens)))
        n = len(allowed) if opts.colors <= 0 else min(int(opts.colors), len(allowed))
        palette = choose_pens(cv2, rgb, pens, n, allowed)
    if opts.mode == "photo":
        from .imagetrace_edges import trace_edges
        slot = min(max(opts.pen, 0), max(0, len(pens) - 1))
        layers = [(slot, None)]
    else:
        layers = _layers(rgb, opts, pens, palette)
    eps = 0.5 + (100 - detail) / 100 * 1.5                    # path simplification in px
    min_px = 2.0 + (100 - detail) / 100 * 6.0                 # drop specks shorter than this
    warnings: list[str] = []
    strokes: list[Stroke] = []
    used_modes: set[str] = set()
    for slot, mask in layers:
        mode = opts.mode
        if mode == "auto":
            sk = skeletonize(cv2.morphologyEx(mask.astype(np.uint8), cv2.MORPH_CLOSE, np.ones((3, 3), np.uint8)) > 0)
            mode = "lines" if _is_thin(mask, float(sk.sum())) else "outline"
        used_modes.add(mode)
        if mode == "photo":
            paths = trace_edges(cv2, rgb, detail, lambda p, e: _simplify(cv2, p, e))
            if opts.shade:
                from .imagetrace_edges import shade_dark
                wmm = opts.pen_widths_mm[slot] if slot < len(opts.pen_widths_mm) else 2.0
                paths += shade_dark(cv2, rgb, max(2.0, max(3.0, 3 * wmm) / s))
        elif mode == "lines":
            paths = _trace_lines(cv2, skeletonize, mask, eps, min_px)
        elif mode == "outline":
            paths = _trace_outline(cv2, mask, eps, min_px)
        else:
            wmm = opts.pen_widths_mm[slot] if slot < len(opts.pen_widths_mm) else 2.0
            paths = _trace_fill(mask, max(1.0, 0.9 * wmm / s))
        cols = [slot] * len(paths)
        if mode == "photo" and multi and palette:
            from .imagecolors import color_paths
            cols = color_paths(cv2, rgb, paths, pens, palette)
        for p, col in zip(paths, cols):
            pts = np.column_stack([ox + p[:, 0] * s, oy + (h - p[:, 1]) * s])      # image Y points down, board Y up
            strokes.append(Stroke(pts, col))
    if not strokes:
        raise ImageError("Nothing to draw was found. Try a different mode, move the detail slider, or turn on Invert.")
    if len(strokes) > MAX_STROKES:
        strokes.sort(key=lambda t: -t.length())
        strokes = strokes[:MAX_STROKES]
        warnings.append(f"The image is very detailed: only the {MAX_STROKES} longest paths are kept. Lower the detail.")
    d = Drawing(strokes, "image")
    info = {"mode": "+".join(sorted(used_modes)), "strokes": len(strokes), "pixels": [w0, h0],
            "length_m": round(d.length() / 1000, 2), "pens": sorted({t.color for t in strokes}),
            "palette": palette, "crop": None if opts.crop is None else list(opts.crop)}
    return TraceResult(d, info, warnings)
