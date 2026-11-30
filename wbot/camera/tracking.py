"""CameraService part: tracking the gondola marker (live pen position seen by the camera)."""
from __future__ import annotations

import logging
import math
import threading
import time
from typing import Any

import numpy as np

from ..errors import MachineError
from . import detect

log = logging.getLogger(__name__)


def marker_pose(corners: np.ndarray) -> tuple[np.ndarray, float]:
    """Centre and angle (rad, counter-clockwise, 0 = upright) of a marker from its four corners in
    board mm, in ArUco order (top-left, top-right, bottom-right, bottom-left of the printed marker)."""
    c = np.asarray(corners, float).reshape(4, 2)
    vx = (c[1] - c[0]) + (c[2] - c[3])                  # along the top and bottom edge
    vy = (c[0] - c[3]) + (c[1] - c[2])                  # up the left and right edge
    a = math.atan2(vx[1], vx[0])
    if vx[0] * vy[1] - vx[1] * vy[0] > 0:               # not mirrored: average both edge directions
        b = math.atan2(vy[1], vy[0]) - math.pi / 2
        a = math.atan2(math.sin(a) + math.sin(b), math.cos(a) + math.cos(b))
    return c.mean(axis=0), a


def pen_from_marker(centre, turn: float, offset) -> tuple[float, float]:
    """Pen = marker centre minus the marker-to-pen offset turned by ``turn`` (rad): how far the gondola
    tilted since the offset was measured. A 3 degree tilt moves a marker 90 mm above the pen almost
    5 mm sideways, so this matters more than any other tracking detail."""
    c, s = math.cos(turn), math.sin(turn)
    ox, oy = float(offset[0]), float(offset[1])
    return float(centre[0] - (c * ox - s * oy)), float(centre[1] - (s * ox + c * oy))


