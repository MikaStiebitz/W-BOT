"""Fitting a continuous servo's burst behaviour from observations."""

from __future__ import annotations

import pytest

from wbbot.calib.servo_timing import ContinuousServoCalibrator


@pytest.fixture
def calib(cfg) -> ContinuousServoCalibrator:
    return ContinuousServoCalibrator(cfg, pulse_offset_us=70.0)


def _load(calib, edge: float, speed: float, dwells=(0.2, 0.5)) -> None:
    for direction in (1, -1):
        for dwell in dwells:
            calib.record(direction, dwell, edge + speed * dwell)


def test_two_different_dwells_separate_the_edges_from_the_speed(calib):
    """One dwell cannot: the fixed and proportional parts are indistinguishable."""
    _load(calib, edge=25.0, speed=180.0)
    edge, speed = calib.fit(1)
    assert edge == pytest.approx(25.0)
    assert speed == pytest.approx(180.0)


def test_samples_at_one_dwell_are_flagged_rather_than_silently_mismodelled(calib):
    _load(calib, edge=25.0, speed=180.0, dwells=(0.2, 0.2))
    assert any("same dwell" in p for p in calib.problems())
    # Falls back to the proportional model rather than inventing an edge.
    assert calib.edge_deg(1) == pytest.approx(0.0)


def test_a_consistent_servo_is_not_called_inconsistent(calib):
    """Raw deg/s differs by dwell even for a perfect servo -- the edges see to
    that. The spread has to be measured against the fitted model, not the
    apparent rate, or good data looks noisy."""
    _load(calib, edge=25.0, speed=180.0)
    assert calib.spread(1) == pytest.approx(0.0, abs=1e-9)

    naive_rates = [s.deg_per_s for s in calib.samples if s.direction == 1]
    assert max(naive_rates) / min(naive_rates) > 1.2, (
        "the apparent rates genuinely do differ, which is the trap")


def test_the_fit_reaches_the_params_and_the_yaml(calib):
    _load(calib, edge=25.0, speed=180.0)
    params = calib.result()
    assert params.edge_deg_positive == pytest.approx(25.0)
    block = calib.to_yaml_dict()["servo"]["pen"]["continuous"]
    assert block["edge_deg_positive"] == pytest.approx(25.0)


def test_a_burst_uses_fast_edges_not_the_pen_feed(calib, cfg):
    """The pen feed would stretch each edge into a slow ramp -- measured at
    1058 ms for two edges, against a 200 ms dwell."""
    from wbbot.calib.servo_timing import EDGE_FEED
    lines = calib.burst_lines(1, 0.2)
    assert len(lines) == 3 and lines[1].startswith("G4 P")
    for line in (lines[0], lines[2]):
        assert f"F{EDGE_FEED:.0f}" in line
    assert EDGE_FEED > cfg.servo.feed_units_min * 10


def test_a_burst_below_the_timing_floor_is_refused(calib):
    with pytest.raises(ValueError, match="planner jitter"):
        calib.burst_lines(1, 0.005)
