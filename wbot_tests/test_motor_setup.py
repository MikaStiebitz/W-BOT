"""Motor positions, pulley and drawing area stay consistent when the machine is rebuilt (Motorhalter V4, 20T pulley)."""
import pytest

from wbot.config import Config, derive_patch, pitch_radius_mm
from wbot.errors import MachineError
from wbot.fluidnc_config import expected_config
from wbot.machine import Machine

V4 = {"geometry": {"anchor_left": [47, 1046], "anchor_right": [1453, 1046]}, "drive": {"pulley_teeth": 20}}


def test_pitch_radius_follows_the_pulley():
    assert pitch_radius_mm(20, 2.0) == pytest.approx(6.366, abs=1e-3)
    assert pitch_radius_mm(40, 2.0) == pytest.approx(12.732, abs=1e-3)
    p = derive_patch(Config(), {"drive": {"pulley_teeth": 20}})
    assert p["geometry"]["pulley_pitch_radius_mm"] == pytest.approx(6.366, abs=1e-3)
    # an explicit radius (e.g. from the calibration) wins, an unchanged pulley changes nothing
    assert derive_patch(Config(), {"drive": {"pulley_teeth": 20}, "geometry": {"pulley_pitch_radius_mm": 6.4}})["geometry"] == {"pulley_pitch_radius_mm": 6.4}
    assert "geometry" not in derive_patch(Config(), {"drive": {"pulley_teeth": 40}})


def test_hand_set_margin_switches_the_automatic_area_off():
    assert derive_patch(Config(), {"board": {"margin_left_mm": 200}})["board"] == {"margin_left_mm": 200, "area_auto": False}
    assert derive_patch(Config(), {"board": {"margin_left_mm": 200, "area_auto": True}})["board"]["area_auto"] is True


def test_new_motor_positions_move_the_drawing_area_and_the_firmware_config():
    m = Machine(Config())
    before = m.cfg.safe_rect()
    out = m.update_config(V4)
    assert out["geometry"]["pulley_pitch_radius_mm"] == pytest.approx(6.366, abs=1e-3)
    assert m.cfg.steps_per_mm == 80.0
    assert m.cfg.safe_rect() != before                                   # the area followed the motors
    x0, y0, x1, y1 = m.cfg.safe_rect()
    assert 0 < x0 < 300 and x1 > 1200 and y1 > 600                        # a sensible, wide area
    fw = expected_config(m.cfg)
    assert fw["axes"]["x"]["steps_per_mm"] == 80.0
    kin = fw["kinematics"]["WallPlotter"]
    assert (kin["left_anchor_x"], kin["left_anchor_y"]) == (47.0, 1046.0)
    assert (kin["right_anchor_x"], kin["right_anchor_y"]) == (1453.0, 1046.0)


def test_manual_area_survives_new_motor_positions():
    m = Machine(Config())
    m.update_config({"board": {"margin_left_mm": 300, "margin_right_mm": 300, "margin_top_mm": 300, "margin_bottom_mm": 50}})
    assert m.cfg.board.area_auto is False
    m.update_config({"geometry": {"anchor_left": [60, 1046], "anchor_right": [1440, 1046]}})
    assert m.cfg.board_margins() == (300, 50, 300, 300)                  # untouched
    out = m.fit_area()                                                   # the button: back to automatic
    assert out["board"]["area_auto"] is True
    assert m.cfg.board_margins() != (300, 50, 300, 300)
    m.update_config({"geometry": {"anchor_left": [80, 1046]}})
    assert m.cfg.board.area_auto is True                                  # and it follows again


def test_firmware_anchors_stay_frozen_until_released():
    m = Machine(Config())
    m.update_config({"firmware": {"anchor_left": [47, 1041], "anchor_right": [1453, 1041]}})
    m.update_config(V4)
    assert m.cfg.fw_anchor_left == (47.0, 1041.0)                         # the board still runs the old config
    m.update_config({"firmware": {"anchor_left": None, "anchor_right": None}})
    assert m.cfg.fw_anchor_left == (47.0, 1046.0)                         # released: the generated config uses the new ones


def test_unusable_anchors_are_refused_not_half_applied():
    m = Machine(Config())
    with pytest.raises(MachineError):
        m.update_config({"geometry": {"anchor_left": [900, 1046], "anchor_right": [100, 1046]}})
    assert m.cfg.geometry.anchor_left == (47.0, 1041.0)


def test_servo_pulse_window_must_stay_inside_the_servo_range():
    from wbot.config import PenServo
    PenServo(min_deg=-80, max_deg=80, axis_min=-80, axis_travel=160)            # 1056..1944 us: fine
    with pytest.raises(ValueError, match="500..2500"):
        PenServo(min_deg=-200, max_deg=200, axis_min=-200, axis_travel=400)


def test_firmware_check_on_the_simulator_and_on_a_board():
    m = Machine(Config())
    m.connect("sim")
    try:
        res = m.firmware_check()
        assert res["ok"] is None and res["transport"] == "sim" and res["note"]
        # a board that still has the old +-44 deg window: the dump of the sim's own config shows the mismatch
        from wbot.fluidnc_config import generate_firmware_config, verify_dump
        old = generate_firmware_config(m.cfg)
        m.update_config({"servos": {"pen": {"min_deg": -77, "max_deg": 77, "axis_min": -77, "axis_travel": 154, "up_deg": 70}}})
        keys = [i.key for i in verify_dump(m.cfg, old)]
        assert any(k.startswith("axes.z") for k in keys), keys
    finally:
        m.shutdown()


def test_pulse_test_stays_inside_the_board_window():
    m = Machine(Config())
    m.connect("sim")
    try:
        w = m.servo_board_window("pen")
        assert w["source"] == "config" and w["min_us"] < 1500 < w["max_us"]
        out = m.set_servo_pulse("pen", w["max_us"])
        assert out["us"] == w["max_us"]
        assert abs(m.pen_angle() - ServoModel_max(m)) < 0.6
        m.set_servo_pulse("revolver", 1500)
        with pytest.raises(MachineError, match="outside"):
            m.set_servo_pulse("pen", w["max_us"] + 100)
        with pytest.raises(MachineError):
            m.set_servo_pulse("hand", 1500)
    finally:
        m.shutdown()


def ServoModel_max(m):
    from wbot.servo import ServoModel
    return ServoModel(m.cfg.servos.pen).max_deg
