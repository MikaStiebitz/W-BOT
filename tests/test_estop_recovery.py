"""Recovering from an e-stop, and never reporting an error with no text."""

from __future__ import annotations

import asyncio

import pytest

from wbbot.api.app import _detail
from wbbot.driver.machine import Machine, MachineState
from wbbot.driver.transport import SimulatorTransport


@pytest.fixture
def machine(cfg, simulator) -> Machine:
    return Machine(cfg, transport=SimulatorTransport(simulator),
                   simulator=simulator)


async def test_an_estop_can_be_cleared_again(machine):
    """The whole point of a stop is being able to carry on afterwards."""
    await machine.connect()
    try:
        await machine.emergency_stop()
        assert machine.state is MachineState.ESTOP
        await machine.clear_alarm()
        assert machine.state is MachineState.IDLE
        assert machine.last_error is None
    finally:
        await machine.disconnect()


async def test_clearing_waits_for_the_controller_to_come_back(machine):
    """`$X` sent into a rebooting controller is lost, and the caller then waits
    out its own timeout for an `ok` that can never arrive."""
    await machine.connect()
    try:
        seen = {"waited": False}
        original = machine.driver.wait_until_responsive

        async def watched(*args, **kwargs):
            seen["waited"] = True
            return await original(*args, **kwargs)

        machine.driver.wait_until_responsive = watched
        await machine.emergency_stop()
        await machine.clear_alarm()
        assert seen["waited"], "cleared without checking the controller was up"
    finally:
        await machine.disconnect()


async def test_an_unresponsive_controller_gives_a_message_not_a_blank(machine):
    await machine.connect()
    try:
        async def never(*_args, **_kwargs):
            return False

        machine.driver.wait_until_responsive = never
        await machine.emergency_stop()
        with pytest.raises(Exception) as info:
            await machine.clear_alarm()
        assert "not answering" in str(info.value)
        assert "cut the power" in str(info.value).lower()
    finally:
        await machine.disconnect()


def test_an_error_report_always_says_something():
    """`{"detail": ""}` is an error report with no information in it."""
    assert _detail(asyncio.TimeoutError()) != ""
    assert "TimeoutError" in _detail(asyncio.TimeoutError())
    assert _detail(ValueError("real message")) == "real message"
    assert _detail(RuntimeError()) != ""


async def test_the_controller_is_not_left_held_after_a_stop(machine, simulator):
    """A feed hold issued after the reset survives it, and FluidNC does not
    answer `$X` while held -- so the stop works and the machine can then never
    be cleared. Order matters for the end state, not for the microseconds."""
    await machine.connect()
    try:
        sent: list[bytes] = []
        original = machine.driver.send_realtime

        async def record(byte, *args, **kwargs):
            sent.append(byte)
            return await original(byte, *args, **kwargs)

        machine.driver.send_realtime = record
        await machine.emergency_stop()

        from wbbot.driver.fluidnc import RT_FEED_HOLD, RT_SOFT_RESET
        assert RT_SOFT_RESET in sent and RT_FEED_HOLD in sent
        assert sent.index(RT_SOFT_RESET) > sent.index(RT_FEED_HOLD), (
            "the reset must come last, or the controller is left in Hold")
    finally:
        await machine.disconnect()


async def test_the_stop_parks_the_servos_because_a_reset_does_not(machine, cfg):
    """FluidNC keeps machine position across a soft reset.

    A servo axis left at a non-neutral value therefore returns to exactly the
    same pulse width when the controller comes back, and on a
    continuous-rotation servo that pulse is a speed -- so the horn resumes
    turning. Measured: after a reset the status still read
    `MPos:0.000,0.000,20.000` (D-041). The stop has to say "neutral" out loud.
    """
    await machine.connect()
    try:
        sent: list[str] = []
        original = machine.driver.send_line

        async def record(line, *args, **kwargs):
            sent.append(line)
            return await original(line, *args, **kwargs)

        machine.driver.send_line = record
        await machine.emergency_stop()

        pen = cfg.servo.pen
        parked = [l for l in sent
                  if l.startswith(f"G1 {pen.axis}") and "60000" in l]
        assert parked, f"no servo parking move was sent; got {sent}"
        assert f"{pen.neutral_pos:.3f}" in parked[0]
        assert machine.last_error is None
    finally:
        await machine.disconnect()


