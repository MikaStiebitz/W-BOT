# Software guide

Host software for the V-plotter: MKS DLC32 (ESP32) with FluidNC v3.9.9, two belt motors, a pen servo (servo B) and a colour revolver (servo A, three colours). Web UI and API in Python (FastAPI), no build step.

```powershell
.venv\Scripts\python.exe -m wbot serve                                 # simulator, http://127.0.0.1:8000/
.venv\Scripts\python.exe -m wbot serve --connect serial --port COM3    # real hardware (on purpose only!)
.venv\Scripts\python.exe -m wbot serve --connect wifi --board-host wbot.local
.venv\Scripts\python.exe -m wbot ports                                 # list COM ports
.venv\Scripts\python.exe -m wbot firmware-config > config.yaml         # generate the FluidNC config
.venv\Scripts\python.exe -m pytest                                     # all tests (simulator, no hardware)
```

Without arguments the UI starts **in the simulator**. A serial port is only opened with `--connect serial --port …` or via the connection options (gear button in the header).

## The web UI in short

| Tab | What it does |
|---|---|
| **Draw** | Drop a PNG, JPEG, WebP or SVG (or paste, or pick a sample). Images are traced into pen paths and previewed on the board exactly as they will be plotted. *Style*: auto, lines (centre lines), outline, fill (hatching with the pen width). *Detail* sets resolution and precision; *Use all pen colours* splits the image over the three pens. |
| **Pens** | Interactive 3D revolver. Colour, name and line width of every pen; the width is used for the preview, the hatching and the sample stroke. |
| **Setup** | One click: connect, find the camera picture, the whiteboard and the motors, and set the gondola position (in the simulator the position is known; on real hardware click the gondola on the board). The measured motor positions are applied only after you confirm. |
| **Move** | Jog, go to a point, park, pen up/down, position reference. |
| **More** | Camera (markers, lens, people guard), calibration with measured crosses, servo tests, simulator error injection, console, settings. |

Errors appear as one dismissible notice per cause; repeated errors never stack. Image upload: `POST /api/import` (multipart `file` + JSON `options`: `mode`, `detail`, `invert`, `use_pen_colors`, `pen`).

## How the accuracy comes about

Canvas elements API: `POST /api/compose` (fast: drawing + per-element boxes), `POST /api/preview` and `POST /api/jobs` accept `elements` (a list of `{id, type: text|math|plot|symbol|image|pattern, x, y, rot, color, ...}`), `GET /api/elements/catalog` lists fonts, symbols and examples. Fonts: Hershey single-stroke data (see `wbot/data/hershey_fonts.NOTICE.txt`).

FluidNC computes naively: belt length = distance from pulley centre to pen. The real belt leaves the pulley tangentially and wraps around it, so the error is over 10 mm depending on position, and up to about 80 mm near the top edge. The motors only see *changes in belt length*, so `wbot/kinematics.py` forces exactly those: every target point is **pre-distorted** so that FluidNC's naive length change equals the true one (example: anchors at (47 | 1046) and (1453 | 1046), motors on the top of the frame, 20-tooth pulleys = 80 steps/mm; your values are in `config/wbot.yaml`, or in the app under Setup → Motor positions and More → Settings).

With gondola V2 the belts attach at two points (x = ∓8 mm, 176 mm above the pen) and the gondola tilts as a rigid body into its static equilibrium (`wbot/gondola.py`; about 2° on average; ignoring it costs up to 35 mm). The centre of gravity (`geometry.com_height_mm`, `com_offset_x_mm`) enters with about 1–3 mm of drawing error per mm of measurement error, so measure or calibrate it. Long lines are subdivided adaptively (chord error ≤ 0.02 mm). In the simulator with real physics the drawn trace deviates less than 0.05 mm from the target; without pre-distortion it would be 12–17 mm.

**Reference.** The firmware has no absolute position: at power-up it believes (0 | 0). The gondola must therefore **hang at the boot position when you power on** (default: lower left corner; `firmware.boot_physical` in `config/wbot.yaml`; if you change it, regenerate and upload the FluidNC config). Then set the position in the UI (Setup, or Move → Position reference). Opening the COM port may reset the board (DTR), in which case set the reference again.

