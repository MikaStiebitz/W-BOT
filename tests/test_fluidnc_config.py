"""The generated firmware config — the one artefact that touches real hardware."""

from __future__ import annotations

from collections import Counter

import pytest
import yaml

from wbbot.driver.fluidnc_config import (DEFAULT_SCHEMA, KINEMATICS_KEYS,
                                         SCHEMAS, VERIFY_KEYS,
                                         generate_fluidnc_config,
                                         verify_against_controller,
                                         write_fluidnc_config)


def collect_pins(node, out=None) -> list[str]:
    """Every pin name mentioned anywhere in the config tree."""
    out = [] if out is None else out
    if isinstance(node, dict):
        for value in node.values():
            if isinstance(value, (dict, list)):
                collect_pins(value, out)
            elif isinstance(value, str) and (value.startswith("I2SO.")
                                             or value.startswith("gpio.")):
                out.append(value.split(":")[0])
    elif isinstance(node, list):
        for value in node:
            collect_pins(value, out)
    return out


@pytest.mark.parametrize("schema", sorted(SCHEMAS))
def test_no_pin_is_declared_twice(cfg, schema):
    """FluidNC rejects a whole config file if one pin appears twice.

    The failure is nasty: the board reports the error, then falls back to its
    built-in defaults — so it looks like a config loaded, but the machine moves
    with the wrong kinematics. The DLC32 shares one enable line between both
    drivers, which is exactly the shape that invites this mistake.
    """
    pins = collect_pins(SCHEMAS[schema](cfg))
    duplicates = [p for p, n in Counter(pins).items() if n > 1]
    assert duplicates == [], f"schema {schema} declares {duplicates} twice"
    assert len(pins) >= 6, "the config lost its pin assignments"


@pytest.mark.parametrize("schema", sorted(SCHEMAS))
def test_config_is_valid_yaml_and_ascii(cfg, schema):
    text = generate_fluidnc_config(cfg, schema)
    assert text.isascii()
    body = yaml.safe_load(text)
    assert body["axes"]["x"]["steps_per_mm"] == cfg.drive.steps_per_mm_left
    assert body["axes"]["shared_stepper_disable_pin"]
    # The shared enable line must not be repeated inside a motor block.
    for axis in ("x", "y"):
        assert "disable_pin" not in body["axes"][axis]["motor0"]["stepstick"]


def test_servo_pins_match_the_machine_config(cfg):
    body = yaml.safe_load(generate_fluidnc_config(cfg))
    assert body["axes"]["z"]["motor0"]["rc_servo"]["output_pin"] == \
        cfg.servo.pen.output_pin
    assert body["axes"]["a"]["motor0"]["rc_servo"]["output_pin"] == \
        cfg.servo.revolver.output_pin


def test_servo_axes_use_esp32_output_capable_pins(cfg):
    """GPIO 34-39 on an ESP32 are input-only; a servo on one is silently dead."""
    body = yaml.safe_load(generate_fluidnc_config(cfg))
    for axis in ("z", "a"):
        pin = body["axes"][axis]["motor0"]["rc_servo"]["output_pin"]
        number = int(pin.split(".")[1].split(":")[0])
        assert not 34 <= number <= 39, f"{pin} is input-only on the ESP32"


def test_anchor_geometry_reaches_the_firmware(cfg):
    body = yaml.safe_load(generate_fluidnc_config(cfg))
    wall = body["kinematics"][KINEMATICS_KEYS[DEFAULT_SCHEMA]]
    assert wall["left_anchor_x"] == cfg.geometry.anchor_left[0]
    assert wall["right_anchor_y"] == cfg.geometry.anchor_right[1]
    assert wall["left_axis"] == 0 and wall["right_axis"] == 1


def test_homing_and_soft_limits_stay_off(cfg):
    """No limit switches: the host owns the safe area (DECISIONS D-008)."""
    body = yaml.safe_load(generate_fluidnc_config(cfg))
    assert body["start"]["must_home"] is False
    for axis in ("x", "y", "z", "a"):
        assert body["axes"][axis]["soft_limits"] is False


