"""Drawing resolution, preview and the job runner (streams a Plan to the controller)."""
from __future__ import annotations

import logging
import threading
import time
import uuid
from typing import TYPE_CHECKING

import numpy as np

from .drawing import Drawing
from .estimate import JobHistory, eta_s
from .kinematics import Mapping
from .patterns import REGISTRY, build_pattern, pattern_to_dict
from .planner import PlanOptions, plan as make_plan, prepare
from .safety import validate_gcode

if TYPE_CHECKING:
    from .machine import Machine

log = logging.getLogger(__name__)

# Live correction: the job is drawn in parts; between parts the camera measures where the pen really
# is and the reference is moved there, so slipped belts or a drifting reference do not add up.
CHUNK_MM = 500.0          # drawn length per part
CORR_MIN_MM = 0.8         # smaller deviations are camera noise: leave the reference alone
CORR_MAX_MM = 40.0        # larger ones are a wrong reading (marker hidden, reflection), never a real drift
CORR_SPREAD_MM = 1.5      # the frames of one measurement must agree this well
CORR_SETTLE_S = 0.5       # let the gondola swing out before measuring


def split_strokes(d: Drawing, chunk_mm: float = CHUNK_MM) -> list[Drawing]:
    """Consecutive parts of an ordered drawing, each about ``chunk_mm`` of drawn length."""
    parts, cur, acc = [], [], 0.0
    for st in d.strokes:
        cur.append(st)
        acc += st.length()
        if acc >= chunk_mm:
            parts.append(Drawing(cur, d.name))
            cur, acc = [], 0.0
    if cur or not parts:
        parts.append(Drawing(cur, d.name))
    return parts