**Live correction with the camera.** Belts can skip and a reference can be a few millimetres off; the model cannot know that. With an aligned camera and the gondola marker in view, Draw → Speed and accuracy → "Live correction with the camera" draws the job in parts of about 50 cm of line. Between two parts (pen up, gondola at rest) the camera measures where the pen really is (median of six frames) and, if it is more than 0.8 mm off (or twice the camera's own alignment error), the reference is moved there, so errors do not add up over a long drawing. The marker sits about 90 mm above the pen, so the gondola's tilt (up to about 3.5°) would move it almost 5 mm sideways; the tracking turns the marker-to-pen offset by the tilt the model predicts. Learn the marker offset once (More → Camera) with the reference set exactly. Readings that are unsteady or more than 40 mm off are ignored, and the job's log says how often the camera checked and corrected.

**Usable drawing area:** about x 100–1400 mm, y 10–770 mm for the motor positions above (`board.margin_*` in `config/wbot.yaml`; the reasoning is in `wbot/workspace.py`). With `board.area_auto: true` (the default) the margins are recomputed (`wbot/drawarea.py`) whenever the motor positions, the pulley or the gondola geometry change; typing a margin by hand in More → Settings switches this off, "Fit to the motors now" switches it on again. The motors sit only 41 mm above the board and the belts attach 176 mm *above* the pen on gondola V2: near y ≈ 865 the attachment point is level with the pulley centre (belt horizontal, error gain → ∞), and outside x 120–1380 a belt barely carries load. In the lower corners the far belt only carries about 0.3 N (sag!).

## Safety

- Every G-code line passes through `wbot/safety.py` before it is sent (range, servo limits, revolver only with the pen safely up, no relative XY moves).
- Pen servo ±44° (pulse window 1256–1744 µs, the hard limit in the firmware, proven on the board). MG90S: 1000–2000 µs = 180°.
- Always: lift pen → wait → turn revolver → wait → lower pen.
- After power-up Z is at 0° (middle, neither up nor down) and the revolver at −66° (end of window): the first move lifts the pen automatically. Pen up +44°, down −44°; revolver window ±66°, slots −60 / 0 / +60°.
- Emergency stop: space bar or the red button. A lost connection during a move is an emergency stop.
- No end stops, no homing: the allowed area is enforced by the host only.

## Commissioning checklist (real hardware)

1. Counterweights on, gondola at the boot position, power on.
2. Generate the FluidNC config (`firmware-config`), upload it, restart; check the boot log (`Kinematic system: WallPlotter`, `Axis count 4`, no `[MSG:ERR`). Details in [electronics.md](electronics.md).
3. Connect, set the reference, test the servos (More → Servos): pen ±, revolver 1/2/3.
4. Jog in small steps and check the direction (`drive.invert_left/right`).
5. Draw the "calibration grid" or "measuring crosses" dry, then for real; compare with a tape measure and use More → Calibration.

## Over Wi-Fi

The board can run with **power only** and be driven from the PC over Wi-Fi; USB stays as the fallback. FluidNC v3.9.9 offers Telnet (port 23), WebSocket (port 81), and HTTP (port 80). The software speaks the same line protocol as serial (including the real-time bytes `? ! ~ Ctrl-X`).

**One-time setup** (board on USB, console at 115200 baud):

```powershell
.venv\Scripts\python.exe -m wbot wifi-commands --ssid MyNetwork --hostname wbot   # prints only, sends nothing
```

This prints the FluidNC commands (`$Sta/SSID=…`, `$Sta/Password=<YOUR-WIFI-PASSWORD>` for you to fill in, hostname, mode STA, Telnet/WebSocket on) and how to find the IP in the boot log (`Connected - IP is …`). **No password is stored anywhere in the project.** Setting names not confirmed for v3.9.9 are marked `UNVERIFIED`: type `$S` first and check.

**Connect:**

```powershell
.venv\Scripts\python.exe -m wbot probe --board-host wbot.local               # read only: version, axes, $CD comparison
.venv\Scripts\python.exe -m wbot serve --connect wifi --board-host wbot.local
.venv\Scripts\python.exe -m wbot serve --connect wifi --board-host 192.168.1.50 --protocol websocket
```

(`--host` is the HTTP bind address of the UI; the board is `--board-host`.) In the connection options (gear button) choose "Wi-Fi", enter the host (optionally `host:port`), pick Telnet or WebSocket, and connect. If `wbot.local` does not resolve (no mDNS on the PC), use the IP.

**Differences from serial.** Connecting over Wi-Fi does **not reset** the board (no DTR) and there is no boot banner. The firmware position, and thus the reference, survives disconnect and reconnect: if the gondola has not moved since the last save, the reference is restored (with a note, please check). After an emergency stop, a lost connection, or motion since the save, it is gone or "uncertain" and has to be confirmed again. A lost connection during a move is, as with serial, an emergency stop. The watchdog time without data is 8 s over Wi-Fi (5 s serial).

**Testing without hardware (fake board on the network):**

```powershell
.venv\Scripts\python.exe -m wbot sim-server --tcp-port 2323 --ws-port 2324 --speed 20
.venv\Scripts\python.exe -m wbot serve --connect wifi --board-host 127.0.0.1 --board-port 2323
```

The fake board binds `127.0.0.1`; use `--bind 0.0.0.0` only on purpose.

**Security:** FluidNC Telnet and WebSocket have **no login**. Anyone on the same network can drive the board, servos included. Only use a trusted network; never forward the ports to the internet.

## Controlling it with AI (MCP)

An AI assistant (any MCP client) can **draw, show, and operate** the plotter through an MCP server (`wbot/mcp_server.py`) that offers only high-level, safe tools. All motion goes through the same REST/machine layer as the web UI: pen-before-revolver rule, clipping to the usable area, reference requirement, and G-code checks all apply. The AI shares connection and state with the UI (it sees and can stop the same job).

**What the AI can do:** `get_status`, `get_board_info` (board, usable area, colours 1–3; coordinates: origin lower left, x right, y up, mm), `list_patterns`, `preview_drawing` (returns a **PNG** of the planned drawing plus the time estimate so the AI sees what it will draw), `draw_pattern`, `draw_strokes`, `draw_text` (stroke font), `draw_shape` / `draw_shapes` (line, polyline, rectangle, circle, ellipse, polygon, arc, optionally hatched), `draw_svg`, `job_status`, `pause_job`, `resume_job`, `cancel_job` (lifts the pen), `emergency_stop`, `pen_up`, `move_to`, `select_color`. Every drawing tool knows `preview_only` (render, nothing moves) and `dry_run` (pen stays up), clips to the usable area with a warning, and does **not block**: it returns a job id and an estimate, and the AI polls `job_status`. A running job is rejected immediately.

**What the AI deliberately cannot do** (needs a human at the board): send raw G-code, connect or disconnect, set the reference, unlock or reset after an alarm, change the configuration, upload firmware, move servo angles directly.

**Two ways to run it** (one implementation):

1. *Embedded* in the web server at `/mcp` (streamable HTTP). Start `wbot serve`, then register `http://127.0.0.1:8000/mcp` as a streamable-HTTP MCP server in your client:

   ```powershell
   .venv\Scripts\python.exe -m wbot serve
   ```

2. *Standalone* over stdio (`python -m wbot mcp [--api http://127.0.0.1:8000]`): a small process started by the MCP client that forwards to a **running** `wbot serve` (so UI and AI share one machine). `wbot` is not required to be installed; set `PYTHONPATH` to the repository:

   Typical client configuration (the JSON format used by most MCP clients):

   ```json
   {
     "mcpServers": {
       "wbot": {
         "command": "<path-to-this-repo>\\.venv\\Scripts\\python.exe",
         "args": ["-m", "wbot", "mcp", "--api", "http://127.0.0.1:8000"],
         "env": { "PYTHONPATH": "<path-to-this-repo>" }
       }
     }
   }
   ```

**Example prompts:** "Draw a house in blue with a red roof" · "Write HELLO big in the middle" · "Show a preview first, then a dry run, then draw it" · "Draw the calibration grid in black" · "Is the plotter ready? How far along is the job?" · "Stop!" (→ `emergency_stop`).

**Whiteboard quiz (needs a calibrated camera).** The assistant writes a task with an empty answer box, you answer by hand, it reads your answer with the camera. Start it with the `board_quiz` prompt or just ask:

> "Let's do a maths quiz on the whiteboard: give me a task, I write the answer in the box."

1. `ask_on_board(question="7 x 8 = ?")`: writes the task and draws an answer box below it, in empty space the camera found.
2. You write the answer into the box and say "done" in the chat.
3. `read_board_area()`: a sharp, straightened crop of the last answer box plus whether anything is written; the assistant reads your handwriting and says if it is right, then asks the next task.

`find_free_space(width_mm, height_mm)` lists empty places; `read_board_area(x0, y0, x1, y1)` reads any area. The plotter cannot erase, so wipe the board when it is full. Stand aside when you say "done": a person in front of the box is reported, not read.

**Existing writing.** With a calibrated camera every AI drawing is checked against what is already on the board: if it would run over it, the tool refuses with the occupied areas and an empty place nearby, and the assistant asks you whether to draw over it (`allow_overlap=true`) or move it there. The web UI gets the same data from `GET /api/camera/occupancy` (free/written cell grid and boxes) and `POST /api/camera/overlap` (does a drawing hit ink, where to move it).

**Configuration** (`config/wbot.yaml`, section `mcp`, re-read on every call):

| Key | Default | Meaning |
|---|---|---|
| `enabled` | `true` | `false`: `/mcp` answers 503, the stdio server offers only `emergency_stop` |
| `allow_motion` | `true` | `false` = **kill switch**: only status, preview, pause/cancel and emergency stop; nothing moves |
| `max_strokes` / `max_points` | 2000 / 200000 | Per-drawing limits (larger inputs are rejected) |
| `require_confirm_real_hardware` | `false` | `true`: drawing on real hardware (serial/Wi-Fi) only with `confirm=true` from the AI, i.e. after asking you |

**Security.** The endpoint listens only where the web UI listens (default `127.0.0.1`); Host and Origin headers are checked against DNS rebinding. To expose `/mcp` on the network, set a token first: environment variable `WBOT_MCP_TOKEN` before `wbot serve`, then `/mcp` requires `Authorization: Bearer <token>` (configure your client to send that header). The REST API and the web UI themselves still have no login. For the first test with real hardware leave `allow_motion: false` and only look at previews, then set `require_confirm_real_hardware: true` and start with `dry_run`. After an `emergency_stop` a human must check, unlock, and re-confirm the reference. Dependencies: `pip install mcp httpx` (MCP SDK 2.x; included in the `mcp` extra).

## Layout

| Path | Content |
|---|---|
| `wbot/mcp_server.py`, `mcp_tools.py`, `mcp_shapes.py`, `mcp_render.py`, `mcp_mount.py`, `mcp_quiz.py` | AI control over MCP (tools, pipeline, shapes/text, PNG preview, `/mcp` mount, whiteboard quiz) |
| `wbot/config.py`, `config/wbot.yaml` | Configuration (pydantic) |
| `wbot/kinematics.py`, `wbot/gondola.py` | True and naive belt model, pre-distortion (`Mapping`), gondola as a rigid body (tilt) |
| `wbot/servo.py` | Angle ↔ pulse ↔ FluidNC axis, limits |
| `wbot/planner.py`, `drawing.py`, `patterns.py`, `svgimport.py` | Drawing → G-code, test patterns, SVG |
| `wbot/fluidnc/` | Protocol, links (serial, `tcp_link`, `ws_link`, `wifi`), streaming client (character counting) |
| `wbot/sim/` | FluidNC emulator + physical plant ("truth"), fault injection, `netserver` (fake board on the network) |
| `wbot/machine*.py`, `jobs.py`, `safety.py` | Controller, job runner, G-code checks |
| `wbot/api/` | REST + WebSocket |
| `wbot/fluidnc_config.py`, `xmodem_upload.py` | Generate, check, upload the firmware config |
| `ui/` | Web UI (static files, no build step) |
