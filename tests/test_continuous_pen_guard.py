"""No path may park a continuous-rotation servo at an absolute position.

On such a servo a position is a *speed*: the horn spins and keeps spinning
after the command ends. This is not theoretical -- the ordinary pen-lift test
was left reachable with one fitted and ran the servo away (DECISIONS D-039).
"""

from __future__ import annotations

import pytest

from wbbot.core.gcode import GCodeWriter
from wbbot.core.toolpath import Action, ActionKind


@pytest.fixture
def continuous(cfg):
    return cfg.replace(servo={"pen": {"drive_mode": "continuous"}})


def test_an_absolute_pen_angle_is_refused(continuous):
    pen = continuous.servo.pen
    assert pen.is_continuous
    with pytest.raises(ValueError, match="continuous-rotation"):
        pen.check_positionable(pen.up_pos, "pen up")


def test_only_the_neutral_pulse_is_allowed(continuous):
    """Neutral is the stop pulse, so parking there is the one safe command."""
    pen = continuous.servo.pen
    assert pen.neutral_pos == pytest.approx((pen.limit_min + pen.limit_max) / 2)
    assert pen.check_positionable(pen.neutral_pos, "rest") == pen.neutral_pos


def test_a_positional_servo_is_unaffected(cfg):
    pen = cfg.servo.pen
    if pen.is_continuous:
        pen = cfg.replace(servo={"pen": {"drive_mode": "positional"}}).servo.pen
    assert pen.check_positionable(pen.up_pos, "pen up") == pen.up_pos


def test_the_gcode_writer_refuses_to_emit_a_job(continuous):
    """A G-code file is the worst place for this to slip through: it runs
    unattended and every pen lift would spin the servo further."""
    writer = GCodeWriter(continuous)
    with pytest.raises(ValueError, match="continuous-rotation"):
        writer.render([Action(kind=ActionKind.PEN_UP)])


#: A servo slow enough that a 20 deg pen lift is actually reachable. At
#: 200 deg/s with 20 deg of edge it would not be -- the edges alone exceed the
#: lift -- and the model says so, which is the useful answer rather than a
#: silently wrong burst.
MEASURED = {
    "pulse_offset_us": 45.0,
    "deg_per_s_positive": 60.0,
    "deg_per_s_negative": 57.0,
    "edge_deg_positive": 5.0,
    "edge_deg_negative": 4.5,
    "uncertainty": 0.1,
    "budget_deg": 90.0,
}


def test_a_lift_smaller_than_the_burst_edges_is_reported_not_faked():
    """The edges alone can exceed the wanted lift on a fast servo."""
    from wbbot.core.continuous_servo import (ContinuousServo,
                                             ContinuousServoParams,
                                             ServoTravelExhausted)
    fast = ContinuousServo(ContinuousServoParams(
        pulse_offset_us=70.0, deg_per_s_positive=200.0,
        deg_per_s_negative=200.0, edge_deg_positive=20.0,
        edge_deg_negative=20.0, uncertainty=0.1, budget_deg=90.0))
    with pytest.raises(ServoTravelExhausted, match="smallest reachable move"):
        fast.plan(20.0)


async def test_set_pen_drives_a_timed_burst(cfg, simulator):
    """The whole point of the burst machinery: the pen keeps working.

    Refusing here would leave the plotter unusable while the wrong servo is
    fitted, which is exactly what the timed-burst path exists to avoid.
    """
    from wbbot.driver.machine import Machine
    from wbbot.driver.transport import SimulatorTransport
    config = cfg.replace(servo={"pen": {"drive_mode": "continuous",
                                        "continuous": MEASURED}})
    machine = Machine(config, transport=SimulatorTransport(simulator),
                      simulator=simulator)
    await machine.connect()
    try:
        sent: list[str] = []
        original = machine.driver.send_line

        async def record(line, *args, **kwargs):
            sent.append(line)
            return await original(line, *args, **kwargs)

        machine.driver.send_line = record
        await machine.set_pen(False)

        axis = config.servo.pen.axis
        assert len(sent) == 3, f"a burst is three lines, got {sent}"
        assert sent[0].startswith(f"G1 {axis}") and "600000" in sent[0]
        assert sent[1].startswith("G4 P")
        # It must end back at neutral, or the servo simply keeps turning.
        assert f"{config.servo.pen.neutral_pos:.3f}" in sent[2]
        assert machine.pen_down is False
    finally:
        await machine.disconnect()


async def test_an_unmeasured_continuous_servo_says_what_to_do(continuous,
                                                              simulator):
    """Without measurements there is no dwell to compute -- but the message
    has to name the remedy rather than just refusing."""
    from wbbot.driver.fluidnc import FluidNCError
    from wbbot.driver.machine import Machine
    from wbbot.driver.transport import SimulatorTransport
    machine = Machine(continuous, transport=SimulatorTransport(simulator),
                      simulator=simulator)
    await machine.connect()
    try:
        with pytest.raises(FluidNCError) as info:
            await machine.set_pen(False)
        message = str(info.value)
        assert "not been set up" in message
        # The message has to name the simple way out, not just refuse.
        assert "two hand-tuned bursts" in message
    finally:
        await machine.disconnect()


def test_an_unknown_drive_mode_is_rejected(cfg):
    from wbbot.config import ConfigError
    with pytest.raises(ConfigError, match="drive_mode"):
        cfg.replace(servo={"pen": {"drive_mode": "sometimes"}})
