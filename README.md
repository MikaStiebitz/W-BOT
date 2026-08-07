# wbbot

Control software for a V-shape whiteboard plotter — a hanging gondola on two
GT2 belts, driven by FluidNC on an MKS DLC32, carrying a three-marker revolver.

Everything runs against a built-in simulator, so the whole application is
developable and testable with no hardware attached.

```bash
python -m venv .venv && .venv/Scripts/pip install -e ".[imaging,mcp,dev]"
cd web && npm install && npm run build && cd ..
wbbot selftest          # draws a square and a triangle in the simulator
wbbot serve             # http://127.0.0.1:8000
```

![What the simulator actually drew](docs/board-render.png)

*Reconstructed from the simulator's recorded pen-down segments — not a preview.
Axes and `sin(x)/x` in black, a polar rose and a circle in red, the label and a
rounded rectangle in blue, and the quadratic formula rendered from LaTeX.*

---

## What it does

| | |
|---|---|
| **Image → drawing** | Six tracing modes; palette layers come out as outline + hatch fill in the loaded marker colours |
| **Multi-colour** | AMS-style marker magazine; Lab separation onto the slots actually loaded, max 2 revolver changes |
| **Live drawing** | Async sketch queue: draw ahead infinitely, in any marker colour — the plotter catches up on its own |
| **Calibration** | Corner walk (jog to the four corners, ~2 min) or measured pattern (full 10-parameter fit) |
| **MCP server** | 33 tools so Claude can plot functions, write text and equations, and — with a camera — see the board and react |
| **Web UI** | Board view with accuracy heatmap, live preview, progress and ETA |

---

## Machine

Board 1500 × 1000 mm, origin at the **lower-left corner** of the drawing area,
X right, Y up. Anchors at `(-100, 1350)` and `(1600, 1350)` — 100 mm outboard
and 350 mm above the board, which is what keeps the top corners accurate.

```
   A(-100,1350) ●━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━● B(1600,1350)
                 ╲                             ╱
                  ╲                           ╱
       ┌───────────╲─────────────────────────╱───────────┐
       │            ╲                       ╱            │  1000 mm
       │             ╲___                _ ╱             │
       │                 ●  gondola ~360 g                │
       └──────────────────────────────────────────────────┘
      (0,0)                  1500 mm
```

GT2 belt over a 40-tooth pulley: 80 mm of belt per revolution, so at 1/16
microstepping `steps_per_mm = 200 × 16 / 80 = 40`. The belt runs **over a
toothed pulley, not onto a spool**, so belt travel is exactly linear in motor
rotation — no spool-radius build-up to model.

All of this lives in [`config/machine.yaml`](config/machine.yaml) and every
value is overridable.

---

## The kinematics, briefly

Two belt models behind one interface:

* **naive** — `L = |P − A|`. This is what FluidNC computes, so it is what
  actually drives the machine.
* **tangent** — the physically correct model: the belt leaves the pulley
  tangentially and part of it is wrapped around it.

```
L(P) = sqrt(D² − r²)  +  r·(π − α − β)
       \____________/     \___________/
        free tangent       pulley wrap
```

The interesting result is which term matters. On this geometry the
`sqrt(D²−r²)` correction is worth **0.08 mm** at D = 1000 mm — nothing. The
*wrap* term sweeps **16.3 mm of belt** across the board, which is up to
**13.4 mm of position error** if ignored.

Whether to correct for it is decided by the calibration measurement, not by the
theory: the solver fits both models and keeps the one with the lower residual.
See [DECISIONS.md](DECISIONS.md) §D-002 and §D-004.

For wiring and first power-up, see **[HARDWARE.md](HARDWARE.md)**.

### Safe area

Three constraints, all from the physics:

1. both belt tensions ≥ `min_tension_n` (a slack belt drops the gondola out of
   the model entirely),
2. position-error amplification `‖J⁻¹‖` below a limit (it explodes where the
   belts become parallel or nearly collinear),
3. clearance from the anchor line and the board edge.

Measured on this machine: **96.7 %** of the board is usable, error
amplification 1.00–1.86, minimum belt tension 0.32 N in the bottom corners.

Anything outside is **refused, never clipped**.

---

## Layout

