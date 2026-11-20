"""An e-stop that never left the host must not look like a successful one.

Observed on real hardware: the serial handle timed out while the board itself
was fine and still driving a servo. The stop logged a warning, set the state to
ESTOP, and the UI reported "stopped" — while the machine kept going.
"""

from __future__ import annotations

import pytest

from wbbot.driver.machine import Machine, MachineState
from wbbot.driver.transport import ConnectionLost, SimulatorTransport


@pytest.fixture
def machine(cfg, simulator) -> Machine:
    return Machine(cfg, transport=SimulatorTransport(simulator),
                   simulator=simulator)


async def test_a_reachable_estop_reports_no_error(machine):
    await machine.connect()
    try:
        await machine.emergency_stop()
        assert machine.state is MachineState.ESTOP
        assert machine.last_error is None
    finally:
        await machine.disconnect()


async def test_an_unreachable_estop_says_so_and_names_the_remedy(machine):
    await machine.connect()
    try:
        calls = {"stop": 0, "connect": 0}

        async def dead(*_args, **_kwargs):
            calls["stop"] += 1
            raise ConnectionLost("serial write failed: Write timeout")

        async def dead_connect(*_args, **_kwargs):
            calls["connect"] += 1
            raise ConnectionLost("cannot open serial port")

        machine.driver.feed_hold = dead
        machine.driver.soft_reset = dead
        machine.driver.connect = dead_connect
        # A genuinely dead link: only then is reopening it worth the reset it
        # costs on this board.
        machine.transport._connected = False

        await machine.emergency_stop()

        assert machine.state is MachineState.ESTOP
        assert machine.last_error == Machine.ESTOP_UNREACHABLE
        assert "Cut the power" in machine.last_error
        # It must have tried to reopen the link rather than giving up: a dead
        # link is the situation an e-stop exists for.
        assert calls["connect"] == 1
    finally:
        await machine.disconnect()


async def test_the_estop_retries_after_reopening_the_link(machine):
    """A link that comes back must carry the stop, not just be reconnected."""
    await machine.connect()
    try:
        attempts = {"n": 0}
        original = machine.driver.feed_hold

        async def flaky(*args, **kwargs):
            attempts["n"] += 1
            if attempts["n"] == 1:
                raise ConnectionLost("serial write failed: Write timeout")
            return await original(*args, **kwargs)

        machine.driver.feed_hold = flaky
        machine.transport._connected = False      # the link really is down

        await machine.emergency_stop()

        assert attempts["n"] >= 2, "the stop was not retried after reconnecting"
        assert machine.last_error is None, "the retry succeeded, so no warning"
    finally:
        await machine.disconnect()


async def test_a_healthy_link_is_not_reopened_by_the_stop(machine):
    """Reopening a working port is not free.

    On this board the modem control lines drive the ESP32's reset circuit, so
    every open resets the controller -- and repeating it cycled the USB serial
    chip into a state Windows reported as "not functioning", after which no
    open succeeded at all.
    """
    await machine.connect()
    try:
        opened = {"n": 0}
        original = machine.driver.connect

        async def counted(*args, **kwargs):
            opened["n"] += 1
            return await original(*args, **kwargs)

        async def refuse(*_args, **_kwargs):
            raise ConnectionLost("write failed but the link is up")

        machine.driver.connect = counted
        machine.driver.feed_hold = refuse
        machine.driver.soft_reset = refuse

        assert machine.transport.connected
        await machine.emergency_stop()
        assert opened["n"] == 0, "reopened a link that was still up"
    finally:
        await machine.disconnect()
