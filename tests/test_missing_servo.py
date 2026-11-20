"""Operations that need an absent servo must say so, not emit doomed G-code."""

from __future__ import annotations

import pytest

from wbbot.driver.fluidnc import FluidNCError
from wbbot.driver.machine import Machine
from wbbot.driver.transport import SimulatorTransport


@pytest.fixture
def no_servos(cfg):
    return cfg.replace(servo={"pen": {"output_pin": "NO_PIN"},
                              "revolver": {"output_pin": "NO_PIN"}})


@pytest.fixture
async def machine(no_servos, simulator):
    m = Machine(no_servos, transport=SimulatorTransport(simulator),
                simulator=simulator)
    await m.connect()
    yield m
    await m.disconnect()


async def test_a_colour_change_without_a_revolver_explains_itself(machine):
    """Sending it anyway earns "error:20 unsupported G-code" from the
    controller -- true, and useless to whoever has to fix it."""
    with pytest.raises(FluidNCError) as info:
        await machine.set_color(1)
    message = str(info.value)
    assert "not available" in message
    assert "fluidnc-config" in message, "say how to put it back"


async def test_a_pen_move_without_a_pen_servo_explains_itself(machine):
    with pytest.raises(FluidNCError, match="not available"):
        await machine.set_pen(False)


async def test_nothing_was_sent_to_the_controller(machine, simulator):
    """The refusal must come before the wire, or the controller alarms."""
    before = len(getattr(simulator, "received_lines", []) or [])
    with pytest.raises(FluidNCError):
        await machine.set_color(1)
    after = len(getattr(simulator, "received_lines", []) or [])
    assert after == before
