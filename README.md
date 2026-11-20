# W-BOT

**A V-plotter for whiteboards that changes its own pen colour.** Two stepper motors pull a small gondola over a whiteboard with a single GT2 belt. The gondola carries a three-pen revolver and lifts only the active pen, so it can draw in three colours without a human touching it.

> 🚧 **Early stage, work in progress.** The design and the software are evolving quickly; see [Status](#status-early-days-).

<p align="center">
  <img src="docs/img/hero.gif" alt="Animation of the gondola: write, lift, turn the drum, lower the next pen" width="720">
</p>

*The colour change: lift the active pen, turn the drum, lower the next pen. All parts shown are the real printed parts from the Fusion model.*

## Features

- **Three colours, no ramp.** Steel pins glide flat over a park ring and a lifting pad; a crank-and-rod lifter (dead-centre in the "up" position) raises one pen by 5 mm at a time. See [docs/assembly.md](docs/assembly.md).
- **Accurate drawing.** The host software pre-distorts every point so that FluidNC's naive wall-plotter kinematics follow the real belt geometry (tangent model, belt wrap, tilting gondola). In the simulator the drawn line stays within 0.05 mm of the target.
- **Web UI, simulator first.** Drop an image (PNG, JPEG, SVG), see the traced pen paths, set up the board and motors with one click, and draw from the browser. It starts in a simulator; real hardware is only opened on request.
- **Draw with an AI.** An [MCP](https://modelcontextprotocol.io) server lets an AI assistant (any MCP client) preview and draw shapes, text and SVGs through the same safety layer as the UI.
- **Drive it over Wi-Fi.** Telnet or WebSocket to the FluidNC board, with a fake board for testing without hardware.
- **Cheap, printable, open.** Everything except the fasteners, motors and electronics is 3D printed; CAD (Fusion, STL, 3MF) is in the repo.

<p align="center">
  <img src="docs/img/ui-simulator.png" alt="Web UI drawing a pentagram in the simulator" width="720"><br>
  <sub>The web UI in simulator mode: drop an image, see the traced pen paths, press Draw.</sub>
</p>

## Quick start (no hardware needed)

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[mcp,dev]"
.venv\Scripts\python.exe -m wbot serve        # http://127.0.0.1:8000/  (simulator)
.venv\Scripts\python.exe -m pytest            # all tests run against the simulator
```

Linux/macOS: use `.venv/bin/python` instead. Real hardware, Wi-Fi, calibration, safety rules, and AI control are covered in [docs/software.md](docs/software.md).

## Build one

| | |
|---|---|
| **What you need** | [Bill of materials](docs/bom.md) — roughly a 24 V stepper kit, an MKS DLC32 board, two TMC2209 drivers, two MG90S servos, GT2 belt, and some steel rod and screws |
| **Print it** | [Printing notes](docs/printing.md) — one ready-to-slice Bambu Studio project with every part (`cad/3mf/WBOT_Complete_v1.0.3mf`), plus 0.8 mm / 0.4 mm nozzle variants |
| **Assemble it** | [Assembly guide](docs/assembly.md) — gondola in seven steps, plus frame and counterweights |
| **Wire and flash it** | [Electronics](docs/electronics.md) — wiring, FluidNC flashing, bring-up order |
| **Remix it** | [`cad/`](cad/README.md) — Fusion archive, STL files, Bambu Studio projects and presets |

## Repository layout

| Path | Content |
|---|---|
| `wbot/` | Host software (Python): kinematics, planner, FluidNC client, simulator, API, MCP server |
| `ui/` | Web interface (static files, no build step) |
| `wbot_tests/` | Test suite |
| `config/wbot.yaml` | Machine configuration (board size, anchors, servo angles, colours) |
| `cad/` | Fusion archive, print-ready STL, Bambu Studio 3MF projects |
| `docs/` | Build and software documentation |

`wbbot/`, `web/` and `tests/` are the previous generation of the software and are being phased out.

## Status: early days 🚧

W-BOT is a **work in progress**. The software runs end to end against the simulator, and gondola V2 and the frame parts are designed and collision-checked. Fit tests are printed; the full machine is still being validated on real hardware, so parts, dimensions and docs will change. Issues, ideas and build reports are very welcome.

There are no end stops, and the allowed drawing area is enforced by the host software only. Read the safety notes in [docs/software.md](docs/software.md) before you move a real machine.

## License

Not chosen yet — see the note in the repository root once it is added.