class JobManager:
    def __init__(self, machine: "Machine"):
        self.m = machine
        self.job: dict | None = None
        self._thread: threading.Thread | None = None
        self._cancel = threading.Event()
        self._intended: Drawing | None = None
        self._t0 = 0.0
        self._plan = None
        self._trace_from = 0
        self._est: dict = {}
        self._live = False
        self._parts: list[Drawing] | None = None
        self._opts: PlanOptions | None = None
        from .machine import STATE_DIR
        self.history = JobHistory(STATE_DIR / "job_history.json" if machine.persist else None)   # learns from finished jobs

    # ----------------------------------------------------------------- helpers
    @property
    def running(self) -> bool:
        return bool(self.job and self.job["state"] in ("planning", "running", "paused")
                    and self._thread is not None and self._thread.is_alive())

    def patterns(self) -> list[dict]:
        return [pattern_to_dict(p) for p in REGISTRY.values()]

    def import_svg(self, data: bytes, name: str) -> dict:
        from .svgimport import svg_to_drawing
        from .machine import MachineError
        try:
            d = svg_to_drawing(data, self.m.cfg, name=name)
        except Exception as exc:  # noqa: BLE001
            raise MachineError(f"The SVG could not be read: {exc}", "bad_svg", 400) from exc
        return {"drawing": d.to_json()}

    def import_image(self, data: bytes, name: str, options: dict | None = None) -> dict:
        """Trace a raster image into pen paths. Options: mode, detail, invert, use_pen_colors, colors, pen_slots, shade, pen, threshold."""
        from .imagetrace import ImageError, TraceOptions, trace_image
        from .machine import MachineError
        o = options or {}
        try:
            t = TraceOptions(mode=str(o.get("mode", "auto")), detail=int(o.get("detail", 50)),
                             invert=bool(o.get("invert", False)), use_pen_colors=bool(o.get("use_pen_colors", False)),
                             shade=bool(o.get("shade", False)), colors=int(o.get("colors") or 0),
                             pen_slots=None if o.get("pen_slots") is None else [int(v) for v in o["pen_slots"]],
                             pen=int(o.get("pen", 0)), threshold=None if o.get("threshold") is None else int(o["threshold"]),
                             crop=None if not o.get("crop") else tuple(float(v) for v in o["crop"][:4]),
                             pen_widths_mm=[c.width_mm for c in self.m.cfg.colors])
            res = trace_image(data, self.m.cfg, t)
        except (ImageError, ValueError) as exc:
            raise MachineError(str(exc), "bad_image", 400) from exc
        res.drawing.name = name
        return {"drawing": res.drawing.to_json(), "info": res.info, "warnings": res.warnings}

    def resolve(self, body: dict, meta: list | None = None, allow_empty: bool = False) -> Drawing:
        """Drawing of a request body: canvas elements, a traced drawing or a test pattern, then the layout.
        ``meta`` (a list) receives the per-element boxes and stroke ranges when elements are used."""
        from .machine import MachineError
        cfg = self.m.cfg
        try:
            if body.get("elements") is not None:
                from .elements import ElementError, compose
                try:
                    d, info = compose(list(body["elements"]), cfg)
                except ElementError as exc:
                    raise MachineError(str(exc), "bad_request", 400) from exc
                if meta is not None:
                    meta.extend(info)
                if not d.strokes and not allow_empty:
                    raise MachineError("Add something to draw first.", "bad_request", 400)
            elif body.get("drawing"):
                d = Drawing.from_json(body["drawing"])
            elif body.get("pattern"):
                pat = body["pattern"]
                d = build_pattern(cfg, pat.get("id"), pat.get("params") or {})
            else:
                raise MachineError("Neither a test pattern nor a drawing was specified.", "bad_request", 400)
        except MachineError:
            raise
        except (ValueError, KeyError) as exc:
            raise MachineError(f"Invalid input: {exc}", "bad_request", 400) from exc
        lay = body.get("layout") or {}
        if lay:
            if lay.get("fit"):
                xmin, ymin, xmax, ymax = cfg.safe_rect()
                d = d.fit_to((xmin, ymin, xmax, ymax), keep_aspect=True)
            d = d.transformed(scale=float(lay.get("scale", 1.0)), rotate_deg=float(lay.get("rotate", 0.0)),
                              dx=float(lay.get("dx", 0.0)), dy=float(lay.get("dy", 0.0)))
        return d

    def _mapping(self) -> tuple[Mapping, bool]:
        if self.m.mapping is not None:
            return self.m.mapping, True
        c = (self.m.cfg.board.width_mm / 2, self.m.cfg.board.height_mm / 2)
        return Mapping.from_config(self.m.cfg, c, c), False

    def compose(self, body: dict) -> dict:
        """Fast preview of canvas elements: the drawing and each element's box, without planning the pen path."""
        meta: list = []
        d = self.resolve(body, meta, allow_empty=True)
        b = d.bounds()
        return {"drawing": d.to_json(), "bounds": None if b is None else [float(v) for v in b], "elements": meta}

    def preview(self, body: dict) -> dict:
        meta: list = []
        d = self.resolve(body, meta, allow_empty=True)
        if body.get("elements") is not None and not d.strokes:      # nothing drawable yet: still report each element's error
            return {"drawing": {"name": "", "strokes": []}, "bounds": None, "estimated_s": 0.0, "warnings": [],
                    "stats": {"strokes": 0, "draw_mm": 0.0}, "elements": meta}
        mp, real = self._mapping()
        live = bool(body.get("live"))
        opts = PlanOptions(dry_run=bool(body.get("dry_run")), speed_scale=float(body.get("speed_scale") or 1.0),
                           optimize=not live, park_at_end=not live)
        p = make_plan(d, self.m.cfg, mp, opts)
        warnings = list(p.warnings)
        if not real:
            warnings.append("No reference set - time estimate uses an assumed reference.")
        est = self._estimate(p.estimated_s)
        out = {"drawing": d.to_json(), "bounds": [float(v) for v in d.bounds()],
               "estimated_s": est["estimated_s"], "estimate": est, "warnings": warnings, "stats": p.stats}
        if body.get("elements") is not None:
            out["elements"] = meta
        return out

    # ---------------------------------------------------------------- estimates
    def _transport(self) -> str:
        return self.m.transport or self.m.cfg.connection.transport

    def _sim_speed(self) -> float:
        return max(float(getattr(self.m, "sim_speed", 1.0) or 1.0), 1e-6) if self._transport() == "sim" else 1.0

    def _estimate(self, modelled_s: float) -> dict:
        """Modelled time corrected by what past jobs on this kind of connection really took."""
        e = self.history.estimate(modelled_s, self._transport())
        sp = self._sim_speed()
        if sp != 1.0:                                   # the simulator may run faster than real time
            e["sim_speed"] = sp
            e["estimated_s"] = round(e["estimated_s"] / sp, 1)
        return e

    # --------------------------------------------------------------------- job
    def start(self, body: dict) -> dict:
        from .machine import MachineError
        m = self.m
        with m._cmd():
            m._ready_for_motion()
            mp = m._need_reference()
            ms, _ = m.machine_state()
            if ms != "idle":
                raise MachineError("The machine is not ready (Idle required).", "not_idle")
            d = self.resolve(body)
            slot = m.revolver_slot()
            live = bool(body.get("live"))
            opts = PlanOptions(dry_run=bool(body.get("dry_run")),
                               speed_scale=float(body.get("speed_scale") or 1.0),
                               optimize=not live, park_at_end=not live,
                               start_phys=m.phys_xy(),
                               current_slot=None if slot is None else slot - 1)
            plan = make_plan(d, m.cfg, mp, opts)
            lines = [ln.text for ln in plan.lines]
            self._check(lines, mp)
            parts = None
            if body.get("correct") and not live and not opts.dry_run:
                why = self._camera_unready()
                if why:
                    m.log("warn", f"Live correction is off for this job: {why}")
                else:
                    parts = split_strokes(prepare(d, m.cfg, mp, opts), CHUNK_MM)
        self._plan, self._intended = plan, d
        self._parts = parts
        self._opts = opts
        emu = m._emulator()
        self._trace_from = len(emu.trace) if emu is not None else 0
        self._cancel.clear()
        self._est = self._estimate(plan.estimated_s)
        self._live = live
        self.job = {"id": uuid.uuid4().hex[:8], "name": body.get("name") or d.name or "Job",
                    "state": "running", "dry_run": opts.dry_run, "progress": 0.0, "line": 0,
                    "total": len(lines), "elapsed_s": 0.0, "eta_s": self._est["estimated_s"],
                    "estimated_s": self._est["estimated_s"], "message": "",
                    "correction": None if parts is None else {"parts": len(parts), "checked": 0, "applied": 0,
                                                              "last_mm": None, "max_mm": None}}
        self._t0 = time.monotonic()
        target = self._run if parts is None else self._run_corrected
        self._thread = threading.Thread(target=target, args=(lines,), name="job", daemon=True)
        self._thread.start()
        m.log("info", f"Job '{self.job['name']}' started ({len(lines)} lines, ~{plan.estimated_s:.0f} s)"
                      f"{' [dry run]' if opts.dry_run else ''}.")
        self._publish()
        return dict(self.job)

    def _check(self, lines: list[str], mp: Mapping) -> None:
        from .machine import MachineError
        m = self.m
        problems = validate_gcode(lines, m.cfg, mp, z_axis=m.axis(m.cfg.servos.pen.axis),
                                  start_outside=m.outside_safe_rect())
        if problems:
            p = problems[0]
            raise MachineError(f"Safety check of the drawing: {p.message} (line {p.index + 1})", "unsafe", 422)

    def _camera_unready(self) -> str | None:
        """Why the camera cannot correct the job right now (None: it can)."""
        cam = self.m.camera
        if cam is None or cam.source is None:
            return "no camera is running."
        if cam.geom is None:
            return "the camera is not aligned to the board."
        if not (cam.settings["markers"].get("gondola") or {}).get("enabled"):
            return "the gondola marker is turned off."
        tr = cam.track
        if not tr or not tr.get("seen") or time.time() - tr.get("t", 0) > 3.0:
            return "the camera does not see the gondola marker."
        return None

    def _publish(self) -> None:
        if self.job:
            self.job["elapsed_s"] = round(time.monotonic() - self._t0, 1) if self._t0 else 0.0
            self.m._emit({"type": "job", "data": dict(self.job)})

    def _run(self, lines: list[str]) -> None:
        m, job = self.m, self.job
        total = len(lines)
        plan, est = self._plan, self._est
        sp, factor = est.get("sim_speed", 1.0), est.get("factor", 1.0)

        def progress(done: int, _total: int) -> None:
            frac = done / total if total else 1.0
            job["line"], job["progress"] = done, round(frac, 4)
            # remaining time from the modelled time of the lines done so far, blended with this job's real pace
            t_done = plan.line_end[min(done, len(plan.line_end)) - 1] if done and plan.line_end else frac * plan.estimated_s
            job["eta_s"] = round(eta_s(plan.estimated_s, t_done, (time.monotonic() - self._t0) * sp, factor) / sp, 1)
            self._publish()

        try:
            with m._cmd_lock:
                res = m.client.stream(lines, on_progress=progress, cancel=self._cancel, stop_on_error=True)
                if self._cancel.is_set():
                    self._finish_cancel()
                    return
                if not getattr(res, "ok", True):
                    raise RuntimeError(f"Controller error: {getattr(res, 'message', '') or getattr(res, 'status', 'unknown')}")
                if not m.client.wait_idle(timeout=600.0, cancel=self._cancel):
                    if self._cancel.is_set():
                        self._finish_cancel()
                        return
                    raise RuntimeError("Timed out waiting for the job to finish.")
            job["state"], job["progress"], job["eta_s"] = "done", 1.0, 0.0
            elapsed = time.monotonic() - self._t0
            if not job.get("dry_run") and not self._live:            # learn: modelled vs. real duration
                self.history.record(transport=self._transport(), est_s=plan.estimated_s, actual_s=elapsed * sp,
                                    draw_mm=float(plan.stats.get("draw_mm", 0.0)), travel_mm=float(plan.stats.get("travel_mm", 0.0)),
                                    strokes=int(plan.stats.get("strokes", 0)))
            m.log("info", f"Job '{job['name']}' finished in {elapsed:.0f} s (estimated {job.get('estimated_s', 0):.0f} s).")
        except Exception as exc:  # noqa: BLE001
            if job["state"] not in ("cancelled",):
                job["state"], job["message"] = "error", str(exc)
                m.log("error", f"Job aborted: {exc}")
        finally:
            self._publish()

    def _run_corrected(self, _lines: list[str]) -> None:
        """Draw the job part by part; after each part the camera checks the pen and fixes the reference."""
        from .machine import MachineError
        m, job, base = self.m, self.job, self._opts
        parts, plan, est = self._parts, self._plan, self._est
        sp, factor = est.get("sim_speed", 1.0), est.get("factor", 1.0)
        total_mm = sum(st.length() for d in parts for st in d.strokes) or 1.0
        done_mm, done_lines = 0.0, 0
        try:
            with m._cmd_lock:
                for i, part in enumerate(parts):
                    last = i == len(parts) - 1
                    slot = m.revolver_slot()
                    opts = PlanOptions(dry_run=False, speed_scale=base.speed_scale, optimize=False, park_at_end=last,
                                       start_phys=m.phys_xy(), current_slot=None if slot is None else slot - 1)
                    mp = m._need_reference()
                    p = make_plan(part, m.cfg, mp, opts)
                    lines = [ln.text for ln in p.lines]
                    try:
                        self._check(lines, mp)
                    except MachineError as exc:
                        raise RuntimeError(exc.message) from exc
                    part_mm = sum(st.length() for st in part.strokes)

                    def progress(done: int, n: int, _b=done_mm, _l=done_lines, _pm=part_mm) -> None:
                        frac = min(1.0, (_b + _pm * (done / n if n else 1.0)) / total_mm)
                        job["line"], job["progress"] = _l + done, round(frac, 4)
                        job["eta_s"] = round(eta_s(plan.estimated_s, frac * plan.estimated_s,
                                                   (time.monotonic() - self._t0) * sp, factor) / sp, 1)
                        self._publish()

                    res = m.client.stream(lines, on_progress=progress, cancel=self._cancel, stop_on_error=True)
                    if self._cancel.is_set():
                        self._finish_cancel()
                        return
                    if not getattr(res, "ok", True):
                        raise RuntimeError(f"Controller error: {getattr(res, 'message', '') or getattr(res, 'status', 'unknown')}")
                    if not m.client.wait_idle(timeout=600.0, cancel=self._cancel):
                        if self._cancel.is_set():
                            self._finish_cancel()
                            return
                        raise RuntimeError("Timed out waiting for the job to finish.")
                    done_mm += part_mm
                    done_lines += len(lines)
                    if not last:
                        self._correct()
            job["state"], job["progress"], job["eta_s"] = "done", 1.0, 0.0
            c = job.get("correction") or {}
            m.log("info", f"Job '{job['name']}' finished in {time.monotonic() - self._t0:.0f} s; camera checked "
                          f"{c.get('checked', 0)}x, corrected {c.get('applied', 0)}x.")
        except Exception as exc:  # noqa: BLE001
            if job["state"] not in ("cancelled",):
                job["state"], job["message"] = "error", str(exc)
                m.log("error", f"Job aborted: {exc}")
        finally:
            self._publish()

    def _correct(self) -> None:
        """Measure the pen with the camera (gondola at rest, pen up) and move the reference there."""
        from .machine import MachineError
        m, c = self.m, self.job["correction"]
        if self._camera_unready():
            return
        if self._cancel.wait(CORR_SETTLE_S / self._sim_speed()):
            return
        try:
            meas = m.camera.measure_pen(frames=6, timeout=4.0)
        except MachineError:
            return
        soll = m.phys_xy()
        if soll is None:
            return
        dx, dy = meas["pen"][0] - soll[0], meas["pen"][1] - soll[1]
        dev = float(np.hypot(dx, dy))
        c["checked"] += 1
        c["last_mm"] = round(dev, 2)
        c["max_mm"] = round(max(dev, c["max_mm"] or 0.0), 2)
        if meas["spread_mm"] > CORR_SPREAD_MM:
            c["note"] = f"camera reading unsteady ({meas['spread_mm']:.1f} mm)"
            return
        if dev < self._corr_min_mm():
            c["note"] = "on target"
            return
        if dev > CORR_MAX_MM:
            c["note"] = f"{dev:.0f} mm is too far to be real"
            m.log("warn", f"Camera: the pen seems {dev:.0f} mm off - too far to be real, the drawing is not shifted.")
            return
        if m.shift_reference(*meas["pen"]):
            c["applied"] += 1
            c["note"] = "corrected"
            m.log("info", f"Live correction: pen was {dev:.1f} mm off (dx {dx:+.1f}, dy {dy:+.1f}) - corrected.")
        else:
            c["note"] = "the corrected position would leave part of the drawing area out of reach"

    def _corr_min_mm(self) -> float:
        """Deviation below which a correction would only follow camera noise."""
        g = self.m.camera.geom if self.m.camera else None
        return max(CORR_MIN_MM, 2.0 * float(getattr(g, "rms_mm", 0.0) or 0.0))

    def _finish_cancel(self) -> None:
        m, job = self.m, self.job
        if job["state"] == "error":                  # link_lost() already reported the real cause
            return
        if m.estopped:                               # never unlock or move a servo after an emergency stop
            job["state"], job["message"] = "cancelled", "Emergency stop"
            return
        job["state"], job["message"] = "cancelled", "Cancelled"
        m.log("warn", "Job cancelled - lifting the pen.")
        try:
            st, _ = m.machine_state()
            if st == "alarm":
                m.client.unlock()
            m._send_lines(m._servo_lines("pen", m.cfg.servos.pen.up_deg))
        except Exception as exc:  # noqa: BLE001
            m.log("error", f"Lifting the pen after the cancel failed: {exc}")

    # ---------------------------------------------------------------- controls
    def cancel(self) -> None:
        if self.running:
            self._cancel.set()

    def on_hold(self) -> None:
        if self.job and self.job["state"] == "running":
            self.job["state"] = "paused"
            self._publish()

    def on_resume(self) -> None:
        if self.job and self.job["state"] == "paused":
            self.job["state"] = "running"
            self._publish()

    def on_estop(self) -> None:
        if self.running:
            self._cancel.set()
            self.job["state"], self.job["message"] = "cancelled", "Emergency stop"
            self._publish()

    def link_lost(self) -> None:
        if self.running:
            self._cancel.set()
            self.job["state"], self.job["message"] = "error", "Connection lost"
            self._publish()

    def abort_on_disconnect(self) -> None:
        self._cancel.set()

    def info(self) -> dict | None:
        if self.job:
            self.job["elapsed_s"] = round(time.monotonic() - self._t0, 1) if self.running else self.job["elapsed_s"]
        return dict(self.job) if self.job else None

    # --------------------------------------------------------------- simulator
    def trace_error(self, trace) -> dict | None:
        """Deviation of the physically drawn trace from the intended strokes (mm)."""
        if self._intended is None or not self._intended.strokes:
            return None
        try:
            from shapely.geometry import LineString, MultiLineString, Point
        except ImportError:
            return None
        lines = [LineString(s.pts) for s in self._intended.strokes if len(s.pts) >= 2]
        if not lines:
            return None
        target = MultiLineString(lines)
        pts = []
        for seg in trace[self._trace_from:]:
            if seg.pen_down:
                n = max(2, int(np.hypot(seg.x1 - seg.x0, seg.y1 - seg.y0) / 2.0) + 1)
                for t in np.linspace(0, 1, n):
                    pts.append((seg.x0 + t * (seg.x1 - seg.x0), seg.y0 + t * (seg.y1 - seg.y0)))
        if not pts:
            return None
        dev = np.array([target.distance(Point(p)) for p in pts[:: max(1, len(pts) // 4000)]])
        return {"max_mm": float(dev.max()), "mean_mm": float(dev.mean()),
                "p95_mm": float(np.percentile(dev, 95)), "samples": int(len(dev))}
