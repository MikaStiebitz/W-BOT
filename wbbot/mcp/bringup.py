"""Hardware bring-up operations, exposed as MCP tools.

Everything here was done by hand, through one-off scripts, while getting this
machine running for the first time — and every one of those scripts had to
fight for the serial port with whatever else was connected. Owning them as
tools means the model can diagnose a controller without the port changing
hands, and means the lessons are encoded rather than re-learned:

* a config upload does **not** take effect until the controller reboots, so
  :func:`upload_config` reboots and returns the boot log as proof;
* the boot log is the only place a rejected key shows up — a status report
  looks perfectly healthy on a machine running the wrong kinematics;
* a continuous-rotation servo must never be given an axis position, so its
  moves go through timed bursts.
"""

from __future__ import annotations

import asyncio
import contextlib
import time
from typing import Sequence

from ..driver.fluidnc import RT_SOFT_RESET, FluidNCDriver

__all__ = [
    "capture_messages",
    "list_serial_ports",
    "reset_and_read_boot_log",
    "summarise_boot_log",
    "upload_file_xmodem",
]


@contextlib.asynccontextmanager
async def capture_messages(driver: FluidNCDriver):
    """Collect every controller message emitted inside the block.

    The driver reports messages through a single callback, so capturing means
    borrowing it and putting the original back afterwards — including when the
    block raises, or a fault would silence the UI for the rest of the session.
    """
    collected: list[str] = []
    previous = driver.on_message

    def sink(line: str) -> None:
        collected.append(line)
        if previous is not None:
            try:
                previous(line)
            except Exception:       # pragma: no cover - never break capture
                pass

    driver.on_message = sink
    try:
        yield collected
    finally:
        driver.on_message = previous


def list_serial_ports() -> list[dict]:
    """Every serial port the host can see, with enough detail to pick one."""
    try:
        from serial.tools import list_ports
    except ImportError:                                  # pragma: no cover
        return []
    out = []
    for port in list_ports.comports():
        out.append({
            "device": port.device,
            "description": port.description,
            "hwid": port.hwid,
            "manufacturer": port.manufacturer,
            # The MKS DLC32 uses a CH340. Worth flagging, because the board is
            # powered from the 24 V rail rather than USB: with the supply off
            # no port appears at all, which reads as a broken cable.
            "looks_like_dlc32": "1a86" in (port.hwid or "").lower(),
        })
    return out


def summarise_boot_log(lines: Sequence[str]) -> dict:
    """Pull the load-bearing facts out of a FluidNC boot log.

    These are exactly the lines that distinguish "the config loaded" from "the
    controller quietly fell back to something else", which no status report
    will ever tell you.
    """
    errors = [l for l in lines if "ERR" in l]
    info: dict = {
        "firmware": None,
        "config_file": None,
        "kinematics": None,
        "axis_count": None,
        "axes": [],
        "servos": [],
        "stepping": None,
        "i2so": None,
        "errors": errors,
        "config_valid": not errors,
    }
    for line in lines:
        if "FluidNC v" in line and info["firmware"] is None:
            info["firmware"] = line.split("INFO:")[-1].strip()
        elif "Configuration file:" in line:
            info["config_file"] = line.split("Configuration file:")[-1].strip(" ]")
        elif "Kinematic system:" in line:
            info["kinematics"] = line.split("Kinematic system:")[-1].strip(" ]")
        elif "Axis count" in line:
            with contextlib.suppress(ValueError, IndexError):
                info["axis_count"] = int(line.split("Axis count")[-1].strip(" ]"))
        elif line.strip().startswith("[MSG:INFO: Axis "):
            info["axes"].append(line.split("INFO:")[-1].strip(" ]"))
        elif "rc_servo" in line:
            info["servos"].append(line.split("INFO:")[-1].strip(" ]"))
        elif "Stepping:" in line:
            info["stepping"] = line.split("INFO:")[-1].strip(" ]")
        elif "I2SO BCK" in line:
            info["i2so"] = line.split("INFO:")[-1].strip(" ]")
    return info


async def reset_and_read_boot_log(driver: FluidNCDriver,
                                  settle_s: float = 6.0) -> dict:
    """Reboot the controller and return everything it says on the way up.

    This is the only proof that a configuration is actually in effect. A
    freshly uploaded ``config.yaml`` sits on the filesystem doing nothing until
    the next reset, and a config with a rejected key still leaves a machine
    that answers every command — with the wrong kinematics.
    """
    async with capture_messages(driver) as lines:
        await driver.send_realtime(RT_SOFT_RESET)
        deadline = time.monotonic() + settle_s
        while time.monotonic() < deadline:
            await asyncio.sleep(0.2)
        # Give the driver a moment to resynchronise before anyone else speaks.
        await driver.wait_until_responsive(timeout=5.0)
    return {"lines": list(lines), "summary": summarise_boot_log(lines)}


async def upload_file_xmodem(driver: FluidNCDriver, content: str,
                             destination: str = "config.yaml",
                             timeout: float = 60.0) -> dict:
    """Send a file to the controller's local filesystem over XMODEM.

    FluidNC switches to XMODEM on ``$Xmodem/Receive=<name>`` and then speaks
    the protocol on the same wire, so the driver's line handling has to be out
    of the way for the duration.
    """
    try:
        from xmodem import XMODEM
    except ImportError as exc:                           # pragma: no cover
        raise RuntimeError("the 'xmodem' package is required to upload "
                           "files to the controller") from exc

    transport = driver.transport
    serial_port = getattr(transport, "_serial", None)
    if serial_port is None:
        raise RuntimeError(
            "uploading needs a direct serial connection; this transport is "
            f"{transport.description}")

    payload = content.encode("utf-8")

    def blocking_upload() -> bool:
        def getc(size, _timeout=1):
            serial_port.timeout = 1
            return serial_port.read(size) or None

        def putc(data, _timeout=1):
            return serial_port.write(data) or None

        import io
        return bool(XMODEM(getc, putc).send(io.BytesIO(payload), retry=16))

    # Stop the reader task competing for the bytes: XMODEM is a byte protocol
    # and the line reader would eat its packets.
    await transport.close()
    try:
        import serial as pyserial
        port = pyserial.Serial(transport.port, transport.baudrate, timeout=0.5,
                               dsrdtr=False, rtscts=False)
        await asyncio.sleep(2.5)          # opening resets the ESP32
        port.reset_input_buffer()
        port.write(f"$Xmodem/Receive={destination}\n".encode())
        port.flush()
        await asyncio.sleep(0.5)
        while port.readline():
            pass
        serial_port = port
        ok = await asyncio.wait_for(asyncio.to_thread(blocking_upload), timeout)
        await asyncio.sleep(0.5)
        replies = []
        while True:
            line = port.readline().decode("utf-8", "replace").strip()
            if not line:
                break
            replies.append(line)
        port.close()
    finally:
        await transport.open()

    return {"ok": ok, "bytes": len(payload), "destination": destination,
            "controller_said": replies if ok else []}
