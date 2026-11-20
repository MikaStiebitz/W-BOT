"""A whole drawing must work with a continuous-rotation pen servo fitted."""

from __future__ import annotations

import pytest

from wbbot.core.gcode import GCodeError, GCodeWriter
from wbbot.core.toolpath import Action, ActionKind

MEASURED = {
    "pulse_offset_us": 45.0,
    "deg_per_s_positive": 60.0,
    "deg_per_s_negative": 57.0,
    "edge_deg_positive": 5.0,
    "edge_deg_negative": 4.5,
    "uncertainty": 0.1,
    "budget_deg": 90.0,
    "reference_overdrive_deg": 6.0,
}

STROKES = [
    Action(kind=ActionKind.TRAVEL, target=(700.0, 500.0)),
    Action(kind=ActionKind.PEN_DOWN),
    Action(kind=ActionKind.DRAW, target=(800.0, 520.0)),
    Action(kind=ActionKind.PEN_UP),
    Action(kind=ActionKind.TRAVEL, target=(700.0, 600.0)),
    Action(kind=ActionKind.PEN_DOWN),
    Action(kind=ActionKind.DRAW, target=(800.0, 620.0)),
    Action(kind=ActionKind.PEN_UP),
]


@pytest.fixture
def continuous(cfg):
    return cfg.replace(servo={"pen": {"drive_mode": "continuous",
                                      "continuous": MEASURED}})


def pen_lines(cfg):
    axis = cfg.servo.pen.axis
    return [l for l in GCodeWriter(cfg).render(STROKES).lines
            if l.startswith(f"G1 {axis}") or l.startswith("G4 P")]


def test_a_job_drives_the_pen_with_bursts(continuous):
    lines = pen_lines(continuous)
    assert len(lines) == 4 * 3, "each pen move is offset, dwell, neutral"
    for i in range(0, len(lines), 3):
        assert lines[i].startswith("G1 Z")
        assert lines[i + 1].startswith("G4 P")
        assert lines[i + 2].startswith("G1 Z0 "), (
            "every burst must end at neutral, or the servo keeps turning")


def test_down_and_up_go_opposite_ways(continuous):
    """Deriving the reference direction from the estimate picked the wrong way
    whenever the estimate sat at zero -- which is where it starts."""
    offsets = [l for l in pen_lines(continuous)
               if l.startswith("G1 Z") and not l.startswith("G1 Z0 ")]
    down, up = offsets[0], offsets[1]
    assert "Z-" in down, f"pen down must move towards the board: {down}"
    assert "Z-" not in up, f"pen up must move away from it: {up}"


def test_referencing_absorbs_the_accumulated_drift(continuous):
    """The second pen-down has to cover the interval that has opened up since
    the first, or it stops short of the board."""
    dwells = [float(l.split("P")[1]) for l in pen_lines(continuous)
              if l.startswith("G4 P")]
    assert dwells[2] > dwells[0], (
        "the later referencing move did not grow with the uncertainty")


def test_a_positional_servo_still_gets_single_moves(cfg):
    plain = cfg.replace(servo={"pen": {"drive_mode": "positional"}})
    lines = pen_lines(plain)
    assert not [l for l in lines if l.startswith("G4 P")]
    assert len(lines) == 4


def test_an_unmeasured_servo_refuses_to_produce_a_job(cfg):
    """A G-code file is the worst place for this to slip through: it runs
    unattended and every pen move would be a guess."""
    unmeasured = cfg.replace(servo={"pen": {"drive_mode": "continuous"}})
    with pytest.raises(GCodeError, match="not been set up"):
        GCodeWriter(unmeasured).render(STROKES)


# ----------------------------------------------------------------------
# the simple path: two hand-tuned bursts (DECISIONS D-048)
# ----------------------------------------------------------------------

DIRECT = {"down": {"offset_us": -100.0, "duration_s": 0.375},
          "up": {"offset_us": 100.0, "duration_s": 0.375}}


@pytest.fixture
def direct(cfg):
    return cfg.replace(servo={"pen": {"drive_mode": "continuous",
                                      "continuous": DIRECT}})


def test_two_hand_tuned_bursts_need_no_model(direct):
    """A pen has two positions, so two known-good bursts are the whole job."""
    assert direct.servo.pen.direct_bursts() == DIRECT
    assert direct.servo.pen.continuous_params() is None, (
        "no fitted model should be required")
    lines = pen_lines(direct)
    assert len(lines) == 4 * 3


def test_the_entered_durations_are_used_verbatim(direct):
    """Nothing recomputes them: the operator watched the horn and decided."""
    dwells = [float(l.split("P")[1]) for l in pen_lines(direct)
              if l.startswith("G4 P")]
    assert dwells == [0.375] * 4


def test_down_and_up_keep_their_signs(direct):
    offsets = [l for l in pen_lines(direct)
               if l.startswith("G1 Z") and not l.startswith("G1 Z0 ")]
    assert "Z-" in offsets[0] and "Z-" not in offsets[1]


def test_every_burst_still_ends_at_neutral(direct):
    """Neutral is the stop pulse; any other resting value keeps it turning."""
    lines = pen_lines(direct)
    assert all(lines[i + 2].startswith("G1 Z0 ") for i in range(0, len(lines), 3))


def test_a_half_filled_entry_is_ignored_rather_than_half_used(cfg):
    """Better to fall back than to invent the missing half of a pair."""
    half = cfg.replace(servo={"pen": {"drive_mode": "continuous",
                                      "continuous": {"up": DIRECT["up"]}}})
    assert half.servo.pen.direct_bursts() is None
