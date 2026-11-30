# DECISIONS

Every assumption, every deviation from the brief, and every place where a
documented interface had to be verified rather than trusted.

The brief (section 10) asks that a requirement colliding with reality is
reported rather than silently changed. Those cases are marked **DEVIATION**.

---

## D-001 — FluidNC computes the kinematics; we work in cartesian millimetres

**Decision.** The host never commands belt lengths. It sends `G1 X… Y…` and
FluidNC's `wallplotter` kinematics converts. Our own kinematics
(`core/kinematics.py`) exists for the simulator, the preview, the safe area and
the calibration solver.

**Why.** Commanding belt lengths directly would put the interpolation, the
segmentation and the acceleration planning on the host over a serial link with
no flow-control guarantees. It also means a lost packet becomes a lost
position. This is the architecture the brief specifies (section 4) and it is
the right one.

---

## D-002 — The tangent belt model, and why the wrap term is the part that matters

**Decision.** `TangentKinematics` implements

```
L(P) = sqrt(D² − r²) + r·(π − α − β) + const
      \_____________/   \_____________/
       free tangent      pulley wrap
```

with `α = atan2(v_y, v_x)`, `β = arccos(r/D)`, `v = P − A`. The right pulley is
the mirror image, so `α` is replaced by `wrap_to_pi(π − α)`.

**Measured, not assumed.** On this machine's geometry:

| term | magnitude |
|---|---|
| `sqrt(D²−r²)` vs `D` at D = 1000 mm | **0.08 mm** — negligible |
| wrap term variation across the board | **16.3 mm** of belt |
| resulting position error if ignored | up to **13.4 mm** |

The brief estimated ≈ 9 mm; the measured figure is 13.4 mm. Either way the
conclusion is the same: the wrap term is the whole story and the
`sqrt(D²−r²)` correction is noise. `tests/test_kinematics.py` asserts the wrap
term spans > 10 mm, so it cannot be quietly dropped in a refactor.

**Derivation** is in the `core/kinematics.py` module docstring. The analytic
Jacobian is verified against finite differences in the tests.

---

## D-003 — Forward kinematics for the tangent model is a Newton solve

**Decision.** No closed form exists, so `forward_many` seeds from the naive
circle-circle intersection and runs Newton with the analytic Jacobian and a
trust region of 5 % of the anchor span.

**Verified.** Round-trip error over the whole board is < 1e-11 mm, four orders
of magnitude inside the 0.01 mm the brief asks for. Non-convergence raises
rather than returning a plausible-looking wrong point.

---

## D-004 — Pre-compensation is off by default

**Decision.** `geometry.precompensate: false` in `machine.yaml`.

**Why.** The brief is explicit: "Ob die Korrektur nötig ist, entscheidet die
Kalibriermessung, nicht die Theorie." The calibration solver fits both belt
models and picks the one with the lower residual. Until it has run on the real
machine, turning pre-distortion on would be applying a correction whose sign
and size nobody has measured.

The mechanism is implemented and tested; it is one config flag away.
`precompensate(P) = naive_forward(tangent_inverse(P))`, anchored at a reference
point where the correction is exactly zero so it cannot introduce a global
offset.

---

## D-005 — Travels use `G1` with an explicit feedrate, not `G0`

**DEVIATION** from the obvious reading of "Eilgang".

**Why.** `G0` runs at whatever `max_rate_mm_per_min` the firmware config holds.
That would make every duration estimate a guess, and would make the pendulum
behaviour depend on a number stored on the ESP32 rather than in
`machine.yaml`. With `G1 F3000` the planner, the simulator and the machine all
agree. The two feedrates from the brief (3000 / 1500 mm/min) are honoured
exactly; only the G-word differs.

---

## D-006 — The revolver axis is shifted to 30 / 90 / 150

**DEVIATION** from the literal −60 / 0 / +60 in the brief.

**Why.** FluidNC axes cannot travel to negative coordinates without homing, and
this machine has no limit switches on the servo axes. The three positions are
therefore mapped onto a 0…180 axis, shifted by +90°: **30 / 90 / 150**. The
mechanical angles are unchanged — only the coordinate origin moves.

All three values are in `servo.revolver.positions` and are set by the
calibration wizard's servo tuner.

---

## D-007 — Servo idle-disable is a firmware setting, not a G-code command

**DEVIATION**, reported rather than guessed.

The brief asks for the PWM to be switched off when idle so the MG90S do not
buzz and heat. There is **no portable G-code** for this. What exists:

* firmware side: `stepping.idle_ms` in the generated FluidNC config, set from
  `servo.idle_disable_after_s`. This is the mechanism actually used.
* host side: `servo.idle_disable_gcode` in `machine.yaml`, empty by default. If
  a particular FluidNC build accepts an explicit command, put it there and it
  is appended to every job.

Rather than invent an `M18`/`$MD` that may not exist on the installed build,
the hook is provided and left empty.

---

## D-008 — No homing, no firmware soft limits

**Decision.** The generated FluidNC config sets `must_home: false`,
`homing.cycle: 0` and `soft_limits: false` on every axis.

**Why.** The machine has no limit switches. Enabling firmware soft limits
without a trustworthy machine zero would produce alarms at arbitrary moments —
which on a wall plotter means a lost position mid-drawing. **The safe area is
enforced entirely on the host**, before any coordinate is generated, and is
checked again in the G-code writer. Nothing reaches the controller that has not
passed `SafeArea.contains`.

---

## D-009 — FluidNC config generation is versioned, and verification is mechanical

**The brief's warning was correct.** The `wallplotter` keys have moved between
FluidNC releases.

`driver/fluidnc_config.py` therefore holds one generator per firmware
generation (`SCHEMAS`, currently `3.7` and `3.6`, which differ in
`kinematics.wall_plotter` vs `kinematics.wallplotter`). The generated file
carries a header listing the keys to check, and
`verify_against_controller(cfg, dump)` diffs a `$CD` dump against what we would
generate, so the check is a command rather than a memory exercise.

**Open, and honestly so:** the exact key names for schema 3.7 have been written
from the FluidNC documentation, not verified against this machine's firmware.
Run `wbbot fluidnc-config` and compare with `$CD` **before flashing**. If they
differ, add a schema — do not edit the generated file.

The same discipline turned out to be needed for the **MCP SDK**: version 2.0
replaced the `@server.list_tools()` decorators with `on_list_tools` /
`on_call_tool` constructor arguments. `build_server` supports both and detects
which by inspecting the constructor signature.

---

## D-010 — The path optimiser is native, with vpype optional

**DEVIATION** from "nutze vpype als Bibliothek".

**Why.**

1. Our optimiser must keep **colour blocks contiguous** so the revolver changes
   at most `n_colours − 1` times. `vpype`'s `linesort` has no concept of that.
2. It must **report** what it dropped rather than silently discard, because the
   brief requires that nothing is lost without saying so (section 6).
3. It must report safe-area violations rather than clip.

`paths/optimize.py` implements simplification, endpoint merging, greedy
nearest-neighbour ordering and 2-opt with orientation flipping under a
wall-clock budget — measured at > 20 % travel reduction on scattered input.
`vpype` remains an optional extra (`pip install wbbot[paths]`) and
`vpype_available()` reports whether it is present.

---

## D-011 — Canny edges are traced as a graph, not with `findContours`

**DEVIATION** from "Canny + findContours".

**Why.** `findContours` traces the *boundary of a filled region*. Given a Canny
edge map — one pixel wide — it walks up one side of every edge and back down
the other, so **every line is drawn twice**: double the plotting time and a
visibly fattened stroke.

So the tracers pick the right primitive for their input:

| mode | input | primitive |
|---|---|---|
| `contours` | Canny edges (1 px wide) | 8-connected graph walk |
| `bitmap` | thresholded regions | `findContours` — correct use |
| `centerline` | skeletonised strokes | graph walk |

`tests/test_imaging.py::test_trace_thin_mask_follows_a_line_once` pins this: a
160 px line must trace to ~159 mm of path, not ~320.

---

## D-012 — Colour separation runs in CIELab, with exclusive marker assignment

**Decision.** k-means in Lab, then clusters are assigned to markers **greedily
and exclusively** — each marker used at most once.

**Correction to a plausible-sounding claim.** It is tempting to justify Lab by
saying "mid-grey is closer to black than to red, which RGB gets wrong". That is
false: in Lab, mid-grey (L=137) is *closer* to this red (L=120) than to black
(L=12), because Lab separates lightness from chroma and does not weight them.

The real justification is narrower and true: Euclidean distance in Lab
approximates perceived colour difference (CIE76 ΔE), whereas RGB distance is
dominated by whichever channel is largest. The exclusive assignment is what
actually prevents a three-colour image collapsing onto one pen.

---

## D-013 — LaTeX: outline first, single-stroke offered, skeleton available

The brief is right that renderers produce outlines. All three are implemented:

| mode | what it is | when |
|---|---|---|
| `outline` (default) | matplotlib mathtext glyph outlines | ≥ 25 mm — looks properly typeset |
| `stroke` | LaTeX flattened to a linear expression, drawn in the single-stroke font | any size; fastest to plot |
| `skeleton` | outline rasterised and thinned to centrelines | small sizes where outline would fill in |

