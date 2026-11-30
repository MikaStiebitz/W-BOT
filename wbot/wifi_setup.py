"""One-time WiFi setup of the FluidNC board: this module only PRINTS the console commands.

Nothing is sent to a board and no password is handled: the user types the commands once over the
serial console (COM3) and fills in the WLAN password themself. Setting names that could not be
verified for FluidNC v3.9.9 are marked ``UNVERIFIED``; the board can tell: ``$S`` /
``$Settings/List`` lists every setting that really exists in the running firmware.
"""
from __future__ import annotations

import re

_SSID_OK = re.compile(r"^[^\r\n]{1,32}$")
_HOST_OK = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9-]{0,30}[A-Za-z0-9])?$")


def wifi_commands(ssid: str, hostname: str = "wbot") -> str:
    """Text with the console commands (explanations in English, FluidNC commands verbatim)."""
    if not _SSID_OK.match(ssid or ""):
        raise ValueError("The SSID must be 1..32 characters long and must not contain a line break.")
    if not _HOST_OK.match(hostname or ""):
        raise ValueError("Hostname: only letters, digits and '-' (max. 32 characters, no dot).")
    return f"""\
# W-BOT: bring the board onto WiFi once  (OUTPUT only - nothing is sent)
#
# How: connect the board by USB cable, open the serial console (115200 baud, e.g. in the
# W-BOT console or a terminal program, line ending LF), and type the lines below ONE AT A TIME.
# YOU enter the password yourself - it is stored nowhere in the project.
# Lines marked '# UNVERIFIED' are not documented for FluidNC v3.9.9: first type `$S` and check
# whether the setting has that name (an alternative name is given next to it), then set it.

$S                                   # lists ALL real setting names (alternative: $Settings/List)
$Wifi/ListAPs                        # optional: shows the visible WiFi networks (the board must see a 2.4 GHz network)

$Sta/SSID={ssid}
$Sta/Password=<YOUR-WIFI-PASSWORD>   # fill in yourself!
$Sta/IPMode=DHCP                     # UNVERIFIED for v3.9.9 (wiki mirror of an older version: DHCP|Static)

$System/Hostname={hostname}          # UNVERIFIED, alternative depending on version: $Hostname={hostname}
$WiFi/Mode=STA                       # UNVERIFIED, alternative depending on version: $Radio/Mode=STA   (STA = join the home network)
                                     # check the values with: $WiFi/Mode=*  or  $Radio/Mode=*

$Telnet/Enable=On                    # UNVERIFIED (name documented, value On/Off not). Port 23 is the default ($Telnet/Port)
# WebSocket: in v3.x it runs on port 81 (source: community wiki, not confirmed for v3.9.9).
# A separate switch is not documented - search `$S` for 'WebSocket', e.g.:
#   $WebSocket/Enable=On             # UNVERIFIED, it may not exist (then it hangs off $Http/Enable)

# Then restart the board (reset button or power). At startup it reports in the log:
#   [MSG:INFO: Connected - IP is 192.168.x.y]     <- THAT is the IP address
#   [MSG:INFO: Telnet Started on port 23]
#   [MSG:INFO: Start mDNS with hostname:http://{hostname}.local/]
# IP without a restart: `$I` or `$Sta` (UNVERIFIED whether the IP is shown there - passwords are never displayed);
# otherwise look in the router's device list (name '{hostname}').
#
# Check from the PC (board and PC on the same WiFi):
#   python -m wbot probe --board-host {hostname}.local        # read only, moves nothing
#   python -m wbot serve --connect wifi --board-host {hostname}.local
# If the name does not resolve (mDNS/Bonjour missing on the PC), use the IP address from the log instead of {hostname}.local.
#
# SAFETY: FluidNC Telnet and WebSocket have NO authentication. Anyone on the same network can
# drive the board. Only use it on a trusted network, and switch Telnet off again if in doubt.
"""


# ---------------------------------------------------------------------------------------------
# Serial helpers: read the board's WiFi state ($I) and join it to a home network.
# ---------------------------------------------------------------------------------------------
import time
from dataclasses import dataclass
from pathlib import Path

_INFO_RE = re.compile(r"\[MSG:Mode=(?P<mode>[^:\]]+):SSID=(?P<ssid>[^:\]]*):(?:Status=[^:\]]*:)?IP=(?P<ip>[0-9.]+)")