async def test_a_lost_ack_does_not_mean_a_failed_unlock(machine):
    """The goal is a usable machine, not an acknowledged "$X".

    The ack races the controller's boot output and can be lost for reasons
    that say nothing about whether the alarm cleared. Insisting on the receipt
    made recovery fail on the first stop after every start -- reproducibly,
    three cold starts in a row -- while the machine was in fact fine.
    """
    await machine.connect()
    try:
        async def swallow_the_ack(line, *args, **kwargs):
            if line == "$X":
                raise asyncio.TimeoutError()
            return None

        machine.driver.send_line = swallow_the_ack
        assert not machine.driver.status.is_alarm
        await machine.driver.unlock()          # must not raise
    finally:
        await machine.disconnect()


async def test_an_unlock_still_fails_when_the_machine_stays_locked(machine):
    """Asking the machine is only useful if a bad answer still counts."""
    await machine.connect()
    try:
        async def swallow_the_ack(line, *args, **kwargs):
            if line == "$X":
                raise asyncio.TimeoutError()
            return None

        async def still_alarmed(*_args, **_kwargs):
            return False

        machine.driver.send_line = swallow_the_ack
        machine.driver._alarm_is_gone = still_alarmed
        with pytest.raises(asyncio.TimeoutError):
            await machine.driver.unlock(attempts=2)
    finally:
        await machine.disconnect()


async def test_parking_skips_axes_the_controller_does_not_have(cfg, simulator):
    """machine.yaml describes the wiring; the firmware config may deliberately
    omit a servo. Commanding a missing axis just earns error:20."""
    from wbbot.driver.transport import SimulatorTransport
    machine = Machine(cfg, transport=SimulatorTransport(simulator),
                      simulator=simulator)
    await machine.connect()
    try:
        sent: list[str] = []
        original = machine.driver.send_line

        async def record(line, *args, **kwargs):
            sent.append(line)
            return await original(line, *args, **kwargs)

        machine.driver.send_line = record
        # Pretend the controller reports three axes: no A axis exists.
        from dataclasses import replace as dc_replace
        machine.driver.status = dc_replace(machine.driver.status,
                                           mpos=(0.0, 0.0, 0.0))
        await machine._park_servos()

        rev_axis = cfg.servo.revolver.axis
        assert not [l for l in sent if l.startswith(f"G1 {rev_axis}")], (
            f"commanded the missing {rev_axis} axis: {sent}")
        assert [l for l in sent if l.startswith(f"G1 {cfg.servo.pen.axis}")]
    finally:
        await machine.disconnect()


async def test_the_stop_returns_promptly(machine):
    """An emergency stop that blocks its caller for fifteen seconds is not one.

    The stop bytes go out first; parking the servos afterwards is follow-up
    work and is time-boxed. Retrying the unlock inside it made a stop take as
    long as three unlock timeouts.
    """
    import time as _time
    await machine.connect()
    try:
        async def slow_park():
            await asyncio.sleep(30)
            return True

        machine._park_servos = slow_park
        started = _time.monotonic()
        await machine.emergency_stop()
        elapsed = _time.monotonic() - started
        assert elapsed < Machine.PARK_BUDGET_S + 3, (
            f"the stop took {elapsed:.1f} s")
        assert machine.state is MachineState.ESTOP
    finally:
        await machine.disconnect()


async def test_responsive_means_settled_not_merely_answering(machine):
    """FluidNC answers status requests before it has finished booting.

    A fresh status report is therefore not proof the controller is up: the
    banner can still be coming, and it fails whatever is in flight when it
    lands. That gap is exactly where `$X` was being lost.
    """
    import time as _time
    await machine.connect()
    try:
        machine.driver._last_banner_time = _time.monotonic()
        started = _time.monotonic()
        assert await machine.driver.wait_until_responsive(timeout=8.0)
        waited = _time.monotonic() - started
        assert waited >= machine.driver.SETTLE_AFTER_BANNER_S * 0.8, (
            "returned while the controller was still announcing itself")
    finally:
        await machine.disconnect()