`outline` warns when asked for text below 15 mm, because a 2 mm marker fills in
the counters at that size.

The `stroke` converter does proper **brace matching**, not a regex — `\frac`
nests (`\frac{\sqrt{x}}{2}`), and `[^{}]*` mismatches it silently.

---

## D-014 — Expression evaluation is defended in two independent layers

The brief says "kein `eval`". SymPy's own documentation warns that `sympify`
is *not* safe on hostile input, so "use SymPy" is not by itself an answer.

1. **Lexical whitelist.** The raw string is tokenised with Python's `tokenize`
   and every NAME is checked against an allow-list. Attribute access, dunders,
   string literals, keywords and unknown identifiers are rejected *before* a
   parser sees them.
2. **Restricted parse.** Only then does `parse_expr` run, with an explicit
   namespace containing nothing but the whitelisted symbols.

SymPy's `auto_number` transformation emits `Integer(2)` / `Float(…)`, so those
constructors are in the namespace. That does not widen the surface: layer 1
rejects those names in user input, so they can only appear because SymPy just
inserted them.

---

## D-015 — Live drawing: jog for following, short `G1` for drawing

**Decision.** Two different mechanisms, because the two modes have opposite
requirements.

* **Following** (button up): the target changes constantly, so queued moves are
  stale on arrival. Every update is `0x85` (jog cancel) followed by a fresh
  `$J=`. Jog cancel flushes only jog motion and empties the planner
  immediately — this is the primitive the whole mode depends on.
* **Drawing** (button down): every point matters. Short `G1` segments stream
  with a deliberately **shallow** queue (2–4 blocks). A deep planner buffer
  would be smoother and would put the pen a second behind the mouse.

**Measured:** median command latency stays under the 150 ms target, asserted in
`tests/test_live.py::test_measured_latency_stays_under_the_target`.

**Undo does not exist**, and the UI says so instead of offering a button that
only edits the preview.

---

## D-016 — Leaving the safe area lifts the pen; the boundary is never drawn along

When the live cursor leaves the reachable region, the gondola stops at the
nearest safe point **with the pen up**. Clamping silently would draw a false
line along the safe-area boundary — a stroke the user never asked for.

---

## D-017 — Progress is measured in planned time, not line count

A traced photo has strokes differing in length by two orders of magnitude. A
line-count percentage sits at 90 % for half the job. The G-code writer runs the
trapezoidal planner once and attaches a duration to every line, so progress and
ETA reflect seconds.

---

## D-018 — Cancel decelerates before it flushes

`cancel()` sends feed-hold (`!`), waits for the controller to report `Hold`,
*then* soft-resets (`0x18`). Resetting while moving is what makes FluidNC raise
`ALARM:3` and forget its position.

Flushing the planner makes the in-flight lines unacknowledgeable, so the
streamer raises. That is the *expected* outcome of a deliberate stop and is not
surfaced as an error — regression-tested in
`test_cancelling_is_not_reported_as_an_error`.

---

## D-019 — A dropped link during motion is an E-stop, never a pause

If the transport dies while the machine is moving, the state goes to `estop`,
not `disconnected`. There is no safe way to "resume" a job whose position is
unknown. The watchdog (no status report for `watchdog_timeout_s`) does the same
for a controller that stops answering while the socket stays open.

The transport and the reader loop both notice a dead link, so the notification
is made idempotent — otherwise the second one downgraded the E-stop back to a
plain disconnect.

---

## D-020 — The safe area answers twice: exactly, and conservatively

* `SafeArea.contains(p)` — the exact constraint evaluation. Every path
  validation uses this.
* `SafeArea.polygon` — a rasterised approximation for the UI overlay and for
  fitting artwork. A grid cell is included only when **all four corners** pass,
  so the polygon is a strict subset of the true region and can never claim
  something is safe that `contains` would reject.

Fitting verifies the transformed points against `contains` and bisects the
scale if anything is still outside, because the safe area is a polygon and its
bounding box is not.

**Measured on this geometry:** 96.7 % of the board is usable, error
amplification stays between 1.00 and 1.86, and the minimum belt tension is
0.32 N in the bottom corners.

---

## D-021 — Numpy scalars are normalised at every persistence boundary

`yaml.safe_dump` raises on `np.float64`, and the failure surfaces at the worst
possible moment: when the user finally clicks "save calibration" after twenty
tape measurements. Values are coerced to plain Python floats in
`CalibrationMeasurement.__post_init__` and again in `config.to_plain()` before
writing.

---

## D-022 — Camera read-back uses adaptive thresholding, and admits its blind spot

A whiteboard photographed under room lighting has a strong brightness gradient;
a fixed threshold turns the darker half of an empty board into "ink". Adaptive
thresholding fixes that, but it compares each pixel to its neighbourhood and
therefore **cannot distinguish a uniformly dark frame from a uniformly bright
one**.

Rather than hide this, `read_board` detects the case (low mean level, near-zero
detected coverage) and says so in `notes`, recommending `adaptive=False` with an
explicit threshold. A lens cap should not read as "the board is empty".

---

## Open items for first hardware contact

1. **Verify the FluidNC keys** against `$CD` (D-009). This is the one place
   where generated output has not been checked against the real firmware.
2. **Verify the DLC32 stepper pin map.** The generated config uses the standard
   MKS DLC32 V2.1 I2S pins (`I2SO.1/2` and `I2SO.5/6`). Confirm against the
   board revision in hand.
3. **Run the calibration** and let the solver choose the belt model (D-004).
   Only then decide whether to enable pre-compensation.
4. **Tune the servos** before the first real drawing: the pen must touch, not
   press.

---

## D-023 — The AMS magazine owns the runtime marker truth

`machine.yaml` keeps build-time defaults; `wbbot/ams.py` owns what is loaded
*right now* and persists it to `config/ams.yaml`. Everything downstream reads
from the magazine: colour separation targets the slot colours, previews render
with them, the MCP board info reports them, and the UI edits them.

A **disabled slot is an empty bay**: separation runs onto the remaining
markers only (via `slot_indices`, which tags layers with real revolver
positions), and selecting the bay is refused. The last enabled slot cannot be
disabled — a plotter with zero markers is not a state worth representing.

Cluster→marker assignment gained a `chroma_weight` (the API uses 1.4): the
a/b channels weigh more than lightness, so "nearest marker" prefers matching
the hue — red ink onto the red pen even when a blue happens to be closer in
brightness.

## D-024 — Live drawing is an asynchronous stroke queue

The original cursor-follow mode tied the pen to the mouse, so you could only
draw as fast as the machine moves. The sketch queue (`live/sketch.py`)
decouples them: strokes are captured in the browser at full speed — each with
its own marker colour — queued, and a worker draws them in FIFO order,
rotating the revolver between strokes when the colour changes. You can sketch
a whole picture ahead; the plotter catches up on its own time.

Two decisions worth recording:

* **"done" means ink, not acknowledged.** The streamer's acks only say the
  planner accepted the lines; the gondola is still moving. The worker waits
  for the controller to go idle before marking a stroke done, so the UI's
  "solid = already drawn" is actually true, and an alarm mid-stroke is
  attributed to the stroke that caused it.
* **Clear drops only what is still queued.** The stroke being drawn finishes —
  interrupting it mid-line would leave a worse mark than completing it.

The cursor-follow session remains available over the API; the UI uses the
queue.

## D-025 — Corner calibration: four corners, anchors only

The quick alternative to the measured pattern: jog the gondola until the pen
tip sits exactly on each physical board corner (the UI provides a jog pad,
arrow keys and step sizes; corner mode uses a margin-0 safe area because the
corners sit inside the normal 10 mm margin), record what the machine
*believes* its position is, and fit from the four discrepancies.

Four corners give eight residuals, so only the **anchor positions** are
fitted; steps/mm, belt zero and pen offset are frozen — with four points they
are degenerate with the anchors and would soak up the signal (the pen offset
folds into the anchors, which is acceptable for a quick calibration). The
result carries an explicit warning saying exactly that, and the measured
pattern remains the full 10-parameter fit.

Verified in tests with a closed-form inverse: for a machine with shifted
anchors, the position the firmware believes when the pen is at corner ``C`` is
``naive_forward(true_inverse(C))`` — the solver recovers the true anchors from
those four points to better than 0.5 mm.

## D-026 — Palette layers are filled regions, not edge maps

A palette layer *is* a region of one colour, and its mask is that region —
so the pipeline outlines the mask directly (`trace_filled_regions`) and
hatch-fills the interior at a fixed pitch, instead of running Canny over a
flat area. A red disc comes out as a red disc rather than a thin red ring.
`fill_regions: false` restores outlines only.

Also new: `WBBOT_SIM_TIMESCALE` speeds the API server's simulator up for
development (60 = sixty times real time). It has no effect on real transports.

## D-027 — The board shipped with MKS stock firmware, not FluidNC

First contact with the real controller, 2026-08-07. `$I` answered:

