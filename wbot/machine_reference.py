"""Reference handling (physical <-> firmware pairing) for :class:`wbot.machine.Machine`."""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path

import numpy as np

from .errors import MachineError
from .kinematics import KinematicsError, Mapping

log = logging.getLogger(__name__)

def _m():
    """The machine module owns the paths/constants (tests patch them there)."""
    from . import machine
    return machine


class ReferenceMixin:
    # ---------------------------------------------------------------- reference
    def set_reference(self, x: float, y: float) -> dict:
        self._require_conn()
        if self.jobs and self.jobs.running:
            raise MachineError("Not possible while a job is running.", "job_running")
        ms, _ = self.machine_state()
        if ms in ("run", "jog"):
            raise MachineError("The machine is moving - stop it first.", "moving")
        fw = self.fw_xy()
        if fw is None:
            raise MachineError("No position report from the controller.", "no_status")
        b = self.cfg.board
        if not (-50 <= x <= b.width_mm + 50 and -50 <= y <= b.height_mm + 50):
            raise MachineError("The reference position is far outside the board.", "bad_reference", 400)
        try:
            self.mapping = Mapping.from_config(self.cfg, (x, y), fw)
        except KinematicsError as exc:
            raise MachineError(f"Reference not possible: {exc}", "bad_reference", 400) from exc
        bad = self.mapping.unreachable_points(self.cfg.safe_rect())
        if bad:
            self.mapping = None
            boot = self.cfg.firmware.boot_physical
            if abs(x - (fw[0] + boot[0])) < 1.0 and abs(y - (fw[1] + boot[1])) < 1.0:
                # the position agrees with what the firmware reports: the geometry or the drawing area is the problem
                msg = (f"With the configured motor positions, {len(bad)} points of the drawing area cannot be reached "
                       f"from ({x:.0f}, {y:.0f}) mm. Check the motor positions (Setup) or shrink the drawing area (More, Settings).")
            elif abs(fw[0] - self.cfg.firmware.boot_position[0]) > 5.0 or abs(fw[1] - self.cfg.firmware.boot_position[1]) > 5.0:
                msg = (f"The board's step count no longer fits ({x:.0f}, {y:.0f}) mm: since power-up it counted a move of "
                       f"({fw[0]:.0f}, {fw[1]:.0f}) mm, probably steps were lost when the gondola could not follow. "
                       f"{len(bad)} points of the drawing area could not be reached. Use 'Write position to the board' with where "
                       f"the gondola really hangs: the board then restarts with that as its start.")
            else:
                msg = (f"The board's stored geometry assumes the gondola at power-up is at ({boot[0]:.0f}, {boot[1]:.0f}) mm, "
                       f"but you say it hangs at ({x:.0f}, {y:.0f}) mm, so {len(bad)} points of the board could not be reached. "
                       f"Use 'Write position to the board': it stores this position in the board's config and restarts it "
                       f"(or hang the gondola at {boot[0]:.0f}, {boot[1]:.0f} mm and restart the board).")
            raise MachineError(msg, "reference_unreachable", 422)
        self.reference = {"physical": [x, y], "firmware": list(fw), "restored": False, "uncertain": False}
        self._save_reference()
        self.log("info", f"Reference set: pen at ({x:.1f}, {y:.1f}) mm, firmware ({fw[0]:.3f}, {fw[1]:.3f}).")
        return self.state()

    def shift_reference(self, x: float, y: float) -> bool:
        """The pen really is at (x, y) right now (camera): re-pair it with the firmware position.

        For the live correction between parts of a running job, so no job/moving checks. Keeps the
        old reference and returns False if the new one would leave part of the drawing area out of reach."""
        fw = self.fw_xy()
        if fw is None or self.mapping is None:
            return False
        try:
            mp = Mapping.from_config(self.cfg, (x, y), fw)
        except KinematicsError:
            return False
        if mp.unreachable_points(self.cfg.safe_rect()):
            return False
        self.mapping = mp
        self.reference = {"physical": [x, y], "firmware": list(fw), "restored": False, "uncertain": False}
        self._save_reference()
        return True

    def rebase_firmware(self, x: float, y: float) -> dict:
        """Make (x, y) the board's power-up position: regenerate its config.yaml with this boot point,
        upload it over USB, restart the board, reconnect and set the reference.

        FluidNC cannot be told a new position at run time, so this is the way to say "the gondola
        hangs here" without re-hanging it. Moves no motor (the servos may twitch while the board boots)."""
        self._require_conn()
        if self.transport in (None, "sim"):
            raise MachineError("This writes the board's config - connect the real board first.", "bad_transport", 400)
        if self.jobs and self.jobs.running:
            raise MachineError("Not possible while a job is running.", "job_running")
        ms, _ = self.machine_state()
        if ms in ("run", "jog"):
            raise MachineError("The machine is moving - stop it first.", "moving")
        b = self.cfg.board
        if not (-50 <= x <= b.width_mm + 50 and -50 <= y <= b.height_mm + 50):
            raise MachineError("The position is far outside the board.", "bad_reference", 400)
        s = self.cfg.connection.serial
        usb_port = self.port or s.port                 # the port in use, so flashing and reconnecting agree
        if self.transport == "serial" and not usb_port:
            raise MachineError("No USB port is configured (connection.serial.port).", "no_port", 400)
        from .config import deep_update
        from .firmware_flash import flash_config, flash_config_http
        from .fluidnc_config import generate_firmware_config
        from .fluidnc.link import LinkError
        from .xmodem_upload import XmodemError
        try:
            new = deep_update(self.cfg, {"firmware": {"boot_physical": [float(x), float(y)],
                                                      "anchor_left": None, "anchor_right": None}})
            text = generate_firmware_config(new)
        except Exception as exc:  # noqa: BLE001
            raise MachineError(f"The board config could not be generated: {exc}", "bad_config", 422) from exc
        prev = (self.transport, self.port, self.host, self.protocol)
        via = f"WiFi ({prev[2]})" if prev[0] == "wifi" else usb_port
        self.log("info", f"Writing the gondola position ({x:.0f}, {y:.0f}) mm into the board config over {via} ...")
        self.disconnect()
        stamp = time.strftime("%Y%m%d-%H%M%S")
        backup = _m().STATE_DIR / f"board-config-before-{stamp}.yaml"
        try:
            if prev[0] == "wifi":
                flash_config_http(prev[2], text, backup_to=backup)
            else:
                flash_config(usb_port, s.baudrate, text, backup_to=backup)
        except (XmodemError, LinkError, OSError) as exc:
            raise MachineError(f"Writing the config failed: {exc}. The old config is still on the board unless it "
                               f"reports otherwise - check with 'Check board config' and retry.", "flash_failed", 502) from exc
        self._commit_config(new)
        try:
            (_m().STATE_DIR / "board-config-last-upload.yaml").write_text(text, encoding="utf-8")
        except OSError:
            pass
        transport, port, host, protocol = prev
        last: Exception | None = None
        for _ in range(12):                       # the board needs ~10 s (more on WiFi) to be back
            time.sleep(4.0)
            try:
                if transport == "wifi":
                    self.connect("wifi", None, host=host, protocol=protocol)
                else:
                    self.connect("serial", port)
                last = None
                break
            except MachineError as exc:
                last = exc
        if last is not None:
            raise MachineError(f"The config was written, but reconnecting failed: {last}. Connect again and set the position.",
                               "reconnect_failed", 502) from last
        return self.set_reference(x, y)

    def _reference_file(self) -> Path:
        """Real boards (serial and WiFi, same hardware) share one reference file; a loopback
        host means the fake board of ``wbot sim-server`` and must never overwrite it."""
        if self.transport == "wifi" and (self.host or "").lower() in _m().LOOPBACK_HOSTS:
            return _m().FAKE_REFERENCE_FILE
        return _m().REFERENCE_FILE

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
            if fw and np.hypot(fw[0] - saved["firmware"][0], fw[1] - saved["firmware"][1]) <= _m().FW_MATCH_MM:
                self.set_reference(*saved["physical"])
                self.reference["restored"] = True
                self._warn("Reference restored from the last session - please check that the "
                           "gondola really hangs there (re-reference after a reset/power loss if necessary).")
        except Exception:  # noqa: BLE001
            log.exception("could not restore reference")

    def _need_reference(self) -> Mapping:
        if self.mapping is None:
            raise MachineError("Confirm the gondola position first (set the reference).", "no_reference")
        return self.mapping