@dataclass
class BoardWifi:
    mode: str          # "STA" (joined a network), "AP" (own hotspot, fallback), "No Wifi"
    ssid: str
    ip: str

    @property
    def on_network(self) -> bool:
        return self.mode.upper().startswith("STA") and self.ip not in ("", "0.0.0.0")


def parse_board_wifi(text: str) -> BoardWifi | None:
    """Parse the ``[MSG:Mode=STA:SSID=x:IP=192.168.178.50:MAC=..]`` line that ``$I`` prints."""
    m = _INFO_RE.search(text or "")
    return BoardWifi(m["mode"], m["ssid"], m["ip"]) if m else None


def _enc(value: str) -> str:
    """Percent-encode what FluidNC would swallow or misread in a console line.

    ``!`` ``?`` ``~`` (and Ctrl-X) are realtime commands: the board strips them from the stream and
    stalls (an SSID like 'FRITZ!Box' was silently lost). FluidNC decodes ``%xx`` in setting values."""
    return "".join(f"%{ord(c):02X}" if c in "!?~%" else c for c in value)


def _open(port: str, baud: int):
    import serial
    s = serial.Serial()
    s.port, s.baudrate, s.timeout = port, baud, 0.3
    s.dtr = s.rts = False                  # do not reset the board by opening the port
    s.open()
    return s


def _send(s, line: str, wait: float = 1.5) -> str:
    s.reset_input_buffer()
    s.write((line + "\n").encode())
    out, end = b"", time.time() + wait
    while time.time() < end:
        out += s.read(512)
        if out.rstrip().endswith(b"ok") or b"error:" in out:
            break
    return out.decode(errors="replace")


def read_board_wifi(port: str, baud: int = 115200) -> BoardWifi | None:
    """READ ONLY: ``$I`` over USB. The port must be free (no running ``wbot serve`` connection)."""
    s = _open(port, baud)
    try:
        return parse_board_wifi(_send(s, "$I"))
    finally:
        s.close()


def join_network(port: str, ssid: str, password: str, baud: int = 115200,
                 timeout_s: float = 40.0, log=print) -> BoardWifi | None:
    """Store SSID + password in the board, restart it and wait until it reports an IP in STA mode.

    The password is only written to the serial port: never logged, never stored in the project.
    Returns the final state (``on_network`` tells whether joining worked)."""
    if not _SSID_OK.match(ssid or ""):
        raise ValueError("The SSID must be 1..32 characters long and must not contain a line break.")
    if not 8 <= len(password or "") <= 64 or "\n" in password or "\r" in password:
        raise ValueError("WPA password: 8..64 characters, no line break.")
    s = _open(port, baud)
    try:
        for cmd in (f"$Sta/SSID={_enc(ssid)}", f"$Sta/Password={_enc(password)}", "$Sta/IPMode=DHCP", "$WiFi/Mode=STA>AP"):
            reply = _send(s, cmd)
            if "error" in reply.lower() or "ok" not in reply:
                raise RuntimeError(f"The board did not accept {cmd.split('=')[0]} (reply: {reply.strip() or 'none'}).")
        if _enc(ssid) not in _send(s, "$Sta/SSID"):
            raise RuntimeError("The board did not store the SSID (read-back differs).")
        log("Settings saved, restarting the board ($Bye) ...")
        s.write(b"$Bye\n")
        time.sleep(1.0)
    finally:
        s.close()
    end, last = time.time() + timeout_s, None
    time.sleep(4.0)
    while time.time() < end:
        try:
            s = _open(port, baud)
        except Exception:
            time.sleep(1.0)
            continue
        try:
            last = parse_board_wifi(_send(s, "$I")) or last
        finally:
            s.close()
        if last and last.on_network:
            return last
        time.sleep(2.0)
    return last


def save_last_ip(config_path: str | Path, ip: str) -> bool:
    """Set ``connection.wifi.last_ip`` in the yaml with a targeted text edit (comments stay)."""
    p = Path(config_path)
    text = p.read_text(encoding="utf-8")
    block = re.search(r"^  wifi:[ \t]*\n((?:    .*\n)+)", text, re.M)
    if not block:
        return False
    body = block.group(1)
    if re.search(r"^    last_ip:", body, re.M):
        new = re.sub(r"^(    last_ip:).*$", rf"\g<1> {ip}", body, flags=re.M)
    else:
        new = re.sub(r"^(    host:.*\n)", rf"\g<1>    last_ip: {ip}\n", body, count=1, flags=re.M)
        if new == body:
            return False
    p.write_text(text[:block.start(1)] + new + text[block.end(1):], encoding="utf-8")
    return True