```
[PRODUCER:MKS DLC32]  [V2.2.6(8M.H35.20241121)]  [VER:1.1h.2024112101:]
[MSG:Using machine:MKS DLC32]
```

That is the MKS factory firmware — a Grbl-ESP32 derivative speaking the Grbl
1.1h protocol with a compiled-in machine definition. No `config.yaml`, no
`$CD`, no wallplotter kinematics, three axes, and `$32=1` (laser mode). The
whole project assumes FluidNC, so this was not a configuration gap but a
different firmware.

Convenient side effect: stock firmware is plain Cartesian, so `X` drives the
left motor directly. The bench test of the X stepper ran on it unmodified —
`$100=100` steps/mm makes 32 mm exactly one revolution at 1/16 — which is
what the commissioning config (D-023) was built to achieve.

**Flashed FluidNC v3.9.9**, not the newer v4.0.4. 4.0 is a major bump whose
key names we have not verified, and it was two days old; 3.9.9 is the mature
end of the 3.x line and matches the schemas we already had. The stock 8 MB
image is backed up at `backup/mks-dlc32-stock-v2.2.6-8M.bin` so this is
reversible.

## D-028 — Getting a DLC32 V2.1 into download mode

Two hours of the flash went into this, so it is written down.

The board has **no BOOT or EN buttons** and its auto-download circuit does not
reach GPIO0. Measured across 20+ reset variants (both DTR/RTS polarities,
hold times to 2 s): EN is pullable, but the ROM reports `boot:0x13`
(`SPI_FAST_FLASH_BOOT`) every time. Bit `0x10` of that value is GPIO0, and it
never cleared.

What actually works:

1. **Ground GPIO0 externally.** It is exposed as `SDA` on the I2C header —
   `# SDA 0 / SCL 4` in the official DLC32 config. `SCL` is gpio.4 and useless
   here. Jumper `SDA`–`GND` and leave it in for the whole flash.
2. **GPIO0 low alone is not enough.** That yields `boot:0xb`
   (`HSPI_FLASH_BOOT`); the ESP32 also wants GPIO2 low. On this board GPIO2 is
   what DTR actually reaches — asserting DTR flips bit `0x08`, which is why
   the ordinary classic reset sequence is right once GPIO0 is jumpered.
3. **24 V must be on.** The USB/CH340 is powered from the 24 V rail, not the
   USB bus: with the supply off the board does not enumerate at all.
