"""Safe motion and servo commands for :class:`wbot.machine.Machine`."""
from __future__ import annotations

import logging

import numpy as np

from .errors import MachineError
from .servo import ServoLimitError, ServoModel

log = logging.getLogger(__name__)


class MotionMixin:
    # ------------------------------------------------------------------ motion
    def _fmt_feed(self, feed: float | None, default: float) -> float:
        f = float(feed or default)
        if not 10 <= f <= max(self.cfg.firmware.max_rate_mm_min, 1.0) * 1.0001:
            raise MachineError(f"Feed rate {f:.0f} mm/min outside 10..{self.cfg.firmware.max_rate_mm_min:.0f}.",
                               "bad_feed", 400)
        return f

    def _move_lines(self, points: np.ndarray, feed: float) -> list[str]:
        mp = self._need_reference()
        m = self.cfg.motion
        fw = mp.path_to_firmware(points, m.predistort_tolerance_mm, m.max_chord_mm, m.min_chord_mm)
        lines = [f"G1 X{p[0]:.3f} Y{p[1]:.3f} F{feed:.0f}" if i == 0 else f"G1 X{p[0]:.3f} Y{p[1]:.3f}"
                 for i, p in enumerate(fw[1:])]
        return ["G21", "G90"] + lines

    def _check_target(self, x: float, y: float) -> None:
        xmin, ymin, xmax, ymax = self.cfg.safe_rect()
        if not (xmin <= x <= xmax and ymin <= y <= ymax):
            raise MachineError(
                f"Target ({x:.1f}, {y:.1f}) mm is outside the permitted area "
                f"({xmin:.0f}..{xmax:.0f} x {ymin:.0f}..{ymax:.0f} mm).", "out_of_bounds", 422)
        if not self.cfg.belts_steep_enough([(x, y)])[0]:
            raise MachineError(f"Target ({x:.1f}, {y:.1f}) mm is too high for this side: a belt would be flatter than "
                               f"{self.cfg.motion.min_belt_angle_deg:.0f} deg and the gondola would tilt.", "out_of_bounds", 422)

    def goto(self, x: float, y: float, feed: float | None = None, pen: str | None = "up") -> dict:
        with self._cmd():
            self._ready_for_motion()
            self._need_reference()
            self._check_target(x, y)
            cur = self.phys_xy()
            if cur is None:
                raise MachineError("Current position unknown.", "no_position")
            if pen != "keep" and (self.pen_up() is not True or not self.pen_known):
                self._servo_move_locked("pen", self.cfg.servos.pen.up_deg)
            f = self._fmt_feed(feed, self.cfg.motion.travel_feed_mm_min)
            self._send_lines(self._move_lines(np.array([cur, (x, y)]), f))
        return {"ok": True}

    def jog(self, dx: float, dy: float, feed: float | None = None, pen: str | None = None) -> dict:
        with self._cmd():
            self._ready_for_motion()
            if abs(dx) > 500 or abs(dy) > 500:
                raise MachineError("Jog step too large (max. 500 mm).", "bad_step", 400)
            f = self._fmt_feed(feed, self.cfg.motion.jog_feed_mm_min)
            if self.mapping is None:
                raise MachineError("Jog is locked without a reference - confirm the gondola position first.",
                                   "no_reference")
            cur = self.phys_xy()
            if cur is None:
                raise MachineError("Current position unknown.", "no_position")
            tx, ty = cur[0] + dx, cur[1] + dy
            xmin, ymin, xmax, ymax = self.cfg.safe_rect()
            want = (tx, ty)
            tx, ty = min(max(tx, xmin), xmax), min(max(ty, ymin), ymax)   # stop at the edge
            if not self.cfg.belts_steep_enough([(tx, ty)])[0]:              # ... and where a belt gets too flat
                ts = np.linspace(1.0, 0.0, 101)
                path = np.column_stack([cur[0] + ts * (tx - cur[0]), cur[1] + ts * (ty - cur[1])])
                ok = self.cfg.belts_steep_enough(path)
                tx, ty = (float(path[np.argmax(ok), 0]), float(path[np.argmax(ok), 1])) if ok.any() else cur
            if np.hypot(tx - cur[0], ty - cur[1]) < 1e-6:
                raise MachineError("At the edge of the permitted area.", "out_of_bounds", 422)
            # Pen position unknown after power-up/reset (Z sits at 0 = "down"): lift first, never scribble.
            if pen == "up" or (pen is None and not self.pen_known):
                self._servo_move_locked("pen", self.cfg.servos.pen.up_deg)
            self._send_lines(self._move_lines(np.array([cur, (tx, ty)]), f))
        clamped = abs(want[0] - tx) > 1e-6 or abs(want[1] - ty) > 1e-6
        out = {"ok": True, "target": [tx, ty], "clamped": clamped}
        if clamped:
            out["warning"] = f"Step shortened at the edge of the permitted area (target {tx:.1f} | {ty:.1f} mm)."
        return out

    def park(self) -> dict:
        x, y = self.cfg.motion.park_position
        return self.goto(x, y, None, "up")

    # ------------------------------------------------------------------- servos
    def _servo_lines(self, which: str, angle: float) -> list[str]:
        spec = self.cfg.servos.pen if which == "pen" else self.cfg.servos.revolver
        model = ServoModel(spec)
        try:
            value = model.axis_value(angle)
        except ServoLimitError as exc:
            raise MachineError(str(exc), "servo_limit", 422) from exc
        prev = self.pen_angle() if which == "pen" else self.revolver_angle()
        wait = model.travel_time_s(prev, angle)
        return [f"G1 {spec.axis}{value:.3f} F{spec.speed_deg_s * 60:.0f}", f"G4 P{wait:.2f}"]

    def _servo_move_locked(self, which: str, angle: float) -> None:
        if which == "revolver":
            if not self.cfg.servos.revolver.enabled:
                raise MachineError("The revolver servo is disabled in the config.", "no_revolver", 422)
            if self.pen_up() is not True or not self.pen_known:  # pen first, never both at once
                self._send_lines(self._servo_lines("pen", self.cfg.servos.pen.up_deg))
                self.pen_known = True
        self._send_lines(self._servo_lines(which, angle))
        if which == "pen":
            self.pen_known = True

    def set_pen(self, state: str | None = None, angle: float | None = None) -> dict:
        pen = self.cfg.servos.pen
        if angle is None:
            if state not in ("up", "down"):
                raise MachineError("state must be 'up' or 'down'.", "bad_request", 400)
            angle = pen.up_deg if state == "up" else pen.down_deg
        with self._cmd():
            self._ready_for_motion()
            self._servo_move_locked("pen", float(angle))
        return self.state()

    def set_revolver(self, slot: int | None = None, angle: float | None = None) -> dict:
        slots = self.cfg.servos.revolver.slots_deg
        if angle is None:
            if slot is None or not 1 <= slot <= len(slots):
                raise MachineError(f"slot must be 1..{len(slots)}.", "bad_request", 400)
            angle = slots[slot - 1]
        with self._cmd():
            self._ready_for_motion()
            self._servo_move_locked("revolver", float(angle))
        return self.state()

    # ----------------------------------------------------- full-range pulse test
    def servo_board_window(self, which: str) -> dict:
        """The pulse window the *board* enforces for a servo axis (read from ``$CD``; the config on the simulator).
        It is the hard limit of every pulse test: nothing can be sent beyond it."""
        if which not in ("pen", "revolver"):
            raise MachineError("servo must be 'pen' or 'revolver'.", "bad_request", 400)
        spec = self.cfg.servos.pen if which == "pen" else self.cfg.servos.revolver
        cache = self.__dict__.setdefault("_win_cache", {})
        if which in cache:
            return cache[which]
        self._require_conn()
        if self.transport == "sim":
            m = ServoModel(spec)
            win = {"min_us": float(m.fw_min_us), "max_us": float(m.fw_max_us), "axis_min": float(spec.axis_min),
                   "axis_travel": float(spec.axis_travel), "axis": spec.axis, "source": "config"}
        else:
            from .fluidnc_config import parse_dump
            dump = parse_dump("\n".join(self.client.query("$CD", timeout=10.0))) or {}
            ax = ((dump.get("axes") or {}).get(spec.axis.lower()) or {})
            rc = ((ax.get("motor0") or {}).get("rc_servo") or {})
            try:
                win = {"min_us": float(rc["min_pulse_us"]), "max_us": float(rc["max_pulse_us"]),
                       "axis_min": float(ax["homing"]["mpos_mm"]), "axis_travel": float(ax["max_travel_mm"]),
                       "axis": spec.axis, "source": "board"}
            except (KeyError, TypeError, ValueError):
                raise MachineError(f"The board has no servo on axis {spec.axis} (or its config could not be read).",
                                   "no_servo", 409) from None
        cache[which] = win
        return win

    def set_servo_pulse(self, servo: str, us: float) -> dict:
        """Drive a servo to a pulse width in microseconds, inside the board's own window (full-range test)."""
        w = self.servo_board_window(servo)
        us = float(us)
        if not (w["min_us"] - 0.5 <= us <= w["max_us"] + 0.5):
            raise MachineError(f"{us:.0f} us is outside the {w['min_us']:.0f}..{w['max_us']:.0f} us window of the board "
                               "(upload a config with a wider window to test further).", "servo_limit", 422)
        us = min(max(us, w["min_us"]), w["max_us"])
        axis = w["axis_min"] + (us - w["min_us"]) / (w["max_us"] - w["min_us"]) * w["axis_travel"]
        spec = self.cfg.servos.pen if servo == "pen" else self.cfg.servos.revolver
        with self._cmd():
            self._ready_for_motion()
            if servo == "revolver" and (self.pen_up() is not True or not self.pen_known):   # pen first, never both at once
                self._send_lines(self._servo_lines("pen", self.cfg.servos.pen.up_deg))
                self.pen_known = True
            lines = [f"G1 {spec.axis}{axis:.3f} F{spec.speed_deg_s * 60:.0f}", "G4 P0.60"]
            res = self.client.stream(lines, stop_on_error=True)          # the board window is the limit, not the host window
            if not getattr(res, "ok", True):
                raise MachineError(f"Controller reports an error: {getattr(res, 'message', '') or getattr(res, 'status', 'unknown')}", "controller_error")
            if not self.client.wait_idle(timeout=30.0):
                raise MachineError("Timed out waiting for the servo.", "timeout", 504)
            if servo == "pen":
                self.pen_known = True
        return {"us": us, "axis_value": round(axis, 3), "window": w}

    def set_servo_raw(self, servo: str, angle: float) -> dict:
        if servo not in ("pen", "revolver"):
            raise MachineError("servo must be 'pen' or 'revolver'.", "bad_request", 400)
        with self._cmd():
            self._ready_for_motion()
            self._servo_move_locked(servo, float(angle))
        return self.state()
