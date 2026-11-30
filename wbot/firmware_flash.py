"""Write a new ``config.yaml`` into the board over WiFi (FluidNC web server) or USB (XMODEM) and restart it.

Used when the gondola hangs somewhere other than where the board's config assumes (its origin):
FluidNC cannot be told a new position at run time (G92 only shifts work coordinates, the belt
lengths stay), so the config is regenerated with that point as ``boot_physical`` and uploaded.
Nothing here moves a motor; the pen/revolver servos may twitch once while the board boots.
"""
from __future__ import annotations

import logging
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from .fluidnc.link import LinkError
from .fluidnc.serial_link import SerialLink
from .xmodem_upload import XmodemError, upload_config

log = logging.getLogger(__name__)
BOOT_WAIT_S = 7.0          # opening the port resets the ESP32; XMODEM only starts once FluidNC runs


def _read_for(link, seconds: float) -> str:
    end, out = time.monotonic() + seconds, b""
    while time.monotonic() < end:
        out += link.read(0.1)
    return out.decode("utf-8", errors="replace")


def backup_current(link, dest: Path) -> bool:
    """Best effort: save what the board has now (``$LocalFS/Show``) before it is overwritten."""
    try:
        _read_for(link, 0.3)
        link.write(b"$LocalFS/Show=/config.yaml\n")
        text = _read_for(link, 4.0)
        if "axes:" not in text:
            return False
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text, encoding="utf-8")
        return True
    except (OSError, LinkError):
        return False


def flash_config(port: str, baudrate: int, text: str, backup_to: Path | None = None) -> str:
    """Upload ``text`` as config.yaml over ``port`` and restart the board. Returns the board's reply.

    The port must be free (disconnect the machine first). Raises :class:`XmodemError` / :class:`LinkError`."""
    link = SerialLink(port, baudrate)
    link.open()
    try:
        time.sleep(BOOT_WAIT_S)
        if backup_to is not None and backup_current(link, backup_to):
            log.info("previous board config saved to %s", backup_to)
        reply = upload_config(link, text, filename="config.yaml")
        if "error" in reply.lower():
            raise XmodemError(f"The board reported an error after the upload: {reply.strip()}")
        link.write(b"$Bye\n")
        time.sleep(1.0)
        return reply
    finally:
        link.close()


# ---------------------------------------------------------------- WiFi (HTTP, port 80)
CRLF = b"\r\n"


def _http_get(host: str, path: str, timeout: float = 10.0) -> bytes:
    with urllib.request.urlopen(f"http://{host}{path}", timeout=timeout) as r:
        return r.read()


def _multipart(boundary: str, fields: list[tuple[str, str]], file_field: str, file_name: str, data: bytes) -> bytes:
    out = b""
    for name, value in fields:
        out += (f"--{boundary}".encode() + CRLF + f'Content-Disposition: form-data; name="{name}"'.encode()
                + CRLF + CRLF + value.encode() + CRLF)
    out += (f"--{boundary}".encode() + CRLF
            + f'Content-Disposition: form-data; name="{file_field}"; filename="{file_name}"'.encode() + CRLF
            + b"Content-Type: application/octet-stream" + CRLF + CRLF + data + CRLF)
    return out + f"--{boundary}--".encode() + CRLF


def _http_upload(host: str, name: str, data: bytes, timeout: float = 30.0) -> None:
    """Same request the FluidNC WebUI sends for 'upload file' (POST /files, multipart)."""
    boundary = "----wbot" + uuid.uuid4().hex
    body = _multipart(boundary, [("path", "/"), (f"/{name}S", str(len(data)))], "myfile[]", f"/{name}", data)
    req = urllib.request.Request(f"http://{host}/files", data=body, method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        r.read()


def _norm(b: bytes) -> bytes:
    return b.replace(b"\r\n", b"\n").strip()


def flash_config_http(host: str, text: str, backup_to: Path | None = None) -> str:
    """Upload ``text`` as config.yaml over WiFi (HTTP), check it by reading it back, restart the board.

    Needs no USB cable. If the new config were broken the web server still comes up (WiFi settings are
    not in config.yaml), so the file can simply be uploaded again."""
    host = host.strip()
    data = text.encode("utf-8")
    try:
        if backup_to is not None:
            try:
                old = _http_get(host, "/config.yaml")
                backup_to.parent.mkdir(parents=True, exist_ok=True)
                backup_to.write_bytes(old)
                log.info("previous board config saved to %s", backup_to)
            except (OSError, urllib.error.URLError):
                pass
        _http_upload(host, "config.yaml", data)
        back = _http_get(host, "/config.yaml")
    except (OSError, urllib.error.URLError) as exc:
        raise LinkError(f"upload over WiFi to {host} failed: {exc}") from exc
    if _norm(back) != _norm(data):
        raise LinkError("the board's config.yaml differs from the uploaded one after the upload (not restarting)")
    try:
        _http_get(host, "/command?plain=" + urllib.parse.quote("$Bye"), timeout=5.0)
    except (OSError, urllib.error.URLError):
        pass                                   # the board drops the connection while it restarts
    return "ok"
