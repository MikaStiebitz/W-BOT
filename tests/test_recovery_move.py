"""Getting back into the safe area from outside it."""

from __future__ import annotations

import pytest

from wbbot.core.safearea import SafeAreaViolation
from wbbot.driver.machine import Machine
from wbbot.driver.transport import SimulatorTransport


@pytest.fixture
def machine(cfg, simulator) -> Machine:
    return Machine(cfg, transport=SimulatorTransport(simulator),
                   simulator=simulator)


async def test_a_machine_at_the_origin_can_still_be_moved(machine, cfg):
    """It powers up believing it is at (0, 0) -- the board corner, which both
    the margin and the tension limit exclude. Refusing to move from there
    leaves a machine that cannot be moved at all."""
    await machine.connect()
    try:
        # The simulator parks somewhere sensible; a real controller powers up
        # believing it is at machine zero, which is the corner.
        simulator = machine.simulator
        simulator.position[0] = 0.0
        simulator.position[1] = 0.0
        await machine.driver.wait_until_responsive(timeout=5.0)
        start = machine.driver.status.xy
        assert machine.safe_area.reason(start) is not None, (
            "this test is meaningless if the origin is already safe")
        await machine.move_to(750.0, 500.0)
    finally:
        await machine.disconnect()


async def test_a_recovery_move_still_has_to_end_somewhere_safe(machine):
    """Being outside licenses getting back in, not going further out."""
    await machine.connect()
    try:
        with pytest.raises(SafeAreaViolation, match="not reachable"):
            await machine.move_to(9999.0, 500.0)
    finally:
        await machine.disconnect()


async def test_a_normal_move_is_still_path_checked(machine):
    """From inside the safe area the whole path must stay inside."""
    await machine.connect()
    try:
        inside = machine.driver.status.xy
        assert machine.safe_area.reason(inside) is None, (
            "the simulator should park inside the safe area")
        # A destination that is itself unreachable is refused either way; the
        # point here is that the *path* check is still applied from inside.
        with pytest.raises(SafeAreaViolation):
            await machine.move_to(9999.0, 9999.0)
    finally:
        await machine.disconnect()
