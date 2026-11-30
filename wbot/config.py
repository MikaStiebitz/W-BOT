"""Machine configuration for W-BOT (single source of truth: ``config/wbot.yaml``).

Units: millimetres, degrees, seconds, microseconds. Board coordinates:
origin = lower-left corner of the drawing area, X right, Y up.
"""
from __future__ import annotations

from pathlib import Path
from typing import Literal

import numpy as np
import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

XY = tuple[float, float]

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "wbot.yaml"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class Board(_Model):
    width_mm: float = 1500.0
    height_mm: float = 1000.0
    margin_mm: float = 10.0          # keep the pen this far from the board edge ...
    # ... unless a side has its own margin (belts get flat near the anchor line and one belt
    # goes slack in the far bottom corners, see wbot/workspace.py)
    margin_left_mm: float | None = 120.0
    margin_right_mm: float | None = 120.0
    margin_bottom_mm: float | None = None
    margin_top_mm: float | None = 250.0     # gondola V2: belts attach 176 mm above the pen (see wbot/workspace.py)
    # True: the margins above follow the motor positions (they are recomputed whenever the anchors, the pulleys,
    # the gondola or the board size change, see Machine.update_config). Editing a margin by hand switches this off.
    area_auto: bool = True


class Geometry(_Model):
    """Physical belt geometry ("truth"). FluidNC knows only the naive part."""
    anchor_left: XY = (47.0, 1041.0)      # centre of the left pulley (motors clamped to the frame)
    anchor_right: XY = (1453.0, 1041.0)   # centre of the right pulley
    pulley_pitch_radius_mm: float = 12.732  # GT2 40T: 40*2/(2*pi)
    # "tangent": belt leaves the pulley tangentially (+ wrap arc)  -> accurate
    # "naive"  : belt runs to the pulley centre (what FluidNC computes) -> no pre-distortion
    model: Literal["tangent", "naive"] = "tangent"
    # Gondola V2: the belts leave the gondola at two attach points, x = -s (left belt) and +s (right belt)
    # relative to the pen axis and h above the pen tip; the rigid gondola tilts into static equilibrium
    # (wbot/gondola.py). Centre of mass (Fusion model): com_offset_x right of the pen axis, com_height above the
    # pen tip. Known simplification: the CoM sits ~30 mm farther from the board than the belts (out of plane) - ignored.
    attach_half_spacing_mm: float = Field(8.0, ge=0.0)
    attach_height_mm: float = Field(176.0, ge=0.0)
    com_height_mm: float = 33.8
    com_offset_x_mm: float = 1.2
    gondola_tilt: bool = True             # False = attach points keep their position relative to the pen
    gondola_mass_kg: float = Field(0.404, gt=0.0)   # statics only (wbot/workspace.py); 0.345..0.465 depending on fill
    # Calibration correction of the attach vector (pen tip minus attach point, as in the old point model):
    # (0, 0) = exactly the nominal geometry above.
    pen_offset_mm: XY = (0.0, 0.0)
    belt_scale_left: float = 1.0          # real belt mm per firmware belt mm
    belt_scale_right: float = 1.0


class Drive(_Model):
    motor_steps_per_rev: int = 200
    microsteps: int = 16
    pulley_teeth: int = 40
    belt_pitch_mm: float = 2.0
    invert_left: bool = False
    invert_right: bool = False

    @property
    def steps_per_mm(self) -> float:
        return self.motor_steps_per_rev * self.microsteps / (self.pulley_teeth * self.belt_pitch_mm)


class Firmware(_Model):
    """What the FluidNC config contains (the naive model it runs)."""
    # None -> same as geometry anchors.
    anchor_left: XY | None = None
    anchor_right: XY | None = None
    segment_length_mm: float = 1.0
    max_rate_mm_min: float = 3000.0
    # Position FluidNC reports right after boot, before the host told it anything.
    # Only used by the simulator and as a hint; the real value is read from `?`.
    boot_position: XY = (0.0, 0.0)
    # Where the pen must hang when the board is powered up. FluidNC's origin (0,0) IS this
    # point: unless anchor_left/right are set explicitly, the firmware anchors are the true
    # anchors minus boot_physical. (0,0) = board's lower-left corner (the active config).
    boot_physical: XY = (0.0, 0.0)


