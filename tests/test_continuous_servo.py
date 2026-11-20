"""Dead-reckoned control of a continuous-rotation servo (DECISIONS D-035)."""

from __future__ import annotations

import pytest

from wbbot.core.continuous_servo import (MIN_BURST_S, ContinuousServo,
                                         ContinuousServoParams,
                                         ServoTravelExhausted)


@pytest.fixture
def params() -> ContinuousServoParams:
    # 60 deg/s one way, 66 the other -- the two directions are never equal on
    # a real unit, which is exactly why both are measured.
    return ContinuousServoParams(pulse_offset_us=100.0,
                                 deg_per_s_positive=60.0,
                                 deg_per_s_negative=66.0,
                                 uncertainty=0.25,
                                 budget_deg=90.0)


def test_burst_duration_follows_the_measured_speed_of_that_direction(params):
    servo = ContinuousServo(params)
    up = servo.plan(20.0)
    assert up.duration_s == pytest.approx(20.0 / 60.0)
    assert up.offset_us == pytest.approx(+100.0)

    down = servo.plan(-20.0)
    assert down.duration_s == pytest.approx(20.0 / 66.0)
    assert down.offset_us == pytest.approx(-100.0)


def test_the_interval_only_ever_widens(params):
    """No feedback exists, so nothing can ever narrow the estimate."""
    servo = ContinuousServo(params)
    assert servo.uncertainty_deg == 0.0

    widths = []
    for _ in range(5):
        servo.move(20.0)
        servo.move(-20.0)
        widths.append(servo.uncertainty_deg)

    assert widths == sorted(widths)
    assert widths[0] > 0
    assert all(b > a for a, b in zip(widths, widths[1:]))


def test_a_move_is_refused_on_the_pessimistic_edge_not_the_midpoint(params):
    """The bias must be towards stopping early, never towards the stop.

    The midpoint can sit comfortably inside the band while the interval's edge
    is already outside it. Deciding on the midpoint is what would drive a
    linkage into its mechanical stop.
    """
    servo = ContinuousServo(params)
    with pytest.raises(ServoTravelExhausted):
        for _ in range(200):
            servo.move(20.0)

    assert abs(servo.estimate) < params.budget_deg, (
        "the midpoint was still inside the band -- so the refusal came from "
        "the interval edge, which is the point")
    assert servo.hi > params.budget_deg - 20.0


def test_symmetric_cycling_keeps_the_midpoint_near_the_rest_position(params):
    """Up and down of equal size cancel in the estimate; only spread grows."""
    servo = ContinuousServo(params)
    for _ in range(5):
        servo.move(20.0)
        servo.move(-20.0)
    assert servo.estimate == pytest.approx(0.0, abs=1e-9)
    assert servo.uncertainty_deg > 10.0


def test_how_many_pen_cycles_dead_reckoning_actually_survives(params):
    """The number that decides whether this is usable, pinned so it cannot rot.

    Each 20 deg burst adds +/-25 % = 5 deg of spread, so a full up-down cycle
    widens the interval by 10 deg, so a +/-90 deg band carries seven cycles.
    A drawing has hundreds of pen cycles, so dead reckoning ALONE cannot carry
    a job -- it has to be re-referenced. That is what `reset()` is for, and
    why the pen-down position (the board itself) is the reference to use.
    """
    servo = ContinuousServo(params)
    cycles = 0
    try:
        while True:
            servo.move(20.0)
            servo.move(-20.0)
            cycles += 1
    except ServoTravelExhausted:
        pass

    assert cycles == 7, f"expected the band to last 7 cycles, got {cycles}"

    # Halving the uncertainty roughly doubles the reach -- measuring the servo
    # properly is what buys cycles, not tuning the budget.
    from dataclasses import replace
    better = ContinuousServo(replace(params, uncertainty=0.125))
    cycles = 0
    try:
        while True:
            better.move(20.0)
            better.move(-20.0)
            cycles += 1
    except ServoTravelExhausted:
        pass
    assert cycles == 14, f"halving uncertainty should roughly double reach, got {cycles}"


def test_referencing_against_the_board_makes_the_scheme_survive_a_job(params):
    """Seven cycles becomes unlimited once there is something real to touch.

    The pen-down position is defined by the board, not by the clock, so a
    slightly over-driven down move re-zeroes the estimate every stroke.
    Without it this servo stops the machine after a handful of lifts.
    """
    from dataclasses import replace
    referenced = ContinuousServo(replace(params, reference_overdrive_deg=8.0))

    for _ in range(200):                       # far past the 7-cycle wall
        referenced.move(20.0)                  # lift
        referenced.reference()                 # down, onto the board
    assert referenced.uncertainty_deg == 0.0
    assert referenced.bursts == 0