class TrackingMixin:
    # ------------------------------------------------------------------ tracking (gondola marker)
    def _start_tracking(self) -> None:
        self._track_stop = threading.Event()
        self._track_thread = threading.Thread(target=self._track_loop, args=(self._track_stop,), name="camera-track", daemon=True)
        self._track_thread.start()

    def _track_loop(self, stop: threading.Event) -> None:
        seq = 0
        last_seen_seq, tick = 0, 0
        while not stop.wait(0.2):
            tick += 1
            try:
                seq = self._track_once(seq)
            except MachineError:
                pass
            except Exception:  # noqa: BLE001
                log.exception("camera tracking failed")
            src = self.source
            f = src.latest() if src is not None else None
            if f is None or f.seq == last_seen_seq or tick % 2:
                continue
            last_seen_seq = f.seq
            img = self._orient(f.image)
            for step in (self._presence_once, self._watch_once):     # people first: watch skips while someone stands there
                try:
                    step(img)
                except MachineError:
                    pass
                except Exception:  # noqa: BLE001
                    log.exception("camera %s failed", step.__name__)

    def _track_once(self, seq: int) -> int:
        g, src = self.geom, self.source
        gm = self.settings["markers"].get("gondola") or {}
        if g is None or src is None or not gm.get("enabled"):
            return seq
        f = src.latest()
        if f is None or f.seq == seq:
            return seq
        img = self._orient(f.image)
        if (img.shape[1], img.shape[0]) != tuple(g.image_size):
            return f.seq
        found = detect.detect_markers(img, self.settings["markers"]["dict"]).get(int(gm["id"]))
        soll = self.m.phys_xy() if self.m.mapping is not None else None
        ms, _ = self.m.machine_state()
        rec: dict[str, Any] = {"t": f.t, "seen": found is not None, "moving": ms != "idle",
                               "soll": None if soll is None else [round(soll[0], 2), round(soll[1], 2)]}
        if found is not None:
            cb = g.to_board(found, z=float(gm.get("height_mm", 36.0)))      # the four corners in board mm
            mxy, ang = marker_pose(cb)
            off = gm.get("offset_mm", [0.0, 90.0])
            ref = math.radians(float(gm.get("ref_tilt_deg") or 0.0))
            # The tilt comes from the gondola model, not from the marker: a 50 mm marker is ~30 px wide in a
            # 1080p frame, its measured angle is off by a degree or more, the model by a fraction of that.
            pen = pen_from_marker(mxy, 0.0, off)
            tilt = self._model_tilt(pen)
            for _ in range(2):
                pen = pen_from_marker(mxy, tilt - ref, off)
                tilt = self._model_tilt(pen)
            rec.update(marker=[round(float(mxy[0]), 2), round(float(mxy[1]), 2)], pen=[round(pen[0], 2), round(pen[1], 2)],
                       tilt_deg=round(math.degrees(tilt), 2), marker_angle_deg=round(math.degrees(ang), 1),
                       corners=found.tolist())
            if soll is not None:
                dev = math.hypot(pen[0] - soll[0], pen[1] - soll[1])
                rec["dev_mm"] = round(dev, 2)
                self.history.append((f.t, pen[0], pen[1], soll[0], soll[1]))
                self.history = self.history[-600:]
                self._maybe_warn(dev)
        self.track = rec
        self.m._emit({"type": "camera", "data": rec})
        return f.seq

    def _model_tilt(self, pen) -> float:
        """Gondola tilt (rad) the machine model predicts at ``pen``; 0 when it cannot tell."""
        cfg = self.m.cfg
        if getattr(self, "_tilt_cfg", None) is not cfg:
            from ..kinematics import true_model_from_config
            try:
                self._tilt_model = true_model_from_config(cfg)
            except Exception:  # noqa: BLE001
                self._tilt_model = None
            self._tilt_cfg = cfg
        tm = self._tilt_model
        if tm is None or not tm.has_tilt:
            return 0.0
        try:
            return float(tm.tilt_angle(np.asarray([pen], float))[0])
        except Exception:  # noqa: BLE001  (outside the reachable area)
            return 0.0

    def _maybe_warn(self, dev: float) -> None:
        warn = float(self.settings["tracking"]["warn_mm"])
        ms, _ = self.m.machine_state()
        if dev > warn and ms == "idle" and time.time() - self._last_warn > 30.0:
            self._last_warn = time.time()
            self.m.log("warn", f"Camera: the gondola is {dev:.1f} mm away from where it should be "
                               "(belt skipped? wrong reference? learn the marker offset?).")

    def learn_offset(self) -> dict:
        """Marker-to-pen offset from the current pose (machine idle, reference set)."""
        if self.m.mapping is None:
            raise MachineError("Set the reference first.", "no_reference")
        tr, soll = self.track, self.m.phys_xy()
        if soll is None:
            raise MachineError("No position report from the controller.", "no_status", 409)
        if not tr or not tr.get("marker") or time.time() - tr["t"] > 2.0:
            raise MachineError("The gondola marker is not visible right now.", "not_found", 422)
        off = [round(tr["marker"][0] - soll[0], 2), round(tr["marker"][1] - soll[1], 2)]
        with self._lock:
            gm = self.settings["markers"]["gondola"]
            gm["offset_mm"] = off
            gm["ref_tilt_deg"] = round(math.degrees(self._model_tilt(soll)), 3)   # the offset holds at this tilt
            self._save()
            self.history.clear()
        return {"offset_mm": off, "ref_tilt_deg": gm["ref_tilt_deg"]}

    def measure_pen(self, frames: int = 6, timeout: float = 4.0) -> dict:
        """Where the pen is, from several fresh frames while the gondola stands still: median and spread.

        Only frames grabbed after the call count, so a measurement never mixes in the position before
        the last move."""
        t0 = time.time()
        seen: list[list[float]] = []
        last_t = None
        while time.time() - t0 < timeout and len(seen) < frames:
            tr = self.track
            if tr and tr.get("t") != last_t and tr.get("t", 0.0) >= t0:
                last_t = tr["t"]
                if tr.get("pen"):
                    seen.append(tr["pen"])
            time.sleep(0.03)
        if len(seen) < max(3, frames // 2):
            raise MachineError("The gondola marker is not visible right now.", "not_found", 422)
        a = np.asarray(seen, float)
        med = np.median(a, axis=0)
        spread = float(np.percentile(np.hypot(a[:, 0] - med[0], a[:, 1] - med[1]), 80))   # one stray frame is fine
        return {"pen": (float(med[0]), float(med[1])), "spread_mm": round(spread, 2), "frames": len(seen)}

    def estimate_latency(self) -> dict:
        """Camera delay: shift of the software trajectory that best matches the tracked one."""
        h = np.asarray(self.history[-300:], float)
        if len(h) < 20 or np.ptp(h[:, 3]) + np.ptp(h[:, 4]) < 50:
            raise MachineError("Too little movement recorded: move the gondola around a few times first.", "bad_request", 400)
        t = h[:, 0]
        best = (math.inf, 0.0)
        for lag in np.arange(0.0, 1.01, 0.02):
            sx = np.interp(t - lag, t, h[:, 3])
            sy = np.interp(t - lag, t, h[:, 4])
            ok = t - lag >= t[0]
            e = float(np.median(np.hypot(h[ok, 1] - sx[ok], h[ok, 2] - sy[ok]))) if ok.sum() > 10 else math.inf
            best = min(best, (e, float(lag)))
        with self._lock:
            self.settings["latency_ms"] = round(best[1] * 1000.0)
            self._save()
        return {"latency_ms": self.settings["latency_ms"], "median_mm": round(best[0], 2)}