class Motion(_Model):
    travel_feed_mm_min: float = 3000.0
    draw_feed_mm_min: float = 1500.0
    # Easing in curves: the draw speed drops where the line bends tightly so the hanging gondola does not
    # swing out (sideways acceleration v^2/r <= curve_accel). 0 switches it off.
    curve_accel_mm_s2: float = 40.0
    min_draw_feed_mm_min: float = 300.0
    # The gondola swings after a fast travel move: wait this long before the pen goes down.
    settle_after_travel_s: float = 0.3
    # Belts flatter than this tilt and swing the gondola: no target may make a belt flatter (hard limit in
    # goto, jog and the job check), and the automatic drawing area keeps both belts at least this steep.
    min_belt_angle_deg: float = 0.0          # 0 = off; this machine: 12
    jog_feed_mm_min: float = 3000.0
    acceleration_mm_s2: float = 250.0
    junction_deviation_mm: float = 0.05
    park_position: XY = (750.0, 700.0)
    # After a drawing the gondola parks next to it (left/right/above/below) instead of on top of it;
    # park_position is used when it already leaves the drawing visible. park_max_y_mm caps how high
    # it may park (the upper part of the area can be less steady); None = top of the area.
    park_beside_drawing: bool = True
    park_clearance_mm: float = 30.0
    park_max_y_mm: float | None = None
    # Pre-distortion: maximum deviation between the true straight line and the
    # chord FluidNC will actually follow between two pre-distorted vertices.
    predistort_tolerance_mm: float = 0.02
    max_chord_mm: float = 25.0
    min_chord_mm: float = 0.5


class ServoSpec(_Model):
    """One positional RC servo (MG90S) on a FluidNC servo axis.

    pulse_us(angle) = center_us + us_per_deg * (angle + trim_deg)   (angle = mechanical degrees)

    ``trim_deg`` is the zero adjustment: the servo angle (seen from its own 1500 us centre) at which the
    mechanism stands in its middle. It shifts the whole pulse window, so axis 0 - where FluidNC drives
    the servo at power-up - lands on the mechanical middle, not on the servo's electrical centre.
    The firmware pulse window [fw_min_us, fw_max_us] is the hard limit.
    FluidNC maps its axis range [axis_min, axis_min + axis_travel] linearly
    onto that window (axis units are an implementation detail of servo.py).
    """
    axis: Literal["Z", "A"]
    pin: str
    center_us: float = 1500.0
    trim_deg: float = 0.0                 # zero adjustment, see above; fixes a horn that sits a few degrees off
    us_per_deg: float = 1000.0 / 180.0    # MG90S: 1000..2000 us == 180 deg
    min_deg: float
    max_deg: float
    axis_min: float                       # FluidNC axis value at fw_min_us
    axis_travel: float                    # FluidNC axis range (max_travel_mm)
    settle_s: float = 0.30                # wait after a move before anything else
    speed_deg_s: float = 500.0            # MG90S: ~0.1 s / 60 deg -> 600; be conservative

    @model_validator(mode="after")
    def _check(self) -> "ServoSpec":
        if self.min_deg >= self.max_deg:
            raise ValueError("min_deg must be < max_deg")
        if self.us_per_deg <= 0:
            raise ValueError("us_per_deg must be > 0")
        lo, hi = (self.center_us + self.us_per_deg * (self.trim_deg + a) for a in (self.min_deg, self.max_deg))
        if lo < 500.0 or hi > 2500.0:
            raise ValueError(f"the pulse window {lo:.0f}..{hi:.0f} us leaves the servo's 500..2500 us range: "
                             f"reduce the swing ({self.min_deg:g}..{self.max_deg:g} deg), the trim or us_per_deg")
        if abs(self.trim_deg) > 30.0:
            raise ValueError("trim_deg beyond +-30 deg: re-seat the horn on another spline tooth instead")
        # FluidNC drives a servo axis to 0 at power-up (D-032). Axis 0 must therefore be the middle of the
        # mechanism (angle 0), otherwise the servo swings to an end of its window on every boot.
        mid = (self.min_deg + self.max_deg) / 2.0
        boot_deg = self.min_deg + (0.0 - self.axis_min) / self.axis_travel * (self.max_deg - self.min_deg)
        if abs(boot_deg) > 1.0:
            raise ValueError(
                f"axis {self.axis}: axis value 0 (power-up position) is {boot_deg:.1f} deg, not the middle; "
                f"set axis_min = -axis_travel/2 (= {-self.axis_travel / 2:g}) for the window {self.min_deg:g}..{self.max_deg:g}"
                if abs(mid) < 1e-6 else
                f"axis {self.axis}: axis value 0 (power-up position) is {boot_deg:.1f} deg, not 0")
        return self