def test_the_referencing_move_covers_the_whole_interval(params):
    """Sized for the midpoint it would stop short when the horn sat at an edge."""
    from dataclasses import replace
    servo = ContinuousServo(replace(params, reference_overdrive_deg=5.0))
    for _ in range(3):
        servo.move(20.0)
        servo.move(-20.0)
    servo.move(20.0)

    burst = servo.plan_to_reference()
    travelled = abs(burst.nominal_deg)
    assert travelled >= servo.hi + 5.0
    assert travelled > abs(servo.estimate) + 5.0, "midpoint-sized would fall short"
    assert burst.direction == -1


def test_referencing_is_refused_when_nothing_can_be_touched(params):
    servo = ContinuousServo(params)          # overdrive defaults to 0
    with pytest.raises(ServoTravelExhausted, match="no physical reference"):
        servo.plan_to_reference()


def test_referencing_is_allowed_even_with_the_budget_exhausted(params):
    """Recovery must not be blocked by the drift it exists to clear."""
    from dataclasses import replace
    servo = ContinuousServo(replace(params, reference_overdrive_deg=5.0))
    with pytest.raises(ServoTravelExhausted):
        for _ in range(200):
            servo.move(20.0)

    burst = servo.reference()                # must not raise
    assert burst.direction == -1
    assert servo.uncertainty_deg == 0.0


def test_reset_collapses_the_interval(params):
    servo = ContinuousServo(params)
    for _ in range(6):
        servo.move(20.0)
        servo.move(-20.0)
    assert servo.uncertainty_deg > 0
    servo.reset()
    assert (servo.lo, servo.hi, servo.bursts) == (0.0, 0.0, 0)


def test_a_burst_too_short_to_time_is_refused(params):
    """Planner jitter is milliseconds; a burst must be much longer than that."""
    servo = ContinuousServo(params)
    tiny = MIN_BURST_S * params.deg_per_s_positive * 0.5
    with pytest.raises(ServoTravelExhausted, match="planner jitter"):
        servo.plan(tiny)


def test_headroom_is_reported_from_the_worst_case_edges(params):
    servo = ContinuousServo(params)
    servo.move(30.0)
    down_room, up_room = servo.headroom_deg
    assert up_room == pytest.approx(params.budget_deg - servo.hi)
    assert down_room == pytest.approx(params.budget_deg + servo.lo)
    assert up_room < params.budget_deg - servo.estimate


def test_parameters_must_be_measured_not_guessed():
    with pytest.raises(ValueError, match="measured"):
        ContinuousServoParams(pulse_offset_us=100, deg_per_s_positive=0,
                              deg_per_s_negative=60)
    with pytest.raises(ValueError, match="neutral pulse never moves"):
        ContinuousServoParams(pulse_offset_us=0, deg_per_s_positive=60,
                              deg_per_s_negative=60)


def test_summary_never_claims_the_position_was_measured(params):
    servo = ContinuousServo(params)
    servo.move(20.0)
    assert servo.summary()["measured"] is False


# ----------------------------------------------------------------------
# the burst edges (DECISIONS D-036)
# ----------------------------------------------------------------------

def test_the_burst_edges_are_subtracted_before_the_dwell_is_worked_out():
    """A burst is not a rectangle, and pretending it is overshoots badly.

    The axis ramps to the offset pulse and back with the servo already
    turning, so every burst carries a fixed rotation regardless of dwell.
    Measured on the machine: ~69 ms of edge against a 200 ms dwell.
    """
    params = ContinuousServoParams(pulse_offset_us=70.0,
                                   deg_per_s_positive=180.0,
                                   deg_per_s_negative=180.0,
                                   edge_deg_positive=25.0,
                                   edge_deg_negative=25.0,
                                   uncertainty=0.1, budget_deg=90.0)
    servo = ContinuousServo(params)
    burst = servo.plan(60.0)

    assert burst.duration_s == pytest.approx((60.0 - 25.0) / 180.0)
    naive = 60.0 / 180.0
    assert burst.duration_s < naive, "the edges must shorten the dwell"

    # The interval is centred on the whole rotation, edges included.
    assert (burst.min_deg + burst.max_deg) / 2 == pytest.approx(60.0)


def test_a_move_smaller_than_the_edges_is_impossible_not_merely_small():
    params = ContinuousServoParams(pulse_offset_us=70.0,
                                   deg_per_s_positive=180.0,
                                   deg_per_s_negative=180.0,
                                   edge_deg_positive=25.0,
                                   edge_deg_negative=25.0,
                                   uncertainty=0.1, budget_deg=90.0)
    servo = ContinuousServo(params)
    assert params.smallest_move_deg(1) == pytest.approx(25.0 + 180.0 * MIN_BURST_S)
    with pytest.raises(ServoTravelExhausted, match="smallest reachable move"):
        servo.plan(10.0)
