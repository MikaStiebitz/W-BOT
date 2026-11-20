"""Command line: ``python -m wbot serve [--sim | --port COM3]``."""
from __future__ import annotations

import argparse
import logging
import sys

from .config import load_config


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="wbot", description="W-BOT Wandplotter")
    ap.add_argument("--config", help="Pfad zur wbot.yaml")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("serve", help="Web-Oberflaeche und API starten")
    s.add_argument("--host", default=None)
    s.add_argument("--http-port", type=int, default=None, help="HTTP-Port (Standard 8000)")
    s.add_argument("--connect", choices=["sim", "serial"], help="sofort verbinden")
    s.add_argument("--port", help="COM-Port fuer --connect serial (nie ohne Absicht COM3 oeffnen!)")
    s.add_argument("-v", "--verbose", action="store_true")

    pr = sub.add_parser("probe", help="NUR LESEN: Controller abfragen (Version, Status, Achsen, $CD-Abgleich), keine Bewegung")
    pr.add_argument("--port", required=True, help="COM-Port, z. B. COM3 (muss frei sein!)")
    sub.add_parser("ports", help="serielle Ports auflisten")
    sub.add_parser("firmware-config", help="FluidNC-config.yaml erzeugen und ausgeben")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if getattr(args, "verbose", False) else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    cfg = load_config(args.config)

    if args.cmd == "ports":
        from .fluidnc.serial_link import list_ports
        for p in list_ports():
            print(f"{p['device']}\t{p.get('description', '')}")
        return 0
    if args.cmd == "probe":
        return _probe(cfg, args.port)
    if args.cmd == "firmware-config":
        from .fluidnc_config import generate_firmware_config
        sys.stdout.write(generate_firmware_config(cfg))
        return 0

    import uvicorn
    from .api.app import create_app
    from .machine import Machine
    machine = Machine(cfg, config_path=args.config, persist=True)
    app = create_app(machine)
    if args.connect:
        import threading
        threading.Timer(1.0, lambda: machine.connect(args.connect, args.port)).start()
    host = args.host or cfg.api.host
    port = args.http_port or cfg.api.port
    print(f"W-BOT laeuft auf http://{host}:{port}/  (Simulator ist Standard - echte Hardware nur mit --connect serial --port COMx)")
    uvicorn.run(app, host=host, port=port, log_level="warning")
    return 0


def _probe(cfg, port: str) -> int:
    """Read-only smoke test of the real controller. Sends only $I, $CD and realtime '?'."""
    from .fluidnc.client import FluidNCClient
    from .fluidnc.serial_link import SerialLink
    from .fluidnc_config import has_errors, verify_dump
    client = FluidNCClient(SerialLink(port, cfg.connection.serial.baudrate), status_hz=2.0)
    info = client.connect(timeout=8.0)
    print(f"Firmware : {info.firmware}")
    print(f"Banner   : {info.banner}")
    print(f"Zustand  : {info.machine_state}")
    print(f"Position : {info.mpos}  ({len(info.mpos or ())} Achsen)")
    for ln in client.query("$I", timeout=5.0):
        print("  $I>", ln)
    dump = "\n".join(client.query("$CD", timeout=10.0))
    issues = verify_dump(cfg, dump)
    for i in issues:
        print(f"[{i.severity}] {i.key}: {i.message_de}")
    print("Config-Abgleich:", "FEHLER" if has_errors(issues) else "ok")
    client.close()
    return 1 if has_errors(issues) else 0


if __name__ == "__main__":
    raise SystemExit(main())
