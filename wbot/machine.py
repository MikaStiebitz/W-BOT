"""Machine controller: connection, reference, safe motion, servos, jobs, e-stop.

Everything that moves the machine passes through :meth:`Machine._send_lines`, which
runs the independent G-code validator (``wbot.safety``) first.
All public methods are thread-safe and return plain JSON-able data.
"""
from __future__ import annotations

import contextlib
import json
import logging
import threading
import time
from pathlib import Path
from typing import Any, Callable

import numpy as np

from .config import Config, deep_update, dump_config, load_config, save_config
from .kinematics import KinematicsError, Mapping
from .safety import PEN_TOL_DEG, pen_state_after, validate_gcode
from .servo import ServoLimitError, ServoModel

log = logging.getLogger(__name__)
STATE_DIR = Path(__file__).resolve().parent.parent / "config" / "state"
REFERENCE_FILE = STATE_DIR / "reference.json"
FAKE_REFERENCE_FILE = STATE_DIR / "reference-fakeboard.json"   # loopback boards (sim-server) never touch the real one
LOOPBACK_HOSTS = ("localhost", "127.0.0.1", "::1")
FW_MATCH_MM = 0.05
WIFI_WATCHDOG_S = 8.0      # WiFi stalls longer than a cable; link loss still aborts jobs (Not-Halt)


class MachineError(Exception):
    def __init__(self, message: str, code: str = "error", status: int = 409):
        super().__init__(message)
        self.message, self.code, self.status = message, code, status


