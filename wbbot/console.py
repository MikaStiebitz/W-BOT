"""Interactive G-code console for hardware bring-up.

``wbbot serve`` is the wrong tool when you are standing at the machine with
one motor wired and a multimeter in the other hand: it refuses anything
outside the safe area, and the safe area assumes a working gondola on two
belts.  During commissioning you want the opposite — raw lines, immediate
answers, and no opinions.

    wbbot console --port COM5

Everything typed goes to the controller verbatim. Responses stream back as
they arrive. A few local shortcuts (prefixed ``:``) cover the things that are
awkward to type as realtime bytes.
"""

from __future__ import annotations

import asyncio
import sys
from typing import Sequence

from .config import MachineConfig
from .driver.fluidnc import (RT_FEED_HOLD, RT_JOG_CANCEL, RT_RESUME,
                             RT_SOFT_RESET, RT_STATUS, FluidNCDriver,
                             GrblAlarm, MachineStatus)
from .driver.simulator import FluidNCSimulator
from .driver.transport import SimulatorTransport, make_transport

__all__ = ["run_console", "HELP"]

HELP = """\
Commands are sent to the controller as typed. Local shortcuts:

  :?          one status report          :help    this text
  :hold       feed hold      (!)         :quit    leave
  :resume     cycle start    (~)
  :cancel     jog cancel     (0x85)
  :reset      soft reset     (Ctrl-X)
  :unlock     clear an alarm ($X)
  :watch      stream status until Enter

Useful during bring-up (commissioning config, no belts, no gondola):

  $J=G91 X10 F300     nudge the left motor 10 mm of belt
  $J=G91 X-10 F300    back again
  $J=G91 X80 F300     exactly one pulley revolution at 1/16 microstepping
  $J=G91 Y10 F300     the right motor, once it is wired
  $CD                 dump the running config
  $$                  dump the settings
"""


def _fmt_status(status: MachineStatus) -> str:
    return (f"[{status.state}] "
            f"X{status.x:9.3f}  Y{status.y:9.3f}  "
            f"Z{status.z:7.2f}  A{status.a:7.2f}  "
            f"F{status.feed:6.0f}")


async def run_console(cfg: MachineConfig) -> int:
    simulator = (FluidNCSimulator(cfg)
                 if cfg.connection.transport == "simulator" else None)
    transport = (SimulatorTransport(simulator) if simulator is not None
                 else make_transport(cfg))
    driver = FluidNCDriver(cfg, transport)

    # Print asynchronously as the controller talks, so an alarm shows up the
    # moment it happens rather than after the next command.
    driver.on_message = lambda line: print(f"  < {line}")
    driver.on_alarm = lambda alarm: print(f"  ! {alarm}")
    driver.on_disconnect = lambda reason: print(f"  ! connection lost: {reason}")

    print(f"connecting to {transport.description} ...")
    try:
        await driver.connect()
    except Exception as exc:
        print(f"could not connect: {exc}", file=sys.stderr)
        return 1

    status = driver.status
    print(f"connected. {_fmt_status(status)}")
    if status.is_alarm:
        print("  ! the controller is in ALARM — ':unlock' clears it")
    print("type ':help' for the shortcuts, ':quit' to leave\n")

    try:
        while True:
            try:
                line = await asyncio.to_thread(input, "> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            line = line.strip()
            if not line:
                continue

            if line.startswith(":"):
                command = line[1:].lower()
                if command in ("quit", "q", "exit"):
                    break
                if command in ("help", "h", ""):
                    print(HELP)
                    continue
                if command == "?":
                    await driver.send_realtime(RT_STATUS)
                    await asyncio.sleep(0.15)
                    print("  " + _fmt_status(driver.status))
                    continue
                if command == "watch":
                    await _watch(driver)
                    continue
                realtime = {"hold": RT_FEED_HOLD, "resume": RT_RESUME,
                            "cancel": RT_JOG_CANCEL, "reset": RT_SOFT_RESET}
                if command in realtime:
                    await driver.send_realtime(realtime[command])
                    print(f"  > {command}")
                    if command == "reset":
                        await asyncio.sleep(0.3)
                    continue
                if command == "unlock":
                    try:
                        await driver.unlock()
                        print("  > $X")
                    except Exception as exc:
                        print(f"  ! {exc}")
                    continue
                print(f"  ! unknown shortcut ':{command}' — ':help' lists them")
                continue

            try:
                await driver.send_line(line, timeout=120.0)
                print("  < ok")
            except GrblAlarm as exc:
                print(f"  ! {exc}")
            except asyncio.TimeoutError:
                print("  ! no answer within 120 s — is the machine still moving?")
            except Exception as exc:
                print(f"  ! {exc}")
    finally:
        try:
            await driver.disconnect()
        except Exception:
            pass
    print("disconnected")
    return 0


async def _watch(driver: FluidNCDriver) -> None:
    """Stream status until the user presses Enter."""
    stop = asyncio.Event()

    async def wait_for_enter() -> None:
        await asyncio.to_thread(input)
        stop.set()

    waiter = asyncio.create_task(wait_for_enter())
    print("  (press Enter to stop)")
    try:
        while not stop.is_set():
            await driver.send_realtime(RT_STATUS)
            await asyncio.sleep(0.2)
            print("\r  " + _fmt_status(driver.status), end="", flush=True)
    except Exception as exc:
        print(f"\n  ! {exc}")
    finally:
        waiter.cancel()
        try:
            await waiter
        except (asyncio.CancelledError, Exception):
            pass
        print()
