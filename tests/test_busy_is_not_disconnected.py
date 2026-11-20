"""A controller busy with a long move is not a disconnected one."""

from __future__ import annotations

import pytest

from wbbot.driver.machine import Machine
from wbbot.driver.transport import ConnectionLost, SimulatorTransport


@pytest.fixture
def machine(cfg, simulator) -> Machine:
    return Machine(cfg, transport=SimulatorTransport(simulator),
                   simulator=simulator)


async def test_a_failed_status_poll_does_not_drop_the_link(machine):
    """Writes block while the controller's buffers are full, and a metre-long
    move keeps them full for twenty seconds. Killing the connection over a
    poll that could not go out turned a busy machine into a dead one."""
    await machine.connect()
    try:
        drops: list[str] = []
        machine.transport.set_disconnect_handler(drops.append)

        async def refuse(data, *, fatal=True):
            if not fatal:
                return          # what the transport now does
            raise ConnectionLost("serial write failed: Write timeout")

        machine.transport.send_bytes = refuse
        await machine.driver.poll_status()      # must not raise
        assert drops == [], "a dropped poll was reported as a lost link"
    finally:
        machine.transport.set_disconnect_handler(None)
        await machine.disconnect()


async def test_a_failed_command_still_drops_the_link(machine):
    """Tolerance is for polls only. A command that cannot be written means the
    machine is not being controlled, and that must surface."""
    await machine.connect()
    try:
        async def refuse(data, *, fatal=True):
            raise ConnectionLost("serial write failed: Write timeout")

        machine.transport.send_bytes = refuse
        with pytest.raises(ConnectionLost):
            await machine.driver.send_realtime(b"!")
    finally:
        await machine.disconnect()


def test_the_transports_agree_on_the_signature():
    """All four implement the same call, or a poll crashes on one of them."""
    import inspect
    from wbbot.driver.transport import (SerialTransport, SimulatorTransport,
                                        Transport, WebSocketTransport)
    for cls in (Transport, SerialTransport, WebSocketTransport,
                SimulatorTransport):
        params = inspect.signature(cls.send_bytes).parameters
        assert "fatal" in params, f"{cls.__name__} cannot take a tolerant write"