class PenServo(ServoSpec):
    axis: Literal["Z", "A"] = "Z"
    pin: str = "gpio.4"
    min_deg: float = -44.0
    max_deg: float = 44.0
    axis_min: float = -44.0
    axis_travel: float = 88.0
    up_deg: float = 44.0
    down_deg: float = -44.0


class RevolverServo(ServoSpec):
    axis: Literal["Z", "A"] = "A"
    pin: str = "gpio.32"
    min_deg: float = -66.0
    max_deg: float = 66.0
    axis_min: float = -66.0               # axis 0 = middle slot = power-up position (D-032)
    axis_travel: float = 132.0
    slots_deg: list[float] = Field(default_factory=lambda: [-60.0, 0.0, 60.0])
    enabled: bool = True                   # False -> no A axis in the firmware config


class Servos(_Model):
    pen: PenServo = Field(default_factory=PenServo)
    revolver: RevolverServo = Field(default_factory=RevolverServo)


class Color(_Model):
    name: str
    hex: str = "#000000"
    width_mm: float = Field(2.0, gt=0.0, le=20.0)    # line width the pen draws (preview, hatching)


class Serial(_Model):
    port: str | None = "COM3"
    baudrate: int = 115200
    rx_buffer_bytes: int = 127


class Wifi(_Model):
    """FluidNC over WiFi. No authentication exists on these ports - trusted LAN only."""
    host: str = "fluidnc.local"
    last_ip: str | None = None             # fallback when `host` (mDNS name) does not resolve; set by `wbot wifi-ip --save`
    port: int | None = None                # None: 23 (telnet) / 81 (websocket)
    protocol: Literal["telnet", "websocket"] = "telnet"

    @property
    def effective_port(self) -> int:
        return self.port or {"telnet": 23, "websocket": 81}[self.protocol]


class Connection(_Model):
    transport: Literal["serial", "sim", "wifi"] = "sim"
    serial: Serial = Field(default_factory=Serial)
    wifi: Wifi = Field(default_factory=Wifi)
    status_poll_hz: float = 10.0


class Api(_Model):
    host: str = "127.0.0.1"
    port: int = 8000


class Mcp(_Model):
    """AI control via MCP (wbot/mcp_server.py). Read live on every tool call."""
    enabled: bool = True                  # False: /mcp answers 503, the stdio server only offers emergency_stop
    allow_motion: bool = True             # False = read-only/preview-only kill switch (nothing moves)
    max_strokes: int = Field(2000, ge=1)
    max_points: int = Field(200000, ge=1)
    require_confirm_real_hardware: bool = False   # True: drawing on a serial/wifi board needs confirm=true