4. **921600 baud drops mid-transfer** on this CH340 ("Serial data stream
   stopped"). 460800 is stable; the flasher steps down automatically.

Pulling the stepper drivers and motors changed nothing, contrary to the
common advice — recorded because it cost time.

## D-029 — FluidNC names the kinematics block after its C++ class

The brief warned that these keys drift between releases. They do, and the
failure is silent. FluidNC 3.9.9 answered our 3.7-style config with

```
[MSG:ERR: Ignored key wall_plotter]
[MSG:INFO: Kinematic system: Cartesian]
```

and then ran happily as a Cartesian machine. Nothing else in the boot log
complained; a machine configured this way accepts every command and puts
every coordinate in the wrong place.

The registered name is `WallPlotter`, taken from
`KinematicsFactory::InstanceBuilder<WallPlotter> registration("WallPlotter")`
in the v3.9.9 source. The inner keys (`left_axis`, `left_anchor_x`, …) never
changed. `SCHEMAS` gained a `3.9` entry and it is now the default;
`KINEMATICS_KEYS` holds one spelling per release line and `verify_keys()`
derives the `$CD` comparison from the schema instead of a hardcoded literal.
The CLI's `--schema` default followed a stale `"3.7"` literal and now tracks
`DEFAULT_SCHEMA`.

Same source confirms D-002's premise: `WallPlotter::transform_cartesian_to_motors`
computes `hypot(dx, dy)` per belt, so the firmware really does use the naive
model and the tangent correction belongs on the host side.

**Also fixed: the `i2so` block was missing entirely.** We declared
`I2S_STATIC` and used `I2SO.n` pins without ever naming the three GPIOs that
clock the shift register (`gpio.16`/`gpio.21`/`gpio.17`). FluidNC would have
fallen back to defaults for another board — config loads, no error, motors
never move. Verified against `official/MKS_DLC32_21_XYZ.yaml` and confirmed in
the boot log: `I2SO BCK:gpio.16 WS:gpio.17 DATA:gpio.21`.

Current state: config uploaded over XMODEM (`$Xmodem/Receive=config.yaml`),
boot log clean, `Kinematic system: WallPlotter`, four axes, `Idle`.

## D-030 — Servo axes need `positive_direction: false`, or nothing moves

Found with a real MG90S on the TTL connector (signal `gpio.32`, 5 V and GND
taken from the X− endstop header — the TTL connector itself carries 12/24 V).

FluidNC turns an axis position into a pulse width in `RcServo::set_location`:

```cpp
servo_pulse_len = mapConstrain(servo_pos,
    limitsMinPosition(axis), limitsMaxPosition(axis),
    _min_pulse_cnt, _max_pulse_cnt);
```

and `Limits.cpp` derives those bounds as

```cpp
return (!homing || homing->_positiveDirection) ? mpos - maxtravel : mpos;
```

`positive_direction` defaults to **true**, so a servo axis declared with
`max_travel_mm: 180` lands on `(-180, 0)`. Every angle wbbot sends is positive
— pen `0`/`20`, revolver `30`/`90`/`150` — so `mapConstrain` clamps all of
them to the same 2000 µs endpoint. Neither servo would ever have moved.

The failure is invisible from the host: the controller accepts the move,
reports `MPos` at the commanded angle, and returns `ok`. Only the pulse width
is wrong, and nothing reports pulse widths. The boot log is the only place it
shows: `Axis A (-180.000,0.000)`.

Fixed in the generator, not in `machine.yaml`: `_SERVO_HOMING` sets
`positive_direction: false` for both servo axes, giving `(0, 180)`. Confirmed
on the machine — the boot log now reads `Axis Z (0.000,180.000)` and
`Axis A (0.000,180.000)`, and the slot angles map to 1167 / 1500 / 1833 µs as
intended.

This also corrects the premise recorded in D-006 and repeated in
`machine.yaml`: the claim was that FluidNC axes "cannot travel negative
without homing", so the range was shifted positive. The opposite is true — the
default range *is* negative, and the shift is what broke it. The shift is
still right, but it needs the direction flag to mean anything.

## D-031 — The pen lift has a mechanical end; the axis range is not it

The revolver can be driven anywhere in its arc without consequence. The pen
lift drives a linkage that bottoms out, and past that something breaks. So the
limit has to be real, not advisory, and it has to hold during calibration and
manual jogging too.

**The axis range does not protect anything.** `max_travel_mm` only scales the
mapping: shrinking the Z axis to 0..90 makes `Z90` mean 2000 us, and 2000 us is
the same mechanical stop it always was. The G-code label changes, the horn
does not.

**The pulse window is the only hard limit.** `RcServo::set_location` clamps
with `mapConstrain(pos, limitsMin, limitsMax, _min_pulse_cnt, _max_pulse_cnt)`,
so `min_pulse_us`/`max_pulse_us` bound the physical travel no matter what is
commanded — jog, calibration, MCP tool, or a typo in a hand-written file.
Narrowing that window to the safe arc is the protection; everything else is a
convenience on top of it.

For a servo whose 1000-2000 us window spans `T` degrees, a safe arc from `S` to
`S+X` degrees is `min = 1000 + (1000/T)*S`, `max = 1000 + (1000/T)*(S+X)`.
`T` is **not** assumed: MG90S units vary between roughly 90 and 180 degrees for
that window, so it is measured with the linkage detached.

Software backstop, in `PenServoConfig`:

* `limit_min` / `limit_max` — the mechanical range in axis units, defaulting to
  the whole axis so existing configs are unchanged.
* `check_angle()` **raises** rather than clamping. A caller asking for an angle
  outside the range has a bug, and substituting a different angle hides it
  until the geometry has already changed.
* `clamp_angle()` clamps, and is used only by the calibration wizard's jog
  control, where stopping at the end of travel is what an operator holding a
  key expects.

Enforced at config load (`up_pos`/`down_pos` must lie inside the limits), in
the G-code writer, and in `MachineController.set_pen` immediately before the
line goes out.

**Power-up is the unguarded moment.** On boot FluidNC drives the servo axis to
its current position — 0, i.e. `min_pulse_us` — before any command of ours
exists. If the linkage is attached and that endpoint is unsafe, it breaks with
no software involved. Hence: map the arc with the linkage detached, set the
window, then attach.

## D-032 — The pen servo is centred and limited to +/-90 deg

Correction to D-031's first attempt, which read "90 degrees each way" as a
180 degree span and concluded it was the whole travel of a standard servo,
hence no limit at all. Wrong premise: this servo covers **360 deg** over its
1000-2000 us window, so +/-90 deg is half of it and a real constraint.

Stated in degrees in `machine.yaml` and converted by `config.py`, so the limit
cannot be mistranslated by hand:

```
centre  = (1000 + 2000) / 2            = 1500 us
us/deg  = (2000 - 1000) / 360          = 2.778 us/deg
window  = 1500 -/+ 90 * 2.778          = 1250 .. 1750 us
```

The axis is then made to span **exactly** that arc, `-90 .. +90`, via
`homing.mpos_mm: -90` with `max_travel_mm: 180`. Two consequences, both
deliberate:

* Every reachable axis value is inside the safe arc by construction. The safe
  range is not a second bound sitting inside a wider axis that some code path
  could forget to apply.
* **Position 0 is the centre.** FluidNC drives a servo axis to 0 on boot,
  before any command of ours exists. With the previous 0..180 range that
  endpoint was `min_pulse_us` — the linkage would have been slammed against a
  stop at every power-up, with no software involved. The machine confirms it:
  `Axis Z (-90.000,90.000)` and `MPos` Z resting at `0.000`.

Verified on hardware that the bound holds under abuse: commanding `Z120`,
`Z180`, `Z-120`, `Z-180` is accepted by FluidNC (soft limits are off, so the
status report shows the commanded position), but the pulse stays pinned at
1750 / 1250 us and the horn does not move.

Also corrected here: `servo.pen.output_pin` was `gpio.25` while the servo is
wired to the Probe connector, `gpio.22`. Nothing was driving that pin at all,
which would have read as a dead servo.

`limit_min`/`limit_max` may now be negative, and `PenServoConfig` derives the
pulse window from `full_scale_deg` + `max_deflection_deg` rather than taking
`min_pulse_us`/`max_pulse_us` literally.

## D-033 — `stepping.idle_ms` must be 255; truncation is refused

`RcServo::set_disable` writes a zero-width pulse, i.e. it cuts the servo signal
entirely. `stepping.idle_ms` decides when that happens — and it is global, so
it de-energises the belt steppers at the same time.

`machine.yaml` asked for 5 s. The field is one byte capped at 254 (255 = never),
so the generator silently clamped 5000 ms to **254 ms**. Consequences:

* the servo lost its signal a quarter second after every move and swung wildly
  when it came back, which is what "turns 360 degrees and stops randomly"
  looked like from the outside;
* the belt steppers would have de-energised mid-job. With a gondola hanging on
  those belts, that is a drop, not a glitch.

Now `idle_disable: false` (→ `idle_ms: 255`), and a requested delay above
254 ms raises instead of being truncated. Silent unit truncation is exactly the
class of bug this project keeps hitting; the generated file just read
`idle_ms: 254` and looked deliberate.

## D-034 — The fitted pen servo is continuous rotation and cannot be used

Confirmed on the bench: held at 1250 µs the horn rotates continuously. A
continuous-rotation servo interprets pulse width as **speed and direction**,
not angle — 1500 µs is stop, anything else runs until the pulse changes.

FluidNC has only a positional servo driver. `RcServo` sets a pulse width and
assumes the horn holds there; there is no feedback and nothing to close the
loop with. The pulse window from D-031/D-032 bounds the *speed* of such a
servo, not its angle, so the mechanical guarantee it was supposed to provide
does not exist. This is not configurable around — the part is wrong for the
job. A pen lift has to hold "on the board" and "clear" repeatably.

**A test that reported the opposite was wrong, and worth recording.** Five
cycles of `Z10` (1528 µs) held one second each returned the horn to its start,
which read as positional behaviour. 1528 µs is only 28 µs off neutral and sits
inside the servo's deadband (typically ±30–50 µs) — the horn never moved at
all. "Did not move" was misread as "returned accurately". A discriminating test
has to drive well outside the deadband; amplitude was the flaw, not the idea.

Both servo pins are set to `NO_PIN` until a positional servo is fitted, and the
generator now **omits a servo axis entirely** when it has no pin. Declaring an
`rc_servo` with `output_pin: NO_PIN` is not ignored: FluidNC logs "RC Servo
disabled: No output pin", marks the whole configuration invalid, and then
refuses every motion command with `error:9` — so silencing one servo locked the
whole machine.

`full_scale_deg: 360.0` in `machine.yaml` is still unverified. It was inferred
from the symptom that turned out to be the D-033 signal cut, so it rests on a
cause that did not exist. It must be measured against a positional servo before
any degree figure in that file means degrees at the horn.

## D-035 — Timed control for the continuous-rotation pen servo (stopgap)

Positional servos are on order; until they arrive the pen lift has to work
with the continuous-rotation unit fitted (D-034). Built as asked, with the
limits stated rather than smoothed over.

`wbbot/core/continuous_servo.py` turns "move the pen N degrees" into a burst:
command an off-neutral pulse, hold it for `N / measured_deg_per_s`, return to
neutral. Speed is measured per direction — the two are never equal on a real
unit.

**The estimate is an interval, not a number.** Every burst widens `[lo, hi]` by
the speed uncertainty, and a move is refused when the *pessimistic* edge would
leave the band, never when the midpoint would. A midpoint test passes happily
while the true angle is already past the stop; the interval test errs towards
stopping early, which is the only useful bias when the failure mode is broken
parts.

**Measured reach, pinned by a test: seven pen cycles.** At ±25 % uncertainty a
20° burst adds 5° of spread, a full up-down cycle adds 10°, and a ±90° band is
gone after seven. Halving the uncertainty gives fourteen. A drawing has
hundreds of pen cycles, so dead reckoning *alone* cannot carry a job — and the
honest conclusion is that it should stop the machine rather than keep
extrapolating.

**What makes it usable is that a plotter has a physical reference: the board.**
`reference_overdrive_deg` drives the pen down with more rotation than the
estimate needs, so the pen reaches the surface wherever in the interval it
actually was, and the mechanism defines the position instead of the clock. The
interval then legitimately collapses, every stroke, and the seven-cycle wall
disappears. The referencing move deliberately skips the budget check: it ends
at a known position by construction, so refusing it would strand the machine
at the moment it is recovering.

This requires a pen mount compliant enough to absorb the overdrive. A
continuous servo delivers near-stall torque at any speed, so a rigid linkage
takes all of it. With `reference_overdrive_deg: 0` referencing is off and the
servo stops after a few cycles — correct behaviour, not a regression.

Bursts shorter than 40 ms are refused outright: three G-code lines through the
serial link and FluidNC's planner carry low-millisecond jitter, so a 15 ms
dwell means nothing.

None of this is a substitute for a positional servo. `summary()` reports
`measured: false` so no caller can mistake the estimate for a reading.

## D-036 — A timed burst is not a rectangle

Symptom from the bench: at a 70 us offset a **50 ms** burst turned the horn
90 degrees. That would be 1800 deg/s, well past anything an MG90S can do, so
the time was wrong rather than the servo.

Two causes, both ours.

**The axis ramp.** A burst is `G1 Z<offset>` / `G4 P<dwell>` / `G1 Z0`, and the
two `G1` moves take time during which the pulse is *already* off neutral and
the servo already turning. The servo axis had `max_rate_mm_per_min` set from
`servo.feed_units_min` (3000 units/min = 50 units/s), so a 25-unit step took
half a second in each direction. Measured against a bare dwell: **1058 ms of
ramp** around a 200 ms dwell. The dwell was a tenth of the actual pulse.

Fixed by treating the axis rate as a *ceiling* rather than a speed. "Moving" a
servo axis only rewrites a PWM value; the horn's speed is the servo's own
business, so the ceiling is now 600000 units/min with matching acceleration,
and bursts command that feed explicitly rather than the pen feed. Re-measured:
**69 ms**, a factor of fifteen.

**The remainder is constant, not proportional.** 69 ms of edge is the same
whether the dwell is 50 ms or 500 ms — it is roughly FluidNC's 20 ms rc_servo
update on each edge. So the model is

```
rotation = edge_deg + deg_per_s * dwell
```

and the dwell for a wanted angle is `(angle - edge_deg) / deg_per_s`. Two
measurements at **different** dwells separate the terms; samples all taken at
one dwell cannot, and the calibrator says so rather than assuming the edge
away. This is also why the naive model overshot short moves so badly: at a
50 ms dwell the constant term dominated.

Consequences worth naming:

* `smallest_move_deg()` — nothing below the edge contribution is reachable,
  because even a zero dwell still ramps out and back. Asking for less is an
  impossible move, not a small one, and it is refused as such.
* The uncertainty is now the residual against the fitted line, not the spread
  of raw `deg/s` figures. Those legitimately differ between a short and a long
  burst on a perfectly consistent servo, so the old measure called good data
  noisy.

**Also found while measuring:** `$Xmodem/Receive` writes `config.yaml` but
FluidNC keeps running the old one until it resets. Two measurements were taken
against a config that had been uploaded but not loaded, and they agreed
exactly — which is what exposed it. Always reboot and read the boot log after
an upload; that is the only proof the file is in effect.

## D-037 — Serial writes must be serialised; pyserial on Windows is not thread-safe

Every request failed with `serial write failed: Write timeout` while
standalone scripts on the same port worked perfectly, which pointed away from
the board and at us.

pyserial's Windows backend keeps **one** `OVERLAPPED` structure per port and
reuses it for every write. Two concurrent writes therefore corrupt each
other's state and one returns short — which pyserial reports as
`SerialTimeoutException('Write timeout')`, even though nothing timed out. The
transport wrote via `asyncio.to_thread` from whichever task happened to be
sending, and there are always at least two: the status poller and whatever is
issuing commands. So this was a race we hit constantly, not a hypothetical.

Fixed with an `asyncio.Lock` around the write. Reads need no lock — they use a
separate structure — so the reader thread still runs alongside.

Confirmed on hardware: 25 concurrent requests mixing status polls and bursts,
zero write timeouts, link still up.

Two things this had been mistaken for earlier, both wrong:

* a wedged controller — the board answered `<Idle>` immediately when probed
  directly, while the server was still reporting write timeouts;
* modem-control wiring — real on this board (DTR/RTS drive the reset circuit)
  and worth declaring explicitly, but not the cause here.

## D-038 — A pen test that works on a continuous servo

The existing pen test commands an axis position, which on a
continuous-rotation servo means "turn at this speed until told otherwise" — it
runs away instead of lifting. `/api/calibration/servo-timing/pen-test` drives
the same movement as a pair of timed bursts instead, and refuses outright
until both directions are measured, because a burst duration cannot be worked
out from an unmeasured servo.

## D-039 — Nothing may park a continuous servo at an absolute position

The pen ran away during a "Stift-Hub testen" click. Not a slip by the
operator: the ordinary pen-lift test was left reachable while a
continuous-rotation servo was fitted. It sends `G1 Z<up_pos>`, and on such a
servo an axis position is a **speed** — the horn spins and keeps spinning
after the command ends. A timed-burst test had been added below it, but the
dangerous button was never removed, which is a design failure rather than a
missing warning.

`servo.pen.drive_mode: continuous | positional` now says which servo is
actually fitted, and `PenServoConfig.check_positionable()` refuses any value
other than the neutral pulse when it is continuous. The refusal lives in the
config object, below the REST API, the MCP tools, the G-code writer and
`MachineController.set_pen`, so no caller can route around it — the previous
arrangement had exactly one guarded path and one unguarded one.

Only `neutral_pos` (the centre of the pulse window, i.e. stop) is permitted,
because that is the single command that does not mean "keep turning".

**The e-stop order was wrong too.** It sent `feed_hold` before `soft_reset`.
A feed hold only freezes the planner; the pulse width already on the wire
stays put, so on a continuous servo the horn keeps turning through the hold.
The reset is what stops it — FluidNC re-initialises and drives every servo
axis to position 0, the centre of the window. Reset now goes first; both are
single realtime bytes, so neither waits on the planner.

The UI hides the positional pen test entirely when the servo is continuous and
points at the burst test instead, rather than leaving a button that fails with
an error after the fact.

`tests/conftest.py` forces the fixture back to `positional`: which servo is
bolted on today is a fact about the hardware, not about the plotter being
built, and leaving it continuous turns most of the suite into an assertion
that the machine cannot draw. The guard has its own tests that opt in.

## D-040 — Recovering from an e-stop

The stop worked; carrying on afterwards did not. Three separate faults, each
found by running the cycle rather than reading the code.

**The reset order.** D-039 put `soft_reset` before `feed_hold`, reasoning that
a hold does not stop a servo. True, but irrelevant: both are realtime bytes
milliseconds apart, so either order stops the machine. What matters is the
state left behind — a hold issued *after* the reset survives it, and FluidNC
does not answer `$X` while held. So the stop worked and the machine could then
never be cleared. Reset goes last.

**`$X` into a rebooting controller.** A reset takes about a second and a half,
and anything sent meanwhile is discarded, so the unlock was simply lost and
the caller waited out its own timeout. `wait_until_responsive()` now waits for
a **fresh** status report first; `wait_for_status` could not be used because it
is satisfied by the report that arrived before the reset.

**An alarm cancelling its own cure.** `ALARM:3` (reset while in motion) is
normal for an e-stop. It failed the pending `$X` — the command that would have
cleared it — so recovery worked exactly once and never again. Alarms reported
while an unlock is in flight are now understood as the alarm being cleared.

Also: `HTTPException(409, str(exc))` produced `{"detail": ""}` for
`asyncio.TimeoutError`, whose string form is empty. An error report with no
information in it is its own bug; all 29 sites now go through `_detail()`.

Verified on hardware: five consecutive stop-and-clear cycles, all clean.

## D-041 — A soft reset does not neutralise a servo

The assumption in D-039 — "the reset re-initialises FluidNC, which drives
every servo axis to position 0" — is **wrong**, and it is why the pen servo
kept running away through every e-stop.

FluidNC keeps machine position across a soft reset. Measured directly: after
a reset the status still read `MPos:0.000,0.000,20.000`. The Z axis was still
at 20, so the servo was handed the same 1556 µs it had before, and on a
continuous-rotation servo that pulse is a *speed*. The horn resumed turning
the instant the controller came back.

The stop now parks the servos explicitly, and afterwards: the reset empties
the planner, and only then does a single move execute immediately rather than
queueing behind whatever was running. If parking fails, `last_error` says so —
"STOPPED, BUT A SERVO COULD NOT BE PARKED … Cut the power."

While the wrong servo is fitted the firmware config is generated with
`--servos none`, so neither servo pin is driven at all. That is the only state
in which this servo genuinely cannot turn, and it is where the machine now
sits.

## D-042 — MCP tools for hardware bring-up

Everything needed to bring this machine up was done through throwaway scripts,
each of which had to take the serial port away from whatever else held it.
Sixteen new tools move that work into the MCP server, so the port stays in one
place and the rules stay attached to the operation:

`list_ports`, `controller_info`, `read_boot_log`, `send_gcode`,
`generate_config`, `upload_config`, `verify_config`, plus the
continuous-servo set (`servo_timing_state`, `servo_settings`, `servo_burst`,
`servo_record`, `servo_pen_test`, `servo_save_timing`).

Two of them encode lessons that cost hours:

* `upload_config` **reboots and returns the boot log**. FluidNC keeps running
  the previous configuration until it resets, so an upload without one leaves
  the machine behaving exactly as before while the file on disk says
  otherwise. Two measurements were taken against a config in that state and
  agreed perfectly, which is how it was found.
* `read_boot_log` exists because the boot log is the *only* place a rejected
  key appears. A status report from a machine running the wrong kinematics
  looks perfectly healthy.

46 tools, every one covered by a test that calls it with no arguments at all
— the worst case a model can produce — and asserts it returns JSON rather
than raising, and that a refusal always says why.

## D-043 — Errors are answers

Three separate faults, one shape: a refusal that reached the operator as
something meaningless.

* `HTTPException(409, str(exc))` on an `asyncio.TimeoutError` produced
  `{"detail": ""}`. All 29 sites now go through `_detail()`, which falls back
  to the exception type.
* An unhandled `ValueError`, `TimeoutError` or `ConnectionLost` surfaced as
  HTTP 500. "This pen servo is a continuous-rotation unit" is a perfectly good
  answer; delivered as *Internal Server Error* it says nothing and looks like
  a crash. Handled centrally now, so a new endpoint cannot forget.
* `verify_config` returned `ok: false` with `error: None`.

## D-044 — A machine at the origin must still be movable

`move_to` checked the whole path against the safe area, including from the
current position. A controller powers up believing it is at machine zero —
the board corner, which both the margin and the tension limit exclude — so
every move was refused as "the path from (0, 0) to … leaves the safe area".
The machine could not be moved at all until it was already somewhere it could
not get to.

A move that *starts* outside is now allowed as a recovery move and logged as
one. The destination is still checked, so it can only be towards safety, and
a move starting inside is still path-checked in full.

## D-045 — An emergency stop must return promptly

Parking the servos after the stop retried the unlock three times, five seconds
apart, so the stop blocked its caller for up to sixteen seconds. The bytes
that stop the machine have already gone out by then; everything after is
follow-up. It is now time-boxed to `Machine.PARK_BUDGET_S`, and the unlock
inside it gets a single attempt because `clear_alarm` will do it properly
afterwards.

The retry itself moved into `driver.unlock()`, which is where it belongs: the
race it works around — `$X` against the controller's boot banner, read
(correctly) as "the controller restarted" and failing the line in flight — is
inherent to unlocking after a reset, so every caller needs it.

Also: parking only targets axes the controller actually has. `machine.yaml`
describes the wiring, but the firmware config may deliberately omit a servo,
and commanding a missing axis just earns `error:20`. The status report gives
the truth for free — `MPos` carries one figure per configured axis.

Verified with `scripts/smoke_api.py`: 42 endpoint checks against the real
machine, five consecutive clean passes.

## D-046 — Unlocking is judged by the machine, not by the receipt

Recovery failed on the first stop after every server start, reproducibly,
three cold starts in a row, and worked from then on. Two wrong fixes were
tried before the right one, and both are worth recording because they were
plausible.

The race: `$X` goes out just after a reset, and the controller's boot banner
lands while it is in flight. The banner is correctly read as "the controller
restarted", which fails everything pending -- including the line that was
clearing the alarm.

**First attempt: wait for a settled controller.** `wait_until_responsive` was
made to require a quiet spell since the last banner. It did not help, because
on the *first* reset of a session no banner has ever been seen, so "quiet
since the last one" is trivially true. That is exactly why the fault was
first-time-only.

**Second attempt: wait for the banner of this reset.** Anchoring the check to
the reset we issued made things worse: every reset then paid the grace period,
which slowed the stop enough to push other calls into their timeouts. Reverted.

**What works: stop insisting on the acknowledgement.** The goal is a usable
machine, not an acked `$X`. When the ack is lost, `unlock()` now asks the
controller for its state, and a machine that is no longer in alarm counts as
unlocked. The ack can go missing for reasons that say nothing about whether
the alarm cleared; the machine's own answer is the thing that matters.

Verified: six consecutive full passes of `scripts/smoke_api.py` across two
cold starts, 42/42 each.

**Also fixed in the harness, not the product.** The smoke test fired moves
without waiting for the machine to stop. Without homing, an e-stop leaves the
position wherever it was -- often far off the board -- so the recovery move
that follows is long, and the next command queued behind it until the client
timed out. That said nothing about the software. It now waits for idle, which
is what a person does.

## D-047 — The pen works through bursts; refusing was the wrong half

D-039 stopped anything from parking a continuous servo at an absolute
position, which was right. But it left `set_pen` and the G-code writer simply
*refusing*, so the plotter could not lift a pen at all — while the burst
machinery built for exactly this sat unused one module away. Building the
mechanism and then not routing the ordinary path through it is half a fix.

`Machine.set_pen` and `GCodeWriter.render` now emit a timed burst when the pen
servo is continuous: pulse off neutral, dwell, back to neutral. The dwell is
`(lift - edge_deg) / deg_per_s` from the measured parameters, which now live
in `servo.pen.continuous` (written by the timing calibration and read by
`PenServoConfig.continuous_params`).

Every burst ends at the neutral pulse. That is not tidiness — neutral is the
stop pulse, and any other resting value means the horn keeps turning.

**Pen-down is a referencing move** when `reference_overdrive_deg` is set: it
drives towards the board with more rotation than the estimate needs, so the
surface defines the position instead of the clock and the accumulated
uncertainty collapses. Without it the dead reckoning runs out after a handful
of strokes (D-035), which no drawing survives.

A bug found by looking at the output rather than the code: the referencing
move derived its direction from the sign of the estimate, which is zero at the
start — so pen-down and pen-up both went the same way. The direction is a
property of where the physical stop is, so it is now passed in.

The estimator is **per program**, not per process: a job starts from a known
pen state, and the drift it accumulates belongs to that job.

Unmeasured, both paths still refuse — but they name the calibration rather
than just saying no. A G-code file is the worst place for a guess to slip
through: it runs unattended, and every pen move would be one.

## D-048 — Two hand-tuned bursts beat a fitted model

The timing calibration asked for two dwells per direction so it could separate
`edge_deg` from `deg_per_s` and then produce *any* angle on demand. The pen
needs exactly **two** positions. The model was solving a problem nobody had,
and it showed: a operator with a pulse that visibly produced the right
movement still could not use it, because the fit wanted a second dwell.

`servo.pen.continuous.down` / `.up` hold one burst each — `offset_us` and
`duration_s`, entered by hand and used verbatim. This path takes precedence
over the model, and both `Machine.set_pen` and the G-code writer follow it.
The fitted model stays for anyone who wants arbitrary angles.

It is also the better check. A continuous servo has no feedback, so the only
honest verification is watching the horn; "fire this burst, look, adjust" is
that, while a two-point fit is arithmetic asking to be trusted.

Guards worth keeping: down and up must have **opposite** pulse signs, or they
turn the horn the same way — refused with that reason. A half-filled pair is
ignored rather than half-used. And every burst still ends at the neutral
pulse, because neutral is the stop pulse and any other resting value means the
horn keeps turning.

**Also fixed:** contradictory measurements computed an uncertainty above 1.0,
which escaped as a bare `uncertainty must be a fraction below 1.0` from a
dataclass validator. An uncertainty is a fraction of the speed, so it cannot
reach 1.0; it is now capped and reported as "these readings disagree", which
is the actual finding.

## D-049 — The revolver booted at the end of its window; zero is now trimmable

`servos.revolver.axis_min` was 0 with a 132 degree axis, so axis 0 - where FluidNC
drives a servo at power-up (D-032) - was `min_pulse_us`, the -66 degree end of the
window. The pen servo had been centred in D-032; the revolver was missed. Every
power-up the drum swung to the end next to slot 0, not to the middle slot. The
emulator test even asserted it (`A axis 0 = fw_min_us`).

Fixed: `axis_min = -66`, so axis 0 = angle 0 = middle slot. `ServoSpec` now refuses a
config whose axis 0 is not the middle (within 1 degree).

New `trim_deg` (both servos): the servo angle from its own 1500 us centre at which the
mechanism stands in its middle. `pulse(angle) = center_us + us_per_deg * (angle + trim_deg)`.
It shifts the whole pulse window and therefore the power-up pulse, so a horn glued a few
degrees off needs no reprint. Limit +-30 degrees; beyond that re-seat the horn on another
spline tooth (17 degree steps). Changing it changes `min/max_pulse_us`: regenerate and
upload the firmware config (`wbot firmware-config`), the axis values stay the same.

## D-050 — Adjustable horn anchor: disc clamped from the front

The first idea (printed anchor variants with a rotated slot) was dropped: every change of the zero meant
taking the gondola apart. Replaced by `part_anker_basis()` + `part_anker_scheibe()` in
`cad/source/gondola_v2_fusion.py`:

* Base (fixed, on the journal tongue as before) carries a guide boss and two M3 nuts.
* Disc (R 18.5, 5 mm) holds the horn in the usual tapered slot, plus crush ribs (0.2 mm) on the slot walls:
  the horn sits without play but keeps its 0.3 mm axial float, so the clamp never loads the servo shaft.
* Two M3x8 through arc slots (+-25 deg) clamp the disc to the base. The heads sit under two 8 mm holes
  in the upper drum cover (`ACCESS_HOLES`, local y = +-14.5), so a long 2.5 mm hex key reaches them from
  the front when the drum is in the middle.
* Zeroing: loosen, pen down (middle driver pin in the park ring gap pins the drum exactly), `G1 A0`
  (servo centre, the disc follows the servo), tighten.

Collision-checked against the drum at -70..+70 deg and the tool path: no overlap (only the crush ribs touch the
reference horn, as intended). Not printed or tested on the machine yet. STLs: `cad/stl/gondola/anker_verstellbar/`,
`export_anker_set()` regenerates them.

Update 2026-11-22 (later): the adjustable anchor is now the default in `cad/source/gondola_v2_fusion.py` (`build()` creates `03a_Anker_Basis` + `03b_Anker_Scheibe`, `ACCESS_HOLES = True`) and is in the Fusion file from version v24 on. It was inserted with `commit_anker()`, which only swaps the anchor and the upper drum deck; `commit()` would rebuild the whole gondola and lose the moved belt arm. `cad/stl/gondola/` still holds the old `03_Hornanker_*` and `06_Trommel_oben` STLs; the new ones are in `cad/stl/gondola/anker_verstellbar/`.

## D-051 — Horn clamp: two rocker jaws instead of a disc with crush ribs

2026-11-22. Mika rejected D-050's disc: the horn only sat in a slot with crush ribs ("nur draufgesteckt"), and his real
horn does not match the CAD width, so the play would stay. Reviewing the model also showed a real flaw: the nut pockets
of the disc screws were open towards the disc, so the screws would have clamped the disc against the nuts, not onto the
base.

New design (`part_anker_basis`, `part_klemmbacke`, `ref_schrauben_anker`): the base has a 90 degree ring groove
(r 16) on top and two nut pockets from below. Two identical half-disc jaws each stand with two V noses (at +-18 degrees)
in the groove. One M3x8 per jaw sits between the noses and the horn (r 12). Tightening it rocks the jaw about the noses
and swings the flank at horn height inwards against the horn arm (lever 3.2 mm : 5.6 mm). Range about +-0.5 mm per side
(+-5 degrees of tilt). The groove runs all the way round, so the same two screws lock the angle (+-20 degrees). No floor
under the horn, so the jaws never load the servo shaft axially.

Rejected on the way: a cone/collet seat for the jaws (a rigid half cone cannot move down in a cone seat, and with PETG
friction the wedge can jam), and any design wider than r 18.7 (the pen carriages come to r 19.45).

Consequences: clamp screws moved from r 14.5 to r 12, so the access holes in `06_Trommel_oben` moved too (diameter 7,
they notch the servo box wall by 1.2 mm, 2.0 mm remain). Base and jaws print upside down without supports. In Fusion
from v25 on, including `REF_Schrauben_Anker`. Collision check clean. Not printed or tested.

## D-052 — Motor positions, pulley and drawing area change together

2026-11-22. After the rebuild (Motorhalter V4: motors at (47 | 1046) and (1453 | 1046), 20-tooth pulleys = 80 steps/mm)
the host kept stale numbers: the radius of the old 40T pulley, a drawing area computed for wrong camera-measured anchors
(X 320..780), and firmware anchors frozen at the old (47 | 1041). The Setup step then refused the gondola position
("18 points of the drawing area cannot be reached") and the area never followed a hand-typed motor position.

* `Machine.update_config` derives what follows from a patch (`config.derive_patch`): a new pulley (teeth / belt pitch)
  without an explicit radius sets the pitch radius (20T = 6.366 mm).
* `board.area_auto` (default true): the margins are recomputed from the motor positions (`drawarea.suggest_area`)
  whenever anchors, pulley, gondola geometry or board size change. A hand-typed margin switches it off; `POST /api/drawing-area/fit`
  ("Fit to the motors now") fits and switches it on again. The camera's "apply anchors" no longer writes margins itself.
* Firmware anchors stay frozen at what is flashed on the board (the host compensates). They are visible and releasable in
  More → Settings; after uploading a fresh firmware config, switch on "The firmware config uses the real motor positions".
  `config/wbot.yaml` was released (null) because the 80 steps/mm need a new upload anyway.
* "Motors not found" is no longer a dead end: the two points start on the configured positions (`found: false`), and Setup has
  a Motor positions box to type them in.
* Not a bug but worth knowing: on 2026-11-22 the camera saw the motors at about (190 | 1010) and (1405 | 1010), not at the
  CAD positions. Check with a tape measure which one is true; the config follows whatever is entered.

**Update D-051, 22.11.2026 (after the first print and fit):** Mika reported that the jaws do not grip: the real horn sits at the upper edge of the jaws, i.e. roughly 2 mm higher than in CAD (cause not yet known; candidates are the servo sitting high in its box, the upper deck not fully seated, or a servo clone with different dimensions). The horn is screwed to the servo, so the jaws have to come up. Change: `Z_JT` 66.0 -> 69.5 (jaw 11 mm instead of 7.5 mm tall), clamp flank over the full height, lead-in step only in the top 0.4 mm, and a 45 degree funnel around the axis (`JAW_CONE`, flank height = 58.3 + r) so the jaw stays clear of the servo turret (r 5.9 from z 67.4, plus the secondary boss up to r ~8.7) even if the servo sits at its CAD height, and still prints upside down without supports. A horn between the CAD height and about 5 mm above it is gripped; a high horn is gripped near the arm tips (r 9..13.5). Checked: `check()` clean, jaws tilted +-5 degrees against servo, deck, base. Only the two jaws need reprinting (`cad/3mf/WBOT_Klemmbacken_hoch_H2S_Duese04.3mf`, 19 min, 4.4 g). Fusion v27. Not printed or tested yet.

## D-053 — Servo calibration page; the servo window is the limit, and it lives on the board

2026-11-22. Mika typed 77 degrees for the pen-up angle and "it was not taken over": the pen servo window is +-44 deg
(1256..1744 us), the board clamps to it (D-031) and the host refused anything beyond. The old panel clamped the typed value
silently. New page `/servo/` (`ui/servo/`): no board view, one card per servo with the current angle, a bar showing the
window, the up/down angles and slots, go-to-angle / pulse, the colour change, and the editable window (swing each side,
zero trim, centre, us per degree). A value outside the saved window is said so, with a button that sets the swing; saving
writes the config. Changing the window needs a new firmware config on the board: `GET /api/firmware-check` (read-only
`$CD`) compares the board with the host and the page shows the differences. `ServoSpec` now refuses a pulse window outside
500..2500 us. The firmware upload itself is still manual (download config.yaml in the page or More -> Settings).


## D-054 — Revolver servo A becomes a DS3218MG on top of the drum deck

2026-11-22. The MG90S in the drum box cannot turn the drum against the three 0.3x4x20 pen springs (about 1.8 kg cm stall,
estimated need 0.6 to 1.2 kg cm plus binding; a gear stage gains at most 1.36 because the servo has 180 deg and the drum
needs 132). Mika wants to keep the springs and has a DS3218MG (40 x 20 mm, 25T, about 20 kg cm) and a plastic double-arm
horn for it. Decision: the big servo sits on top of the upper drum deck, shaft towards the board, and drives the drum through
a printed shaft that ends in the existing clamp jaws. Box, anchor base, jaws, deck and springs stay as printed.

* `27_Servotraeger` (rotates with the drum): two feet in the MG90S box, fixed with its 2x M2x8 into the existing nuts; two
  posts carry the servo tabs (4x M4x16 + nut in side slots, groove for the tab rib); channels for the M2 driver and for the
  2.5 mm key to the jaw screws. Printed upside down, supports from the bed only.
* `28_Antriebswelle` (fixed): hollow shaft. The horn, both arms cut to 10 mm from the centre (the post next to the servo
  nose runs at r 11.75 around the axis), lies in a V groove (45 deg flanks, tapered in plan so the arm ends carry) in the
  flange. ONE M3x8 goes from below through the bore (r 3.1, conical seat) and the horn into the servo shaft and wedges the
  arms into the groove: no backlash, tolerant of the real arm width (6 to 10 mm at the cut). The lower end is a blade with the
  nominal width of the MG90S horn (long arm 14 mm, short arm 6 mm), clamped by the jaws as before. Printed standing, blade on
  the bed, with brim.
* The height of the real horn above the servo is not known (assumed 7.5 mm from case face to the outer face). The shaft may
  therefore hang `FLOAT` = 3 mm higher or lower than modelled; blade, neck, flange cone and the funnel in the carrier are
  laid out for it. Control dimension for Mika: tab face to blade end 65.4 +-3 mm.
* Servo dimensions from the drawing in the ANNIMOS/DSSERVO DS3218MG datasheet (40 x 20, tabs 54.5, holes 49.5 x 10, bottom
  to tab 24.5, bottom to case face 37.2); tab thickness 3.0 and rib scaled from the drawing.
* Generator `cad/source/revolver_servo_gross_fusion.py` (loads `gondola_v2_fusion.py`); `check(dz=...)` is clean for the
  drum at -70..+70 deg and the shaft at 0 and +-3 mm. STL `cad/stl/servo_gross/`, print file
  `cad/3mf/WBOT_Servo_gross_DS3218_H2S_Duese04.3mf` (1 h 26 min, 23 g). In Fusion: components `27_Servotraeger`,
  `28_Antriebswelle`, `REF_Servo_A_gross`, `REF_Horn_A_gross`, `REF_Schrauben_Traeger`, `REF_Schraube_Welle`; the MG90S
  references are only hidden.
* Consequences: servo bottom at z 156 (pens reach 145), about 70 g more far from the board (more tilt). The DS3218MG has a
  different travel per microsecond (270 deg type about 7.4 us/deg, 180 deg type about 11.1; MG90S was 5.56): host config and
  the firmware window for A have to be re-set. Stall current 1.5 to 2 A at 5 V, may need its own 5 V supply.
* Not printed or tested yet.

## D-055 — The big servo floats; the drive shaft stands on the anchor base

2026-11-23. First fit of D-054: the drum did not turn at all, the servo pried the jaws open instead. With the jaws loose the
drum turns easily by hand but wobbles, because it runs on a single 608. Cause: the drive was over-constrained. The servo was
bolted rigidly to the drum and the shaft clamped rigidly in the jaws, so every offset between servo axis and drum axis had to
be forced through the wobbling drum. In addition the rocker jaws move mostly downwards while they close (about 1.8 mm down
per mm inwards); the blade hung 2.3 mm above the base, so the jaws pulled shaft, servo and drum towards the board. Mika's own
suspicion, the blade not sitting on the base, was right.

* `28_Antriebswelle` v2: the blade stands on the anchor base (z 60.1) and is 10.4 mm high, 1 mm above the jaw tops, so the
  jaws clamp over their full flank and pull the blade onto the base, not the drum. A counterbore (r 3.5, 0.9 deep) clears the
  head of the base's M3x20. Shaft 3.8 mm longer, everything from the flange cone upwards unchanged. 42 min, 5 g.
* The servo floats: it sits only on the shaft, the tabs hover `HOVER` = 1.5 mm above the posts (0.6 to 3.0 mm for a horn
  height error of 0 to -2.4 mm; above +0.6 the tabs rest and the blade stays up to 0.4 mm short of the base). The two M4 next
  to the servo shaft are removed. The two M4 at the far end stay loose and only stop the servo body from turning (torque arm
  at r 35 mm, about +-0.4 deg play in a 4.5 mm tab hole). `27_Servotraeger` is unchanged and not reprinted.
* Rejected: an Oldham coupling inside the servo box (r below 5.6 mm gives 2 to 3 deg backlash and weak prongs around the
  bore, blind assembly, three parts).
* Generator: all heights are for "tabs resting, horn error 0"; `pose(dz)` gives the real lift of shaft and servo, and
  `check(dz)`, `export_preview()` and `commit()` use it. Clean for dz -2.4, -0.9, 0 and +1.0. Print file
  `cad/3mf/WBOT_Antriebswelle_v2_H2S_Duese04.3mf`, pictures `cad/preview/Welle_v2_*.png`.
* Open: Mika tests the floating servo first with the old shaft (zip ties under the tabs while clamping the jaws). The loose M4
  can work themselves out; secure them with a drop of thread locker once it runs. Not printed or tested yet.

## D-056 — Drive shaft v3: 2 mm longer, flange becomes a journal in the servo carrier

2026-11-23. D-055 (shaft v2, floating servo) was printed and fitted and changed nothing: with the jaws tight the drum is
blocked and the servo pries the jaws open, also without the springs; with the jaws slightly loose the servo turns the drum.
Most likely cause, derived from Mika's measurement and not yet confirmed by a test: he sees about 2 mm between the flange cone
and the carrier funnel. With the blade standing on the base as designed it would be 4.0 mm (and 1.5 mm of air under the servo
tabs); with the servo resting on the posts it is 2.5 mm. So the servo rests: the drum deck and the carrier sit about 2 mm
higher than in CAD (`DECK_UP`, consistent with the MG90S horn that sat 2 mm "too high" on 2026-11-22, D-051). The jaws pull
the blade down while closing and press the servo onto the posts, which is the rigid D-054 situation again. Second flaw of
D-055, independent of the height: the one-sided torque arm (two M4 at u = -34.75) pushes the shaft sideways with T / 35 mm at
the horn, exactly across the blade, the soft direction of the rocker jaws (they pinch along a line at their top edge), and it
tilts the drum on its single 608. In the model the first contact of a tilted drum is the underside of the fixed anchor base
(z 54.3, r 18.7) on the lower drum plate (z 54.0) at about 1 degree.

* `28_Antriebswelle` v3 is 2.0 mm longer, so the blade stands on the base and the servo hovers `HOVER` = 1.5 mm for the
  estimated deck height (0.8 to 2.2 mm for a deck 2.7 to 1.3 mm above CAD).
* The flange is now a journal collar (`J_R` = 11.4, 3.9 mm high) that runs in the cylindrical part of the existing carrier
  funnel (r 11.7, wall on four arcs: +-64 deg around +u, 18 to 64 deg either side of -u). Radial play 0.3 mm along u, 0.33 to
  0.4 mm along v. The side force of the torque arm goes from the collar straight back into the carrier, no longer down the
  shaft into the jaws, and the drum gets a second bearing 62 mm above the 608. The cone below the collar stays
  `J_CONE_CL` = 1.2 mm above the funnel cone; it must not rest, the height chain is only known to +-0.7 mm.
* Two notches (`J_KEY`, r 2.2 at v = +-12) in the collar let the 2.5 mm key through to the jaw screws; the shaft is fixed, so
  they stay above the screws. The carrier has windows there anyway.
* `27_Servotraeger` unchanged and not reprinted. Rejected: bearing shells inside the servo box (cannot be inserted, the
  carrier hole is smaller than the box), a loose bearing ring on the old flange (the horn arm corners at r 10.8 leave no
  land), resting the flange cone in the funnel (needs the height to 0.15 mm).
* Generator: `pose(dz, deck)` and `check(dz, deck)` take the deck offset; `journal()` derives the collar from the carrier
  funnel. Clean for deck 0, 1.3, 2.0, 2.7 at dz -0.9 and for dz 0 at deck 2.0. The Fusion model (v32) keeps the deck at CAD
  height, so the servo hovers 3.5 mm there. Print file `cad/3mf/WBOT_Antriebswelle_v3_H2S_Duese04.3mf` (45 min, 6 g),
  pictures `cad/preview/Welle_v3_Schnitt.png` and `Welle_v3_Lagerbund.png` (drawn with the deck raised 2 mm).
* Open: result of the fit; the zip-tie test with v2 (ties under the tabs while clamping, then pulled out) would confirm the
  height cause without a print; why the deck sits 2 mm high and whether to move it in the model; jaw screw length
  (only M3x8 fits, tip 0.9 mm above the lower drum plate).

## D-057 — Stepped blade (shaft v3b): the existing rocker jaws grip the foot of the blade

2026-11-23. Mika suspects the jaws themselves, and the geometry agrees. A jaw (`03b`) rocks about the line through its two
noses (x 15.2, z 58.5); its M3x8 sits only 3.2 mm inside that line. If the flank touches the blade at its top edge (z 69.5,
11 mm above the rocking line), a flank force of about 0.4 x screw force is enough to lever the jaw open (friction 0.2 to 0.3
included). If the jaw touches with its lower edge (z about 62.6, 4.1 mm above the line), the contact point has to slide almost
straight up the blade to open, and with friction the jaw holds 2 to 13 x screw force. With a blade of nominal width over the
full height, which edge touches is left to print tolerance.

* `28_Antriebswelle` v3b = v3 (D-056) with a stepped blade: foot (z 60.9 to 64.0) 0.2 mm per side wider than nominal
  (`BL_FOOT`), blade above it 0.15 mm per side narrower (`BL_UPPER`). The jaws then sit tilted 3.0 deg outwards (`JAW_TILT`,
  found in the model: no intersection from 3.0 deg) and touch only the foot at z 62.6; 0.7 mm of air at the top. Closing still
  drags the blade down onto the base, now with the better lever.
* Jaws, base and drum stay; nothing to open. In Fusion (v33) the two jaws are placed tilted (`jaws_tilted()`), and `check()`
  tests them against all rotating parts: clean.
* Not done: new form-fit jaws (flat seated, closed slot). They need the drum opened; only if v3b is not enough.
* Print file `cad/3mf/WBOT_Antriebswelle_v3b_H2S_Duese04.3mf` (45 min, 6 g), picture `Welle_v3b_Stufenblatt.png`.
  Supersedes the v3 file. Result of the fit is open.

## D-058 — One-piece wedge socket (03c) replaces the rocker jaws; shaft v4 may swing in it

2026-11-23. v3 and v3b did not help: with tight jaws the drum jams, with loose jaws it turns (wobbly). Mika: the jaws give
way and get pushed up; redesign them. Two faults sat in the jaws: (1) they are levers and open under load (D-057); (2) clamped
tight they hold the shaft exactly as it happened to stand while tightening (tilted, offset), while the carrier guides the
shaft at the top as well (journal collar, tab screws). Two rigid guides 50 mm apart never line up; that is why loose jaws
work. D-055 to D-057 each kept the rigid clamp. A rigid full-flank wedge seat was considered and dropped for the same reason
(pitch of a wedge seat follows width tolerance times 4.7).

* `03c_Keilfassung` (new, replaces both `03b_Klemmbacke`): one disc r 18.2, z 60.5 to 69.5, on the existing base `03a`. A
  360 deg nose sits on the flanks of the base's 90 deg ring groove (centres itself, 0.4 mm air to the base top); the same two
  M3x8 in the same +-20 deg arc slots at v = +-12 clamp it into the base nuts (zeroing from outside as before). Closed slot
  with 12 deg flanks per side, wider at the top (half width 2.70 at z 65.5), hole r 4.75 for the neck. Flank forces press
  the disc down; the slot cannot spread. Printed upside down, no supports.
* `28_Antriebswelle` v4: blade is a crowned wedge (flank radius 30 mm, touches on a line at z 65.5). It carries at two short
  places only: A = end of the long arm (u -14.0 to -9.8), no play; B = short arm (u 4.2 to 6.0), 0.08 mm air per side. In
  between 0.2 mm relief. So the socket holds rotation, centre and height and lets the shaft swing: model check clean up to
  +-1.5 deg across and +-1.0 deg along the blade, rotational play about +-0.3 deg (0.1 mm at the pens). The top is located
  by the carrier (collar r 11.4 in the funnel r 11.7). The blade no longer stands on the base: 1.4 mm air (`SEAT_GAP`), the
  wedge sets the height; +-0.15 mm width error per side moves the seat +-0.7 mm (`SEAT_TOL`). Neck r 4.5 (wall 1.4 instead
  of 0.9), no counterbore. `HOVER` 1.8 nominal (0.4 to 3.2), cone under the collar 2.0 above the funnel cone (0.6 worst).
* Tab screws: all four M4 again, none tight. Beside the shaft: head to the tab, then half a turn back (stop upwards).
  Far end: 1.5 turns back (torque arm only). `M4_AIR`.
* `check(dz, deck, seat)`: clean for deck 0 / 1.3 / 2.0 / 2.7 and seat -0.7 / 0 / +0.7. Fusion v34: `03b_Klemmbacke`
  removed, `03c_Keilfassung` added. Needs the drum opened once.
* Print file `cad/3mf/WBOT_Keilfassung_Welle_v4_H2S_Duese04.3mf` (both parts, 52 min, 12 g, sliced without warnings).
  Pictures `cad/preview/Keilfassung_Schnitt_quer.png`, `Keilfassung_Schnitt_laengs.png`, `Keilfassung_von_oben.png`.
  Supersedes the v3b file. Result of the fit is open.
* If it still jams with the socket: the cause is not the anchor. Next test without printing: take the servo and shaft out
  and turn the drum by hand (bearing, springs, pens).