@pytest.mark.parametrize("schema", sorted(SCHEMAS))
def test_i2s_pins_are_declared_whenever_i2so_pins_are_used(cfg, schema):
    """An I2SO.n pin means nothing without the i2so block that clocks it.

    Omitting it does not fail loudly: FluidNC falls back to defaults meant for
    another board, the config loads clean, and the motors just never move.
    Values are from bdring/fluidnc-config-files official/MKS_DLC32_21_XYZ.yaml.
    """
    body = yaml.safe_load(generate_fluidnc_config(cfg, schema))
    uses_i2so = any(p.startswith("I2SO.") for p in collect_pins(body))
    assert uses_i2so, "expected the DLC32 shift-register pins"
    assert body["stepping"]["engine"].startswith("I2S")
    assert body["i2so"] == {"bck_pin": "gpio.16",
                            "data_pin": "gpio.21",
                            "ws_pin": "gpio.17"}


@pytest.mark.parametrize("schema", sorted(SCHEMAS))
def test_servo_axes_span_the_angles_we_actually_send(cfg, schema):
    """A servo axis must cover positive angles, or nothing ever moves.

    FluidNC maps position onto pulse width with mapConstrain() over
    (limitsMinPosition, limitsMaxPosition), and Limits.cpp makes those
    (mpos - max_travel, mpos) whenever positive_direction is true -- which is
    the default. A servo axis then lives on (-180, 0), every angle wbbot sends
    clamps to one endpoint, and the controller still reports the position it
    was asked for. Verified on FluidNC v3.9.9: the boot log flips from
    "Axis A (-180.000,0.000)" to "Axis A (0.000,180.000)".
    """
    body = yaml.safe_load(generate_fluidnc_config(cfg, schema))
    angles = [cfg.servo.pen.down_pos, cfg.servo.pen.up_pos,
              *cfg.servo.revolver.positions]
    assert min(angles) >= 0, "this test assumes positive servo angles"

    # the pen axis spans exactly its safe arc (see the test below), not 0..axis_max_travel
    for axis, travel in (("z", cfg.servo.pen.limit_max - cfg.servo.pen.limit_min),
                         ("a", cfg.servo.revolver.axis_max_travel)):
        homing = body["axes"][axis]["homing"]
        assert homing["positive_direction"] is False, (
            f"axis {axis} would span (-{travel}, 0) and clamp every command")
        assert body["axes"][axis]["max_travel_mm"] == travel

    # The angles must land inside the resulting range, not on its edge.
    assert max(angles) <= cfg.servo.revolver.axis_max_travel


def test_pen_axis_spans_exactly_the_mechanical_range_and_rests_centred(cfg):
    """The pen linkage breaks past its stops, so the axis *is* the safe range.

    Two properties, both load-bearing:

    * the FluidNC range equals [limit_min, limit_max], so there is no reachable
      axis value outside the safe arc for some code path to miss;
    * position 0 sits at the centre. FluidNC drives a servo axis to 0 on boot,
      before any command of ours exists, so a range that put 0 at an endpoint
      would slam the linkage against a stop at every power-up.
    """
    pen = cfg.servo.pen
    z = yaml.safe_load(generate_fluidnc_config(cfg))["axes"]["z"]

    low = z["homing"]["mpos_mm"]
    high = low + z["max_travel_mm"]
    assert (low, high) == (pen.limit_min, pen.limit_max)
    assert low < 0 < high, "the rest position must be inside the arc, not on it"
    assert abs(low + high) < 1e-6, "a centred linkage needs a symmetric range"

    # The pulse window is the bound that actually holds; it must be the
    # deflection limit converted, not a hand-typed pair of numbers.
    servo = z["motor0"]["rc_servo"]
    centre = (servo["min_pulse_us"] + servo["max_pulse_us"]) / 2
    assert centre == pytest.approx(1500, abs=1)
    us_per_deg = (servo["max_pulse_us"] - servo["min_pulse_us"]) / (high - low)
    assert us_per_deg == pytest.approx(1000.0 / 360.0, rel=5e-3), (
        # whole-microsecond rounding of the window (inward, i.e. safe) costs\n        # up to ~0.4 % at the 88 deg limit, so 1e-3 is too tight
        "a 1000-2000 us window spanning 360 deg means 2.778 us/deg")