class Config(_Model):
    version: int = 2
    board: Board = Field(default_factory=Board)
    geometry: Geometry = Field(default_factory=Geometry)
    drive: Drive = Field(default_factory=Drive)
    firmware: Firmware = Field(default_factory=Firmware)
    motion: Motion = Field(default_factory=Motion)
    servos: Servos = Field(default_factory=Servos)
    colors: list[Color] = Field(default_factory=lambda: [
        Color(name="black", hex="#111111"),
        Color(name="red", hex="#d32f2f"),
        Color(name="blue", hex="#1565c0"),
    ])
    connection: Connection = Field(default_factory=Connection)
    api: Api = Field(default_factory=Api)
    mcp: Mcp = Field(default_factory=Mcp)

    @field_validator("colors")
    @classmethod
    def _three_colors(cls, v: list[Color]) -> list[Color]:
        if not 1 <= len(v) <= 3:
            raise ValueError("1..3 colours")
        legacy = {"schwarz": "black", "rot": "red", "blau": "blue", "gruen": "green", "grün": "green", "gelb": "yellow"}
        for c in v:                                   # configs saved by older versions carry German names
            c.name = legacy.get(c.name.strip().lower(), c.name)
        return v

    @model_validator(mode="after")
    def _consistency(self) -> "Config":
        pen, rev = self.servos.pen, self.servos.revolver
        if not (pen.min_deg <= pen.down_deg <= pen.max_deg and pen.min_deg <= pen.up_deg <= pen.max_deg):
            raise ValueError("pen up/down angle outside the pen servo limits")
        if pen.axis == rev.axis:
            raise ValueError("pen and revolver cannot share a firmware axis")
        for s in rev.slots_deg:
            if not rev.min_deg <= s <= rev.max_deg:
                raise ValueError("revolver slot outside servo limits")
        if len(rev.slots_deg) != len(self.colors):
            raise ValueError("number of revolver slots must equal number of colours")
        g = self.geometry
        if not (g.anchor_left[0] < g.anchor_right[0]):
            raise ValueError("anchor_left must be left of anchor_right")
        if g.gondola_tilt and g.attach_half_spacing_mm > 0 and g.com_height_mm >= g.attach_height_mm:
            raise ValueError("com_height_mm must be below attach_height_mm (otherwise the gondola is unstable)")
        return self

    # --- derived -----------------------------------------------------------
    @property
    def fw_anchor_left(self) -> XY:
        if self.firmware.anchor_left:
            return self.firmware.anchor_left
        a, b = self.geometry.anchor_left, self.firmware.boot_physical
        return (a[0] - b[0], a[1] - b[1])

    @property
    def fw_anchor_right(self) -> XY:
        if self.firmware.anchor_right:
            return self.firmware.anchor_right
        a, b = self.geometry.anchor_right, self.firmware.boot_physical
        return (a[0] - b[0], a[1] - b[1])

    @property
    def steps_per_mm(self) -> float:
        return self.drive.steps_per_mm

    def belt_angles(self, pens) -> np.ndarray:
        """(N, 2) angle of the left / right belt above horizontal in degrees (belts end at the attach points)."""
        g = self.geometry
        p = np.asarray(pens, float).reshape(-1, 2)
        out = []
        for a, sx in ((g.anchor_left, -g.attach_half_spacing_mm), (g.anchor_right, g.attach_half_spacing_mm)):
            dx = np.abs(a[0] - (p[:, 0] + sx))
            dy = a[1] - (p[:, 1] + g.attach_height_mm)
            out.append(np.degrees(np.arctan2(dy, dx)))
        return np.column_stack(out)

    def belts_steep_enough(self, pens) -> np.ndarray:
        """Per point: both belts at least ``motion.min_belt_angle_deg`` steep (else the gondola tilts and swings)."""
        return self.belt_angles(pens).min(axis=1) >= self.motion.min_belt_angle_deg - 1e-9

    def safe_rect(self) -> tuple[float, float, float, float]:
        """(xmin, ymin, xmax, ymax) the *pen* may reach.

        The margins, and with ``motion.min_belt_angle_deg`` set the top comes down so far that no belt gets
        flatter than that anywhere in the rectangle (lowest at the far corner of each belt). Everything that
        uses this rectangle (patterns, calibration grid, clipping, checks) then stays where the gondola hangs
        steadily."""
        l, b, r, t = self.board_margins()
        x0, y0, x1, y1 = l, b, self.board.width_mm - r, self.board.height_mm - t
        th = self.motion.min_belt_angle_deg
        if th > 0:
            g, k = self.geometry, float(np.tan(np.radians(th)))
            s, h = g.attach_half_spacing_mm, g.attach_height_mm
            far_l = max(abs(g.anchor_left[0] - (x - s)) for x in (x0, x1))
            far_r = max(abs(g.anchor_right[0] - (x + s)) for x in (x0, x1))
            top = min(g.anchor_left[1] - h - k * far_l, g.anchor_right[1] - h - k * far_r)
            y1 = max(min(y1, top - 1e-6), y0)
        return (x0, y0, x1, y1)

    def board_margins(self) -> tuple[float, float, float, float]:
        """(left, bottom, right, top) margins in mm."""
        b = self.board
        pick = lambda v: b.margin_mm if v is None else v      # noqa: E731
        return (pick(b.margin_left_mm), pick(b.margin_bottom_mm),
                pick(b.margin_right_mm), pick(b.margin_top_mm))