```
config/machine.yaml          hardware truth
config/calibration.yaml      written by the wizard, merged on top at load
config/fluidnc/config.yaml   generated firmware config

wbbot/
  core/      kinematics, safe area, geometry, motion planning, toolpath, G-code,
             single-stroke font
  driver/    transports, FluidNC protocol, simulator, state machine
  imaging/   preprocess, tracers, halftone, colour separation, pipeline
  paths/     merge, order, simplify, fit to the safe area
  calib/     patterns, least-squares solver, wizard
  live/      real-time drawing session
  camera/    homography, capture, board read-back
  mcp/       geometry generators, safe expressions, tool server
  api/       FastAPI + WebSocket
web/         React + TypeScript + Canvas UI
tests/       505 tests, all against the simulator
```

The layered contract:

```
cartesian mm  →  safe-area check, optional pre-distortion
              →  G-code
              →  character-counting stream
              →  FluidNC does the wallplotter kinematics
```

---

## Commands

```bash
wbbot serve                        # web UI + API
wbbot mcp                          # MCP server on stdio
wbbot info                         # machine + safe-area report
wbbot preview photo.jpg -o out.svg # trace without drawing
wbbot draw photo.jpg --colors palette
wbbot calibrate                    # terminal wizard
wbbot fluidnc-config -o -          # firmware config to stdout
wbbot selftest                     # square + triangle, verified
```

Add `--port COM5` for USB or `--host 192.168.1.42` for WiFi; without either it
uses the simulator.

---

## MCP

```bash
claude mcp add wbbot -- wbbot-mcp
```

33 tools. Every drawing tool validates against the safe area, returns a
duration estimate, and accepts `preview_only` so the model can check its work
before any ink lands.

```
get_status  get_board_info  home  pause  resume  cancel  emergency_stop
clear_alarm  move_to  pen_up  pen_down  set_color  draw_line  draw_polyline
draw_circle  draw_arc  draw_rect  draw_polygon  draw_bezier
write_text  write_equation  plot_function  plot_parametric  plot_polar
draw_axes  plot_data  draw_image  preview_image
run_calibration  submit_calibration
capture_board  read_board  find_free_space
```

`plot_function` splits at poles rather than drawing a vertical line across the
board — `tan(x)` over `[-6.5, 6.5]` comes out as five separate curves.

Expressions are never `eval`'d: a lexical whitelist rejects the string before
SymPy sees it (§D-014).

---

## Simulator

Not a convenience — a requirement. It models the G-code subset, the
`ok`/`error:` handshake **including withholding `ok` while the planner is
full**, the realtime bytes, `<Idle|MPos:…>` status reports, timed trapezoidal
motion, and it records every pen-down segment so tests assert on the resulting
*geometry* rather than on G-code text.

It also injects faults on demand: alarms, buffer overrun, a wedged controller,
and a pulled cable.

```python
sim.alarm_after_lines = 8
sim.fail_after_lines = 6
sim.reject_when_planner_full = True
sim.mute = True          # accepts bytes, answers nothing — the watchdog's job
```

---

## Safety

* **E-stop** on the space bar, a large button, and an MCP tool.
* **Nothing reaches the controller** without passing the safe-area check —
  twice, once when planning and again in the G-code writer.
* **A dropped link during motion is an E-stop**, never a silent stall or a
  pause. So is a controller that stops answering (watchdog).
* **Cancel decelerates before it flushes**, so FluidNC does not alarm out with
  a lost position.
* **Resume continues at the right stroke in the right colour.**
* **Nothing is discarded silently** — dropped short paths, clipped samples and
  points outside the safe area are all reported.

---

## Tests

```bash
.venv/Scripts/python -m pytest -q
```

505 tests, no hardware. Kinematics round-trips are property-based (Hypothesis)
across the whole board for both models. Streaming, flow control and every
failure path run against the simulator.

---

## Status

Milestones 1–11 of the brief are implemented and tested against the simulator.
Before the first real drawing, work through **"Open items for first hardware
contact"** at the end of [DECISIONS.md](DECISIONS.md) — in particular,
verify the generated FluidNC keys against `$CD` on the controller. The brief
warned that those names drift between versions, and that warning was correct.
