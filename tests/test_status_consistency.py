"""The status display must never call a dead link ready."""

from __future__ import annotations

import pytest

from wbbot.driver.machine import Machine, MachineState
from wbbot.driver.transport import ConnectionLost, SimulatorTransport


@pytest.fixture
def machine(cfg, simulator) -> Machine:
    return Machine(cfg, transport=SimulatorTransport(simulator),
                   simulator=simulator)


async def test_a_disconnected_machine_never_reports_a_ready_state(machine):
    """Seen in the UI: "Bereit" next to "not connected".

    The two come from different places and can disagree for a moment. When
    they do, the link decides -- a status display that says ready on a dead
    link is worse than one that says nothing.
    """
    await machine.connect()
    assert machine.snapshot()["state"] == "idle"

    await machine.disconnect()
    snap = machine.snapshot()
    assert snap["connected"] is False
    assert snap["state"] == "disconnected"


async def test_a_link_that_dies_while_connecting_is_not_called_idle(machine):
    """connect() ends by declaring IDLE, which would overwrite the
    DISCONNECTED the drop handler had just set."""
    await machine.connect()
    await machine.disconnect()

    async def connect_then_die():
        await machine.transport.open()
        machine.transport._connected = False    # dropped mid-handshake

    machine.driver.connect = connect_then_die
    with pytest.raises(ConnectionLost, match="dropped while connecting"):
        await machine.connect()
    assert machine.snapshot()["state"] == "disconnected"


async def test_an_estop_is_not_downgraded_by_a_drop(machine):
    """A declared emergency stop outranks a plain disconnection."""
    await machine.connect()
    try:
        await machine.emergency_stop()
        machine._on_disconnect("cable pulled")
        assert machine._state is MachineState.ESTOP
    finally:
        await machine.disconnect()