def load_config(path: str | Path | None = None) -> Config:
    p = Path(path) if path else DEFAULT_CONFIG_PATH
    if not p.exists():
        return Config()
    data = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    return Config.model_validate(data)


def dump_config(cfg: Config) -> str:
    return yaml.safe_dump(cfg.model_dump(mode="json"), sort_keys=False, allow_unicode=True)


def save_config(cfg: Config, path: str | Path | None = None) -> None:
    p = Path(path) if path else DEFAULT_CONFIG_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(dump_config(cfg), encoding="utf-8")


def deep_update(cfg: Config, patch: dict) -> Config:
    """Return a new Config with ``patch`` (nested dict) merged in and re-validated."""
    def merge(a: dict, b: dict) -> dict:
        out = dict(a)
        for k, v in b.items():
            out[k] = merge(a[k], v) if isinstance(v, dict) and isinstance(a.get(k), dict) else v
        return out
    return Config.model_validate(merge(cfg.model_dump(mode="python"), patch))


def pitch_radius_mm(teeth: int | float, belt_pitch_mm: float) -> float:
    """Pitch radius of a toothed pulley (GT2 20T: 6.366 mm, 40T: 12.732 mm)."""
    return teeth * belt_pitch_mm / (2.0 * 3.141592653589793)


def derive_patch(cfg: Config, patch: dict) -> dict:
    """``patch`` plus what follows from it.

    * New pulley (teeth / belt pitch) without an explicit radius: the pitch radius follows, otherwise the host
      would pre-distort for the old pulley while the firmware steps for the new one.
    * A hand-edited margin (without ``area_auto`` in the same patch) switches the automatic drawing area off.
    """
    out = {k: (dict(v) if isinstance(v, dict) else v) for k, v in patch.items()}
    drive = out.get("drive") or {}
    geo = out.get("geometry") or {}
    if ("pulley_teeth" in drive or "belt_pitch_mm" in drive) and "pulley_pitch_radius_mm" not in geo:
        teeth = drive.get("pulley_teeth", cfg.drive.pulley_teeth)
        pitch = drive.get("belt_pitch_mm", cfg.drive.belt_pitch_mm)
        if teeth and pitch and (teeth, pitch) != (cfg.drive.pulley_teeth, cfg.drive.belt_pitch_mm):
            out["geometry"] = {**geo, "pulley_pitch_radius_mm": round(pitch_radius_mm(teeth, pitch), 4)}
    board = out.get("board") or {}
    if any(k.startswith("margin_") for k in board) and "area_auto" not in board:
        out["board"] = {**board, "area_auto": False}
    return out


# What changes the usable area (see wbot.drawarea): the margins are recomputed when one of these changes.
_AREA_GEOMETRY = ("anchor_left", "anchor_right", "pulley_pitch_radius_mm", "model", "attach_half_spacing_mm",
                  "attach_height_mm", "com_height_mm", "com_offset_x_mm", "gondola_tilt", "gondola_mass_kg",
                  "pen_offset_mm")


def area_inputs(cfg: Config) -> tuple:
    g = cfg.geometry
    return (tuple(getattr(g, k) for k in _AREA_GEOMETRY), cfg.board.width_mm, cfg.board.height_mm)


__all__ = ["Config", "load_config", "save_config", "dump_config", "deep_update", "derive_patch", "area_inputs",
           "pitch_radius_mm", "DEFAULT_CONFIG_PATH"]