def test_motors_are_never_de_energised_while_idle(cfg):
    """A wall plotter hangs its gondola on the belts. Letting go drops it.

    ``stepping.idle_ms`` is global, so it cuts the belt steppers as well as the
    servos, and for an rc_servo "disable" means a zero-width pulse -- the horn
    loses its signal and swings when it comes back. 255 is FluidNC's "never".
    """
    body = yaml.safe_load(generate_fluidnc_config(cfg))
    assert body["stepping"]["idle_ms"] == 255


def test_an_inexpressible_idle_delay_is_refused_not_truncated(cfg):
    """The field is one byte; 5 s silently became 0.254 s and broke both.

    Truncation here is invisible in the generated file -- it just reads
    ``idle_ms: 254`` -- so the generator has to refuse instead.
    """
    from dataclasses import replace
    greedy = replace(cfg, servo=replace(cfg.servo, idle_disable=True,
                                        idle_disable_after_s=5.0))
    with pytest.raises(ValueError, match="tops out at 254"):
        generate_fluidnc_config(greedy)

    ok = replace(cfg, servo=replace(cfg.servo, idle_disable=True,
                                    idle_disable_after_s=0.2))
    assert yaml.safe_load(generate_fluidnc_config(ok))["stepping"]["idle_ms"] == 200


def test_servo_free_config_drops_the_axes_rather_than_blanking_the_pins(cfg):
    """NO_PIN does not silence a servo -- it bricks the config.

    FluidNC answers an rc_servo with output_pin NO_PIN with "RC Servo disabled:
    No output pin", marks the whole configuration invalid, and then refuses
    every motion command with error:9. Silencing one servo would lock up the
    entire machine, so the axis has to be absent instead (DECISIONS D-034).
    """
    body = yaml.safe_load(generate_fluidnc_config(cfg, servos="none"))
    axes = body["axes"]
    assert cfg.servo.pen.axis.lower() not in axes
    assert cfg.servo.revolver.axis.lower() not in axes
    # No pin is *declared* as NO_PIN. Checking the raw text would fail on the
    # header, which mentions NO_PIN precisely to explain why it is not used.
    def values(node):
        if isinstance(node, dict):
            for v in node.values():
                yield from values(v)
        elif isinstance(node, list):
            for v in node:
                yield from values(v)
        else:
            yield node
    assert "NO_PIN" not in list(values(body))
    # The motion system is untouched: this is for working on belts alone.
    assert "x" in axes and "y" in axes
    assert KINEMATICS_KEYS[DEFAULT_SCHEMA] in body["kinematics"]
    # And it says so, loudly, because pen commands will now fail.
    assert "SERVO AXES REMOVED" in generate_fluidnc_config(cfg, servos="none")

    # Default stays fully populated -- machine.yaml describes the real machine.
    assert cfg.servo.pen.axis.lower() in yaml.safe_load(
        generate_fluidnc_config(cfg))["axes"]


def test_header_tells_the_operator_to_verify(cfg):
    text = generate_fluidnc_config(cfg)
    assert "VERIFY BEFORE FLASHING" in text
    assert "$CD" in text
    for key in VERIFY_KEYS:
        assert key in text


def test_each_schema_spells_the_kinematics_block_its_own_way(cfg):
    """FluidNC names the block after its C++ class and that name has moved.

    3.9.9 logs "Ignored key wall_plotter" and then runs Cartesian without
    reporting a fault, so a wrong spelling here is silently wrong motion --
    verified on the machine, which is why 3.9 is the default.
    """
    for schema, key in KINEMATICS_KEYS.items():
        body = yaml.safe_load(generate_fluidnc_config(cfg, schema))
        assert list(body["kinematics"]) == [key], schema
        # The inner keys never changed; only the block name did.
        assert body["kinematics"][key]["left_anchor_x"] == cfg.geometry.anchor_left[0]
    assert DEFAULT_SCHEMA == "3.9"
    assert KINEMATICS_KEYS["3.9"] == "WallPlotter"


