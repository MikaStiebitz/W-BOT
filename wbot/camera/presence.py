"""People at the board: silhouette, a stick skeleton, and a "see-through" filter. No model download.

* Foreground: an adaptive background model (MOG2, slow learning) of the low-resolution picture. The
  gondola and its belts move by design; their projected area is masked out by the caller.
* Person: a large foreground blob (plus OpenCV's HOG people detector where the installed OpenCV has it).
  On/off with hysteresis so a single noisy frame does not flip it.
* Skeleton: the medial axis of the silhouette (scikit-image ``skeletonize``), drawn as short segments.
  It is a shape skeleton, not a joint model: honest, cheap and fun.
* Filter: pixels under the person are replaced by the last clean background of that spot.
"""
from __future__ import annotations

import time

import cv2
import numpy as np

WORK_W = 480
MIN_AREA_FRAC = 0.02           # of the image
ON_FRAMES, OFF_FRAMES = 2, 6


class PresenceWatch:
    def __init__(self) -> None:
        self.reset()
        self.hog = None                         # OpenCV 5 moved the HOG people detector out of the main package
        if hasattr(cv2, "HOGDescriptor"):
            self.hog = cv2.HOGDescriptor()
            self.hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())

    def reset(self) -> None:
        self.bg = cv2.createBackgroundSubtractorMOG2(history=400, varThreshold=28, detectShadows=False)
        self.clean: np.ndarray | None = None
        self.mask: np.ndarray | None = None          # small person mask (uint8)
        self.k = 1.0
        self.n = 0
        self._on = self._off = 0
        self.present = False
        self.since = 0.0
        self.last_seen = 0.0
        self.state: dict = {"present": False}

    def update(self, img: np.ndarray, exclude: list[np.ndarray] | None = None, warmup: int = 15) -> dict:
        """``exclude``: polygons (full-resolution px) that move on purpose (gondola, belts)."""
        h0, w0 = img.shape[:2]
        k = WORK_W / w0
        small = cv2.resize(img, (WORK_W, int(h0 * k)), interpolation=cv2.INTER_AREA)
        if self.clean is None or self.clean.shape != small.shape:
            self.reset()
            self.clean = small.astype(np.float32)
        self.k, self.n = k, self.n + 1
        fg = self.bg.apply(small, learningRate=0.02 if self.n < warmup else 0.003)
        fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        for poly in exclude or []:
            cv2.fillPoly(fg, [np.round(np.asarray(poly) * k).astype(np.int32)], 0)
        fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
        H, W = fg.shape
        n, lab, st, _ = cv2.connectedComponentsWithStats(fg, 8)
        cand = [i for i in range(1, n) if st[i][4] > MIN_AREA_FRAC * W * H and st[i][3] > 0.18 * H]
        blob = max(cand, key=lambda i: st[i][4]) if cand else None
        hog_hit = False
        if self.hog is not None and self.n % 3 == 0 and self.n >= warmup:
            rects, weights = self.hog.detectMultiScale(small, winStride=(8, 8), padding=(8, 8), scale=1.06)
            hog_hit = any(float(w) > 0.6 for w in np.ravel(weights)) if len(rects) else False
        seen = self.n >= warmup and (blob is not None or hog_hit)
        if seen:
            self._on, self._off = self._on + 1, 0
        else:
            self._off, self._on = self._off + 1, 0
        now = time.time()
        if not self.present and self._on >= ON_FRAMES:
            self.present, self.since = True, now
        elif self.present and self._off >= OFF_FRAMES:
            self.present = False
        mask = (lab == blob).astype(np.uint8) * 255 if blob is not None else np.zeros_like(fg)
        self.mask = mask
        # clean background: learn only where nobody is (and slowly, so new ink is taken over)
        free = cv2.dilate(mask, np.ones((15, 15), np.uint8)) == 0
        self.clean[free] = self.clean[free] * 0.85 + small[free].astype(np.float32) * 0.15
        st_out: dict = {"present": self.present, "t": now}
        if self.present:
            self.last_seen = now
            st_out["since"] = round(now - self.since, 1)
        if blob is not None:
            x, y, w, h = (int(v) for v in st[blob][:4])
            st_out["bbox"] = [round(x / k), round(y / k), round((x + w) / k), round((y + h) / k)]
            cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            c = max(cnts, key=cv2.contourArea)
            c = cv2.approxPolyDP(c, 1.5, True).reshape(-1, 2)
            st_out["outline"] = (c / k).round(1).tolist()
            st_out["skeleton"] = self._skeleton(mask, k)
        self.state = st_out
        return st_out

    @staticmethod
    def _skeleton(mask: np.ndarray, k: float) -> list[list[float]]:
        """Medial axis of the silhouette as short segments [x0, y0, x1, y1] in full-resolution px."""
        from skimage.morphology import skeletonize
        sk = skeletonize(cv2.GaussianBlur(mask, (7, 7), 0) > 127)
        ys, xs = np.nonzero(sk)
        pts = set(zip(xs.tolist(), ys.tolist()))
        segs = []
        for x, y in pts:
            for dx, dy in ((1, 0), (0, 1), (1, 1), (1, -1)):
                if (x + dx, y + dy) in pts:
                    segs.append([x / k, y / k, (x + dx) / k, (y + dy) / k])
        return [[round(v, 1) for v in s] for s in segs[:4000]]

    def filtered(self, img: np.ndarray) -> np.ndarray:
        """``img`` with the person replaced by the remembered background (soft edge)."""
        if self.mask is None or self.clean is None or not self.mask.any():
            return img
        h0, w0 = img.shape[:2]
        m = cv2.dilate(self.mask, np.ones((11, 11), np.uint8))
        m = cv2.GaussianBlur(cv2.resize(m, (w0, h0), interpolation=cv2.INTER_LINEAR), (0, 0), 4).astype(np.float32) / 255
        bg = cv2.resize(self.clean, (w0, h0), interpolation=cv2.INTER_LINEAR)
        return (img.astype(np.float32) * (1 - m[:, :, None]) + bg * m[:, :, None]).clip(0, 255).astype(np.uint8)
