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