class Machine:
    def __init__(self, cfg: Config | None = None, listener: Callable[[dict], None] | None = None,
                 config_path: str | Path | None = None, persist: bool = False):
        self.persist = persist                  # write config changes to disk (CLI/server only)
        self.config_path = Path(config_path) if config_path else None
        self.cfg = cfg or load_config(self.config_path)
        self.listener = listener
        self._lock = threading.RLock()          # protects connection/reference fields
        self._cmd_lock = threading.Lock()       # one motion command at a time
        self.client = None
        self.link = None
        self.transport: str | None = None
        self.port: str | None = None
        self.host: str | None = None            # WiFi board host (None for sim/serial)
        self.protocol: str | None = None        # "telnet" | "websocket" (WiFi only)
        self.conn_status = "disconnected"
        self.conn_error: str | None = None
        self.firmware_name: str | None = None
        self.mapping: Mapping | None = None
        self.reference: dict | None = None      # {physical, firmware, restored, uncertain}
        self.warnings: list[str] = []
        self.jobs = None                        # JobManager (set lazily, see jobs.py)
        self._sim_trace_sent = 0
        self._last_ref_save = 0.0
        self.pen_known = False                  # pen position commanded since connect/reset
        self.sim_opts: dict = {}

    @contextlib.contextmanager
    def _cmd(self):
        """One motion command at a time. Refuses (instead of silently queueing behind a running
        job) so that a UI click or an AI tool call gets an immediate, clear answer."""
        if self.jobs and self.jobs.running:
            raise MachineError("Ein Job läuft - erst pausieren oder abbrechen.", "job_running")
        if not self._cmd_lock.acquire(blocking=False):
            raise MachineError("Die Maschine ist gerade beschäftigt - einen Moment bitte.", "busy")
        try:
            yield
        finally:
            self._cmd_lock.release()

    # ------------------------------------------------------------------ events
    def _emit(self, msg: dict) -> None:
        cb = self.listener
        if cb:
            try:
                cb(msg)
            except Exception:  # noqa: BLE001
                log.exception("listener failed")

    def log(self, level: str, text: str) -> None:
        self._emit({"type": "log", "level": level, "text": text, "t": time.time()})
        getattr(log, "warning" if level == "warn" else "info" if level != "error" else "error")(text)

    def _warn(self, text: str) -> None:
        if text not in self.warnings:
            self.warnings.append(text)
        self.log("warn", text)

    # -------------------------------------------------------------- connection
    @staticmethod
    def list_ports() -> list[dict]:
        from .fluidnc.serial_link import list_ports
        return [{"device": p["device"], "description": p.get("description", "")} for p in list_ports()]

    def connect(self, transport: str | None = None, port: str | None = None,
                baudrate: int | None = None, sim: dict | None = None,
                host: str | None = None, protocol: str | None = None) -> dict:
        with self._lock:
            if self.client is not None and self.client.state.link != "open":
                self.disconnect()                # link was lost: clean up, then reconnect
            if self.client is not None:
                raise MachineError("Bereits verbunden - erst trennen.", "already_connected")
            transport = transport or self.cfg.connection.transport
            self.conn_status, self.conn_error = "connecting", None
        try:
            if transport == "sim":
                from .sim import make_sim_link
                link = make_sim_link(self.cfg, **self._sim_kwargs(sim or {}))
                self.port = "Simulator"
            elif transport == "serial":
                from .fluidnc.serial_link import SerialLink
                port = port or self.cfg.connection.serial.port
                if not port:
                    raise MachineError("Kein COM-Port gewaehlt.", "no_port", 400)
                link = SerialLink(port, baudrate or self.cfg.connection.serial.baudrate)
                self.port = port
            elif transport == "wifi":
                link = self._wifi_link(host, protocol, port)
            else:
                raise MachineError(f"Unbekannter Transport '{transport}'.", "bad_transport", 400)
            from .fluidnc.client import FluidNCClient
            wifi = transport == "wifi"
            client = FluidNCClient(link, rx_buffer_bytes=self.cfg.connection.serial.rx_buffer_bytes,
                                   status_hz=self.cfg.connection.status_poll_hz,
                                   listener=self._on_client_event,
                                   watchdog_s=WIFI_WATCHDOG_S if wifi else 5.0)
            info = client.connect(timeout=10.0 if wifi else 8.0)
        except MachineError:
            self.conn_status = "disconnected"
            self.host = self.protocol = None
            raise
        except Exception as exc:  # noqa: BLE001
            self.conn_status, self.conn_error = "error", str(exc)
            self.host = self.protocol = None
            self.log("error", f"Verbindung fehlgeschlagen: {exc}")
            raise MachineError(f"Verbindung fehlgeschlagen: {exc}", "connect_failed", 502) from exc
        with self._lock:
            self.client, self.link, self.transport = client, link, transport
            self.conn_status = "connected"
            self.firmware_name = getattr(info, "firmware", None) or getattr(info, "version", None)
            self.mapping, self.reference = None, None
            self._sim_trace_sent = 0
            self.pen_known = False
            self.sim_opts = dict(sim or {})
        self._emit({"type": "trace", "data": {"clear": True}})
        label = f"{transport}/{self.protocol}" if transport == "wifi" else transport
        self.log("info", f"Verbunden über {label} ({self.port}).")
        self._check_axes()
        self._try_restore_reference()
        return self.state()

    def _wifi_link(self, host: str | None, protocol: str | None, port: Any):
        """Link to a FluidNC board over WiFi; sets ``self.port`` to ``host:port`` for the state."""
        from .fluidnc.link import LinkError
        from .fluidnc.wifi import default_port, make_board_link, normalize_protocol
        w = self.cfg.connection.wifi
        host = (host or w.host or "").strip()
        if not host:
            raise MachineError("Kein Host fuer die WLAN-Verbindung angegeben.", "no_host", 400)
        try:
            proto = normalize_protocol(protocol or w.protocol)
            if port in (None, "", 0):
                p = w.effective_port if proto == w.protocol else default_port(proto)
            else:
                p = int(port)
            link = make_board_link(proto, host, p)
        except (LinkError, ValueError) as exc:
            raise MachineError(f"WLAN-Verbindung nicht moeglich: {exc}", "bad_wifi", 400) from exc
        self.host, self.protocol = host, proto
        self.port = f"{host}:{p}"
        return link

    def _sim_kwargs(self, sim: dict) -> dict:
        kw: dict[str, Any] = {}
        if "speed" in sim and sim["speed"]:
            kw["speed"] = float(sim["speed"])
        kw["physical_start"] = tuple(sim.get("physical_start") or self.cfg.firmware.boot_physical)
        if sim.get("perturb"):
            kw["true_overrides"] = dict(sim["perturb"])
        return kw

    def _check_axes(self) -> None:
        st = self.client.state
        n = len(st.mpos or ())
        want = 4 if self.cfg.servos.revolver.enabled else 3
        if n and n < want:
            self._warn(f"Firmware meldet nur {n} Achsen, erwartet {want} "
                       "(Revolver-Servo fehlt in der FluidNC-Config?).")

    def disconnect(self) -> dict:
        with self._lock:
            client, self.client = self.client, None
            self.link = None
        if self.jobs:
            self.jobs.abort_on_disconnect()
        if client:
            try:
                client.close()
            except Exception:  # noqa: BLE001
                log.exception("close failed")
        with self._lock:
            self.conn_status, self.transport, self.port = "disconnected", None, None
            self.host = self.protocol = None
            self.mapping, self.reference = None, None
        self._emit({"type": "trace", "data": {"clear": True}})
        self.log("info", "Getrennt.")
        return self.state()

    def shutdown(self) -> None:
        try:
            self.disconnect()
        except Exception:  # noqa: BLE001
            pass

    def _on_client_event(self, ev: Any) -> None:
        name = type(ev).__name__
        if name == "Traffic":
            self.log(ev.direction, str(ev.text))
        elif name == "Message":
            kind = str(getattr(ev, "kind", "")).upper()
            self.log("error" if kind == "ERR" else "info", str(ev.text))
        elif name == "Alarm":
            self.log("warn", f"ALARM:{ev.code} {ev.text}")
        elif name == "Banner":
            self.log("info", str(ev.text))
        elif name == "LinkEvent":
            if ev.state == "lost":
                self.conn_status, self.conn_error = "error", "Verbindung verloren"
                self.log("error", f"Verbindung zum Controller verloren ({getattr(ev, 'reason', '')}) - Not-Halt.")
                if self.reference:
                    self.reference["uncertain"] = True
                if self.jobs:
                    self.jobs.link_lost()
        elif name == "Status":
            self._on_status()

    def _on_status(self) -> None:
        self._pump_sim_trace()
        now = time.monotonic()
        if self.mapping is not None and now - self._last_ref_save > 1.0:
            self._last_ref_save = now
            self._save_reference()

    # -------------------------------------------------------------------- state
    def _require_conn(self) -> None:
        if self.client is None or self.conn_status != "connected":
            raise MachineError("Nicht verbunden.", "not_connected")

    def fw_xy(self) -> tuple[float, float] | None:
        if self.client is None:
            return None
        mpos = self.client.state.mpos
        return (float(mpos[0]), float(mpos[1])) if mpos and len(mpos) >= 2 else None

    def phys_xy(self) -> tuple[float, float] | None:
        fw = self.fw_xy()
        if fw is None or self.mapping is None:
            return None
        try:
            p = self.mapping.to_physical(fw)
            return float(p[0]), float(p[1])
        except KinematicsError:
            return None

    def outside_safe_rect(self) -> bool:
        ph = self.phys_xy()
        if ph is None:
            return False
        xmin, ymin, xmax, ymax = self.cfg.safe_rect()
        return not (xmin - 0.25 <= ph[0] <= xmax + 0.25 and ymin - 0.25 <= ph[1] <= ymax + 0.25)

    def axis(self, name: str) -> float | None:
        if self.client is None:
            return None
        mpos = self.client.state.mpos or ()
        idx = {"Z": 2, "A": 3}[name]
        return float(mpos[idx]) if len(mpos) > idx else None

    def pen_angle(self) -> float | None:
        z = self.axis(self.cfg.servos.pen.axis)
        return None if z is None else ServoModel(self.cfg.servos.pen).angle_for_axis(z)

    def revolver_angle(self) -> float | None:
        if not self.cfg.servos.revolver.enabled:
            return None
        a = self.axis(self.cfg.servos.revolver.axis)
        return None if a is None else ServoModel(self.cfg.servos.revolver).angle_for_axis(a)

    def pen_up(self) -> bool | None:
        s = pen_state_after(self.axis(self.cfg.servos.pen.axis), self.cfg)
        return {"up": True, "down": False}.get(s)

    def revolver_slot(self) -> int | None:
        ang = self.revolver_angle()
        if ang is None:
            return None
        for i, s in enumerate(self.cfg.servos.revolver.slots_deg):
            if abs(ang - s) <= PEN_TOL_DEG:
                return i + 1
        return None

    def machine_state(self) -> tuple[str, dict | None]:
        if self.client is None:
            return "disconnected", None
        st = self.client.state
        if st.link == "lost":
            return "disconnected", None
        name = (st.machine_state or "Idle").lower().split(":")[0]
        name = {"hold": "hold", "jog": "jog", "alarm": "alarm", "door": "door", "check": "check",
                "run": "run", "idle": "idle", "home": "run", "sleep": "idle"}.get(name, "idle")
        alarm = None
        if st.alarm:
            alarm = {"code": st.alarm[0], "text": st.alarm[1]}
        return name, alarm

    def state(self) -> dict:
        ms, alarm = self.machine_state()
        fw, ph = self.fw_xy(), self.phys_xy()
        pen_a, rev_a = self.pen_angle(), self.revolver_angle()
        pen, rev = ServoModel(self.cfg.servos.pen), ServoModel(self.cfg.servos.revolver)
        axes = {}
        for ax in ("Z", "A"):
            v = self.axis(ax)
            if v is not None:
                axes[ax] = round(v, 3)
        ref = self.reference
        return {
            "connection": {"status": self.conn_status, "transport": self.transport,
                           "port": self.port, "host": self.host, "protocol": self.protocol, "firmware": self.firmware_name, "error": self.conn_error},
            "machine": {"state": ms, "alarm": alarm,
                        "busy": bool(self.jobs and self.jobs.running) or self._cmd_lock.locked()},
            "position": {"firmware": list(fw) if fw else None,
                         "physical": [round(ph[0], 3), round(ph[1], 3)] if ph else None, "axes": axes},
            "reference": {"set": self.mapping is not None,
                          "physical": ref["physical"] if ref else None,
                          "firmware": ref["firmware"] if ref else None,
                          "boot_physical": list(self.cfg.firmware.boot_physical),
                          "restored": bool(ref and ref.get("restored")),
                          "uncertain": bool(ref and ref.get("uncertain"))},
            "pen": {"angle": None if pen_a is None else round(pen_a, 2), "up": self.pen_up(),
                    "known": self.pen_known},
            "revolver": {"angle": None if rev_a is None else round(rev_a, 2),
                         "slot": self.revolver_slot()},
            "limits": {"safe_rect": list(self.cfg.safe_rect()),
                       "pen": [round(pen.min_deg, 2), round(pen.max_deg, 2)],
                       "revolver": [round(rev.min_deg, 2), round(rev.max_deg, 2)]},
            "job": self.jobs.info() if self.jobs else None,
            "warnings": list(self.warnings),
        }

    # ---------------------------------------------------------------- reference
    def set_reference(self, x: float, y: float) -> dict:
        self._require_conn()
        if self.jobs and self.jobs.running:
            raise MachineError("Während eines Jobs nicht möglich.", "job_running")
        ms, _ = self.machine_state()
        if ms in ("run", "jog"):
            raise MachineError("Maschine bewegt sich - erst stoppen.", "moving")
        fw = self.fw_xy()
        if fw is None:
            raise MachineError("Keine Positionsmeldung vom Controller.", "no_status")
        b = self.cfg.board
        if not (-50 <= x <= b.width_mm + 50 and -50 <= y <= b.height_mm + 50):
            raise MachineError("Referenzposition liegt weit außerhalb des Boards.", "bad_reference", 400)
        try:
            self.mapping = Mapping.from_config(self.cfg, (x, y), fw)
        except KinematicsError as exc:
            raise MachineError(f"Referenz nicht möglich: {exc}", "bad_reference", 400) from exc
        bad = self.mapping.unreachable_points(self.cfg.safe_rect())
        if bad:
            self.mapping = None
            raise MachineError(
                f"Die Firmware glaubt, die Gondel stehe bei ({fw[0]:.0f}, {fw[1]:.0f}) mm, du gibst aber "
                f"({x:.0f}, {y:.0f}) mm an. So lassen sich {len(bad)} Punkte des Boards nicht anfahren. "
                f"Hänge die Gondel vor dem Einschalten dorthin, wo die Firmware sie vermutet "
                f"(Boot-Position der Config: {self.cfg.firmware.boot_physical[0]:.0f}, "
                f"{self.cfg.firmware.boot_physical[1]:.0f} mm), und starte das Board neu.",
                "reference_unreachable", 422)
        self.reference = {"physical": [x, y], "firmware": list(fw), "restored": False, "uncertain": False}
        self._save_reference()
        self.log("info", f"Referenz gesetzt: Stift bei ({x:.1f}, {y:.1f}) mm, Firmware ({fw[0]:.3f}, {fw[1]:.3f}).")
        return self.state()

    def _reference_file(self) -> Path:
        """Real boards (serial and WiFi, same hardware) share one reference file; a loopback
        host means the fake board of ``wbot sim-server`` and must never overwrite it."""
        if self.transport == "wifi" and (self.host or "").lower() in LOOPBACK_HOSTS:
            return FAKE_REFERENCE_FILE
        return REFERENCE_FILE

    def _save_reference(self) -> None:
        ph, fw = self.phys_xy(), self.fw_xy()
        if ph is None or fw is None or self.transport in (None, "sim"):
            return
        try:
            f = self._reference_file()
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps({"physical": ph, "firmware": fw, "t": time.time()}))
        except OSError:
            pass

    def _try_restore_reference(self) -> None:
        if self.transport in (None, "sim") or not self._reference_file().exists():
            return
        try:
            saved = json.loads(self._reference_file().read_text())
            fw = self.fw_xy()
            if fw and np.hypot(fw[0] - saved["firmware"][0], fw[1] - saved["firmware"][1]) <= FW_MATCH_MM:
                self.set_reference(*saved["physical"])
                self.reference["restored"] = True
                self._warn("Referenz aus der letzten Sitzung wiederhergestellt - bitte prüfen, ob die "
                           "Gondel wirklich dort hängt (nach Reset/Stromausfall ggf. neu referenzieren).")
        except Exception:  # noqa: BLE001
            log.exception("could not restore reference")

    def _need_reference(self) -> Mapping:
        if self.mapping is None:
            raise MachineError("Erst die Gondelposition bestätigen (Referenz setzen).", "no_reference")
        return self.mapping

    # ----------------------------------------------------------------- guards
    def _ready_for_motion(self, *, allow_busy_job: bool = False) -> None:
        self._require_conn()
        if self.jobs and self.jobs.running and not allow_busy_job:
            raise MachineError("Ein Job läuft - erst pausieren oder abbrechen.", "job_running")
        ms, alarm = self.machine_state()
        if ms == "alarm":
            raise MachineError("Controller im Alarm - erst entsperren.", "alarm")
        if ms == "hold":
            raise MachineError("Maschine pausiert (Hold) - fortsetzen oder abbrechen.", "hold")

    def _send_lines(self, lines: list[str], *, wait: bool = True, timeout: float = 120.0) -> None:
        """Validate, stream, wait for completion. The single gate to the hardware."""
        problems = validate_gcode(lines, self.cfg, self.mapping,
                                  z_axis=self.axis(self.cfg.servos.pen.axis),
                                  allow_unreferenced_xy=False, start_outside=self.outside_safe_rect())
        if problems:
            p = problems[0]
            self.log("error", f"G-Code abgelehnt: {p.message} ({p.line!r})")
            raise MachineError(f"Sicherheitsprüfung: {p.message}", "unsafe", 422)
        res = self.client.stream(lines, stop_on_error=True)
        if not getattr(res, "ok", True):
            raise MachineError(f"Controller meldet Fehler: {getattr(res, 'message', '') or getattr(res, 'status', 'unbekannt')}", "controller_error")
        if wait and not self.client.wait_idle(timeout=timeout):
            raise MachineError("Zeitüberschreitung beim Warten auf das Ende der Bewegung.", "timeout", 504)

    # ------------------------------------------------------------------ motion
    def _fmt_feed(self, feed: float | None, default: float) -> float:
        f = float(feed or default)
        if not 10 <= f <= max(self.cfg.firmware.max_rate_mm_min, 1.0) * 1.0001:
            raise MachineError(f"Vorschub {f:.0f} mm/min außerhalb 10..{self.cfg.firmware.max_rate_mm_min:.0f}.",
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
                f"Ziel ({x:.1f}, {y:.1f}) mm liegt außerhalb des erlaubten Bereichs "
                f"({xmin:.0f}..{xmax:.0f} x {ymin:.0f}..{ymax:.0f} mm).", "out_of_bounds", 422)

    def goto(self, x: float, y: float, feed: float | None = None, pen: str | None = "up") -> dict:
        with self._cmd():
            self._ready_for_motion()
            self._need_reference()
            self._check_target(x, y)
            cur = self.phys_xy()
            if cur is None:
                raise MachineError("Aktuelle Position unbekannt.", "no_position")
            if pen != "keep" and (self.pen_up() is not True or not self.pen_known):
                self._servo_move_locked("pen", self.cfg.servos.pen.up_deg)
            f = self._fmt_feed(feed, self.cfg.motion.travel_feed_mm_min)
            self._send_lines(self._move_lines(np.array([cur, (x, y)]), f))
        return {"ok": True}

    def jog(self, dx: float, dy: float, feed: float | None = None, pen: str | None = None) -> dict:
        with self._cmd():
            self._ready_for_motion()
            if abs(dx) > 500 or abs(dy) > 500:
                raise MachineError("Jog-Schritt zu groß (max. 500 mm).", "bad_step", 400)
            f = self._fmt_feed(feed, self.cfg.motion.jog_feed_mm_min)
            if self.mapping is None:
                raise MachineError("Ohne Referenz ist Jog gesperrt - erst die Gondelposition bestätigen.",
                                   "no_reference")
            cur = self.phys_xy()
            if cur is None:
                raise MachineError("Aktuelle Position unbekannt.", "no_position")
            tx, ty = cur[0] + dx, cur[1] + dy
            xmin, ymin, xmax, ymax = self.cfg.safe_rect()
            want = (tx, ty)
            tx, ty = min(max(tx, xmin), xmax), min(max(ty, ymin), ymax)   # stop at the edge
            if np.hypot(tx - cur[0], ty - cur[1]) < 1e-6:
                raise MachineError("Am Rand des erlaubten Bereichs.", "out_of_bounds", 422)
            # Pen position unknown after power-up/reset (Z sits at 0 = "down"): lift first, never scribble.
            if pen == "up" or (pen is None and not self.pen_known):
                self._servo_move_locked("pen", self.cfg.servos.pen.up_deg)
            self._send_lines(self._move_lines(np.array([cur, (tx, ty)]), f))
        clamped = abs(want[0] - tx) > 1e-6 or abs(want[1] - ty) > 1e-6
        out = {"ok": True, "target": [tx, ty], "clamped": clamped}
        if clamped:
            out["warning"] = f"Schritt am Rand des erlaubten Bereichs gekürzt (Ziel {tx:.1f} | {ty:.1f} mm)."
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
                raise MachineError("Revolver-Servo ist in der Config deaktiviert.", "no_revolver", 422)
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
                raise MachineError("state muss 'up' oder 'down' sein.", "bad_request", 400)
            angle = pen.up_deg if state == "up" else pen.down_deg
        with self._cmd():
            self._ready_for_motion()
            self._servo_move_locked("pen", float(angle))
        return self.state()

    def set_revolver(self, slot: int | None = None, angle: float | None = None) -> dict:
        slots = self.cfg.servos.revolver.slots_deg
        if angle is None:
            if slot is None or not 1 <= slot <= len(slots):
                raise MachineError(f"slot muss 1..{len(slots)} sein.", "bad_request", 400)
            angle = slots[slot - 1]
        with self._cmd():
            self._ready_for_motion()
            self._servo_move_locked("revolver", float(angle))
        return self.state()

    def set_servo_raw(self, servo: str, angle: float) -> dict:
        if servo not in ("pen", "revolver"):
            raise MachineError("servo muss 'pen' oder 'revolver' sein.", "bad_request", 400)
        with self._cmd():
            self._ready_for_motion()
            self._servo_move_locked(servo, float(angle))
        return self.state()

    # ------------------------------------------------------- control / e-stop
    def hold(self) -> dict:
        self._require_conn()
        self.client.feed_hold()
        if self.jobs:
            self.jobs.on_hold()
        return self.state()

    def resume(self) -> dict:
        self._require_conn()
        self.client.cycle_start()
        if self.jobs:
            self.jobs.on_resume()
        return self.state()

    def cancel(self) -> dict:
        self._require_conn()
        if self.jobs and self.jobs.running:
            self.jobs.cancel()
        else:
            self.client.feed_hold()
        return self.state()

    def estop(self) -> dict:
        """Immediate stop. Does not take the command lock: must always work."""
        if self.client is not None:
            self.client.emergency_stop()
        if self.jobs:
            self.jobs.on_estop()
        if self.reference:
            self.reference["uncertain"] = True
        self._warn("NOT-HALT ausgelöst - Position nach dem Stopp prüfen, ggf. neu referenzieren.")
        return self.state()

    def unlock(self) -> dict:
        self._require_conn()
        if not self.client.unlock():
            raise MachineError("Entsperren fehlgeschlagen - Controller bleibt im Alarm.", "unlock_failed")
        self.warnings = [w for w in self.warnings if "NOT-HALT" not in w]
        return self.state()

    def reset(self) -> dict:
        self._require_conn()
        self.client.soft_reset()
        return self.state()

    def send_raw(self, line: str) -> list[str]:
        self._require_conn()
        line = line.strip()
        if not line:
            raise MachineError("Leere Zeile.", "bad_request", 400)
        up = line.upper()
        if line.startswith("$") and not up.startswith(("$J=", "$X", "$H")):
            return self.client.query(line)        # $I, $G, $CD ... read-only queries / settings
        with self._cmd():
            self._ready_for_motion()
            problems = validate_gcode([line], self.cfg, self.mapping,
                                      z_axis=self.axis(self.cfg.servos.pen.axis),
                                      allow_unreferenced_xy=False)
            if problems:
                raise MachineError(f"Sicherheitsprüfung: {problems[0].message}", "unsafe", 422)
            rep = self.client.send(line, timeout=30.0)
            return [getattr(rep, "text", None) or ("ok" if getattr(rep, "ok", False) else "error")]

    # ------------------------------------------------------------------- config
    def config_json(self) -> dict:
        return json.loads(self.cfg.model_dump_json())

    def update_config(self, patch: dict) -> dict:
        if self.client is not None and (self.jobs and self.jobs.running):
            raise MachineError("Während eines Jobs nicht möglich.", "job_running")
        try:
            new = deep_update(self.cfg, patch)
        except Exception as exc:  # noqa: BLE001
            raise MachineError(f"Ungültige Konfiguration: {exc}", "bad_config", 422) from exc
        self.cfg = new
        if self.mapping is not None and self.reference:        # geometry may have changed
            self.mapping = Mapping.from_config(new, tuple(self.reference["physical"]),
                                               tuple(self.reference["firmware"]))
        if self.persist:
            try:
                save_config(new, self.config_path)
            except OSError as exc:
                self._warn(f"Konfiguration konnte nicht gespeichert werden: {exc}")
        return self.config_json()

    def firmware_config_text(self) -> str:
        from .fluidnc_config import generate_firmware_config
        return generate_firmware_config(self.cfg)

    # ---------------------------------------------------------------- simulator
    def _emulator(self):
        link = self.link
        return link if (self.transport == "sim" and hasattr(link, "trace")) else None

    def _pump_sim_trace(self) -> None:
        emu = self._emulator()
        if emu is None:
            return
        trace = emu.trace
        n = len(trace)
        if n < self._sim_trace_sent:
            self._sim_trace_sent = 0
        for seg in trace[self._sim_trace_sent:n]:
            self._emit({"type": "trace", "data": {"seg": [round(seg.x0, 3), round(seg.y0, 3),
                                                          round(seg.x1, 3), round(seg.y1, 3),
                                                          bool(seg.pen_down), seg.color_slot]}})
        self._sim_trace_sent = n

    def simulator_info(self) -> dict | None:
        emu = self._emulator()
        if emu is None:
            return None
        phys = [float(v) for v in emu.physical_position()]
        intended = self.phys_xy()
        err = None if intended is None else float(np.hypot(phys[0] - intended[0], phys[1] - intended[1]))
        info: dict = {"physical": phys, "intended": list(intended) if intended else None,
                      "firmware": [float(v) for v in emu.firmware_position()],
                      "error_mm": err, "perturb": dict(self.sim_opts.get("perturb") or {}),
                      "trace_segments": len(emu.trace),
                      "trace": [[round(g.x0, 3), round(g.y0, 3), round(g.x1, 3), round(g.y1, 3),
                                 bool(g.pen_down), g.color_slot] for g in emu.trace[-6000:]]}
        je = self.jobs.trace_error(emu.trace) if self.jobs else None
        if je:
            info["job_error"] = je
            info["error_max_mm"], info["error_mean_mm"] = je["max_mm"], je["mean_mm"]
        return info

    # ---------------------------------------------------- drawings and jobs
    def _jobs(self):
        if self.jobs is None:
            from .jobs import JobManager
            self.jobs = JobManager(self)
        return self.jobs

    def patterns(self) -> list[dict]:
        return self._jobs().patterns()

    def preview(self, body: dict) -> dict:
        return self._jobs().preview(body)

    def start_job(self, body: dict) -> dict:
        return self._jobs().start(body)

    def job_info(self) -> dict | None:
        return self.jobs.info() if self.jobs else None

    def import_svg(self, data: bytes, name: str) -> dict:
        return self._jobs().import_svg(data, name)

    @property
    def dump(self) -> str:
        return dump_config(self.cfg)