def test_unknown_schema_is_rejected(cfg):
    with pytest.raises(ValueError, match="unknown FluidNC schema"):
        generate_fluidnc_config(cfg, "1.0")


def test_verify_against_controller_accepts_our_own_output(cfg):
    dump = generate_fluidnc_config(cfg, DEFAULT_SCHEMA)
    report = verify_against_controller(cfg, dump, DEFAULT_SCHEMA)
    assert report["ok"], report


def test_verify_against_controller_reports_a_renamed_key(cfg):
    """The exact drift the brief warned about."""
    dump = generate_fluidnc_config(cfg, "3.6")          # older key spelling
    report = verify_against_controller(cfg, dump, "3.7")
    assert not report["ok"]
    assert any("wall_plotter" in k for k in report["missing_keys"])
    assert report["notes"]


def test_verify_against_controller_reports_a_changed_value(cfg):
    dump = generate_fluidnc_config(cfg).replace("left_anchor_x: -100.0",
                                                "left_anchor_x: -95.0")
    report = verify_against_controller(cfg, dump)
    assert not report["ok"]
    assert any(m["key"].endswith("left_anchor_x") for m in report["mismatched"])


def test_verify_against_controller_survives_garbage(cfg):
    assert not verify_against_controller(cfg, "{{{not yaml")["ok"]
    assert not verify_against_controller(cfg, "- a\n- b\n")["ok"]


def test_write_fluidnc_config(cfg, tmp_path):
    path = write_fluidnc_config(cfg, tmp_path / "config.yaml")
    assert path.exists()
    assert yaml.safe_load(path.read_text(encoding="utf-8"))["board"]


# ----------------------------------------------------------------------
# commissioning config
# ----------------------------------------------------------------------

def test_commissioning_config_has_no_kinematics(cfg):
    """A single motor cannot be tested through wallplotter kinematics.

    With the kinematics active, `G0 X10` is converted into *both* belt
    lengths and moves both motors — meaningless when only one is wired.
    Dropping the block makes FluidNC fall back to Cartesian, so X drives the
    left motor directly.
    """
    body = yaml.safe_load(generate_fluidnc_config(cfg, commissioning=True))
    assert "kinematics" not in body
    assert body["axes"]["x"]["steps_per_mm"] == cfg.drive.steps_per_mm_left
    assert body["axes"]["z"]["motor0"]["rc_servo"]["output_pin"]


def test_commissioning_config_says_what_it_is(cfg):
    text = generate_fluidnc_config(cfg, commissioning=True)
    assert "COMMISSIONING" in text
    assert "DO NOT HANG THE GONDOLA" in text
    assert text.isascii(), "the config travels to an ESP32 over serial"
    body = yaml.safe_load(text)
    assert "COMMISSIONING" in body["name"]


def test_commissioning_does_not_leak_into_the_normal_config(cfg):
    normal = generate_fluidnc_config(cfg)
    assert "COMMISSIONING" not in normal
    assert KINEMATICS_KEYS[DEFAULT_SCHEMA] in yaml.safe_load(normal)["kinematics"]


@pytest.mark.parametrize("schema", sorted(SCHEMAS))
def test_commissioning_keeps_pins_unique(cfg, schema):
    pins = collect_pins(yaml.safe_load(
        generate_fluidnc_config(cfg, schema, commissioning=True)))
    assert [p for p, n in Counter(pins).items() if n > 1] == []


def test_write_commissioning_config(cfg, tmp_path):
    path = write_fluidnc_config(cfg, tmp_path / "c.yaml", commissioning=True)
    assert "kinematics" not in yaml.safe_load(path.read_text(encoding="utf-8"))
