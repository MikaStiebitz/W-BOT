# W-BOT v2 — Architektur und Schnittstellen

Neubau der Host-Software für den V-Wandplotter (MKS DLC32, FluidNC v3.9.9).
Der alte Code (`wbbot/`, `web/`, `tests/`) ist nur noch Faktenquelle und wird am Ende entfernt.
Neuer Code: `wbot/` (Python-Paket), `ui/` (statische Web-UI, kein Build-Schritt), `wbot_tests/` (pytest), `config/wbot.yaml`.

## Hardware-Fakten (maßgeblich)

* Board 1500 × 1000 mm, Ursprung unten links, X rechts, Y oben, alles in mm.
* Anker (Riemenscheiben-Mittelpunkte, Motoren am Tafelrahmen, 41 mm über der Tafel): links (47, 1041), rechts (1453, 1041). Nutzbar für den Stift: x 120–1380, y 10–750 mm (`wbot/workspace.py`; Gondel V2: die Riemen greifen 176 mm über dem Stift an, bei y = 865 liegt der Angriffspunkt auf Höhe der Scheibenmitte). GT2, 40 Zähne, Teilkreisradius 12,732 mm. steps_per_mm = 200·16/(40·2) = 40.
* FluidNC läuft mit `kinematics: WallPlotter` (naiv: Riemenlänge = Abstand Ankermittelpunkt → Stift). X-Achse = linker Riemen, Y-Achse = rechter Riemen.
* Servo B (Stift): MG90S an gpio.4 (SCL am I2C-Header; IO22 verschleift das Signal, vorläufig), FluidNC-Achse **Z**, ±44° vorerst (mechanischer Anschlag; Hardware-Thread: 1256–1744 µs bewiesen), 1000–2000 µs = 180° (5,556 µs/°), Mitte 1500 µs. Firmware-Pulsfenster = Pulse der Grenzwinkel (1256–1744 µs), Achse −44…+44 (`positive_direction: false`, `mpos_mm: -44`, `max_travel_mm: 88`). Per Config auf ±88° erweiterbar, sobald die Mechanik freigegeben ist.
* Servo A (Revolver): MG90S an IO32, FluidNC-Achse **A**, 3 Farben bei −60/0/+60° mechanisch = Achsenwert 30/90/150 (Achse 0…180 über 1000–2000 µs).
* **Reihenfolge-Regel:** erst Stift heben (und warten), dann Revolver drehen (und warten), dann Stift senken. Nie gleichzeitig. Servos haben keine Rückmeldung → nur absolute Winkel + Wartezeiten (`ServoModel.travel_time_s`).
* Es gibt keine Endschalter, kein Homing, keine Firmware-Softlimits. Der erlaubte Bereich wird **hostseitig** erzwungen.
* Aktive Firmware-Config (Ist-Stand): `backup/config-live-2026-11-20.yaml`. Die neue Config ist schon aktiv (Hinweis des Hardware-Threads).
* Port: COM3 (CH340, 115200). **Entwicklung nie gegen COM3** — nur Simulator. Echte Hardwaretests nur nach Rückfrage beim Maintainer.

## Kernidee: exakte Vorverzerrung (`wbot/kinematics.py`, fertig)

FluidNC rechnet naiv, die Hardware ist tangential + Umschlingung (bis ≈13 mm Fehler). Motoren sehen nur **Riemenlängen-Änderungen**. `Mapping(true, fw, ref_phys, ref_fw)` erzwingt `ΔL_fw = ΔL_true/scale` pro Riemen:

* `mapping.to_firmware(P)` physische Stiftposition → Koordinate, die an FluidNC gesendet wird.
* `mapping.to_physical(F)` Firmware-Koordinate (aus `?`-Status) → echte Stiftposition.
* `mapping.path_to_firmware(points, tol, max_chord, min_chord)` Polylinie mit adaptiver Unterteilung (Sehnenfehler ≤ tol).
* Die **Referenz** (ref_phys, ref_fw) = „der Stift steht physisch bei P0, die Firmware glaubt F0“. F0 wird beim Verbinden per `?` gelesen, P0 gibt der Nutzer an (Referenz-Dialog). Ohne Referenz keine absoluten Fahrten (nur Jog in Firmware-Koordinaten mit Warnung).

**Gondel V2 (`wbot/gondola.py`, `true_model_from_config` in `kinematics.py`):** Die Riemen enden nicht an der Stiftspitze, sondern an zwei Angriffspunkten (x = ∓8 mm, 176 mm über dem Stift; `geometry.attach_*`). Die Gondel ist ein starrer Körper an zwei Riemen und kippt um θ(P) in die statische Gleichgewichtslage: die beiden Riemengeraden und die Schwerkraftlinie durch den Schwerpunkt c = P + R(θ)(com_x, com_h) müssen sich in einem Punkt schneiden (c_x = X_x, 1-D-Sekantenverfahren je Punkt). Riemenlängen = Tangenten-Modell ab den gekippten Angriffspunkten. `TrueModel.position` (Vorwärts) löst Newton auf (x, y, θ) mit numerischer Jacobi-Matrix, Startwert = kippfreies analytisches Modell. Typisch |θ| ≈ 1,7° (max. 3,4°); den Kipp zu ignorieren kostet bis ≈ 35 mm. Die Zeichnung reagiert empfindlich auf den Schwerpunkt (`com_height_mm` 33,8, `com_offset_x_mm` 1,2, aus dem Fusion-Modell, nicht gemessen): 1 mm Fehler ≈ 1–3 mm Zeichenfehler → real nachmessen bzw. per Kalibrierung (`com_height`, `com_x` als optionale freie Gruppen) bestimmen. Vereinfachung: der Schwerpunkt liegt ≈ 30 mm weiter von der Tafel entfernt als die Riemen (außerhalb der Ebene); das 2-D-Modell ignoriert das. `geometry.gondola_tilt: false` = Angriffspunkte starr zum Stift. `pen_offset_mm` ist nur noch eine kleine Korrektur des Angriffsvektors (`[0,0]` = nominal).

## Python-Module und Zuständigkeiten

| Modul | Inhalt | Status |
|---|---|---|
| `wbot/config.py`, `wbot/servo.py`, `wbot/kinematics.py` | Config (pydantic), Servo-Modell, Kinematik | fertig |
| `wbot/fluidnc/link.py` (Basisklasse, fertig), `protocol.py`, `serial_link.py`, `client.py` | Zeilenprotokoll, Seriell-Link, Streaming-Client | Agent P |
| `wbot/sim/emulator.py`, `plant.py` | FluidNC-Emulator (naiv) + physikalische Strecke („Wahrheit“) | Agent S |
| `wbot/drawing.py`, `patterns.py`, `svgimport.py`, `planner.py` | Zeichnung, Testbilder, SVG, Job-Planung → G-Code | Agent G |
| `wbot/fluidnc_config.py`, `wbot/xmodem_upload.py` | Firmware-Config erzeugen/prüfen, Upload | Agent F |
| `wbot/machine.py`, `wbot/api/`, `wbot/cli.py`, `wbot/__main__.py` | Maschinen-Controller, FastAPI + WebSocket, CLI | Hauptthread |
| `ui/` | Web-Oberfläche | Agent W |

Abhängigkeiten nur in Pfeilrichtung: `config → servo → kinematics → {planner, sim, fluidnc_config} → machine → api`. `fluidnc/protocol|link|client` kennen weder Config noch Kinematik.

## Schnittstelle Link/Client (Agent P) — `wbot/fluidnc/`

```python
class LinkError(IOError): ...
class Link(ABC):                       # rohe Byte-Strecke
    name: str
    def open(self) -> None; def close(self) -> None
    def write(self, data: bytes) -> None          # thread-safe, wirft LinkError
    def read(self, timeout: float = 0.05) -> bytes  # b"" bei Timeout, LinkError bei Verlust
    is_open: bool
class SerialLink(Link): __init__(self, port, baudrate=115200)   # pyserial, write_timeout, ein Schreib-Lock
def list_ports() -> list[dict]   # device, description, hwid

# protocol.py — reine Funktionen
@dataclass Status: state:str            # "Idle","Run","Hold","Jog","Alarm","Door","Check","Home","Sleep"
                   substate:int|None, mpos:tuple[float,...]|None, wpos|None, wco|None,
                   feed:float|None, spindle:float|None, planner_free:int|None, rx_free:int|None, raw:str
parse_status(line)->Status|None;  ERROR_TEXT: dict[int,str]; ALARM_TEXT: dict[int,str]
parse_line(line)->Event  # Ok | Error(code,text) | Alarm(code,text) | Status | Message(kind,text) | Banner(text) | Reply(text)

# client.py
class FluidNCClient:
    def __init__(self, link, *, rx_buffer_bytes=127, status_hz=10.0, listener=None)
    def connect(self, timeout=5.0) -> BootInfo     # open, '?' → erste Status; Banner/Version aus Boot- bzw. $I-Antwort
    def close(self)
    state -> ClientState (frozen Snapshot): link ("closed"|"open"|"lost"), machine_state, substate, mpos, feed,
             alarm: tuple[int,str]|None, last_error, last_status_age_s, planner_free, rx_free, firmware:str|None
    def send(self, line, timeout=10.0) -> Reply            # blockiert bis ok/error; thread-safe; wirft nicht bei error:N, sondern Reply.ok False
    def query(self, line, timeout=5.0) -> list[str]        # '$'-Befehle: sammelt Zeilen bis ok (z. B. "$I", "$CD", "$G")
    def stream(self, lines, *, on_progress=None, cancel: threading.Event|None=None, stop_on_error=True) -> StreamResult
              # character counting gegen rx_buffer_bytes; progress(line_index_acked, total); bricht bei cancel ab
              # (cancel: Feed-Hold + Soft-Reset-Strategie, siehe unten)
    def wait_idle(self, timeout=60.0, *, cancel=None) -> bool   # Idle UND alle gestreamten Zeilen quittiert
    # Echtzeit (ein Byte, ohne Zeilenpuffer, sofort):
    def feed_hold(self); def cycle_start(self); def soft_reset(self); def jog_cancel(self)
    def unlock(self) -> bool                                  # "$X" + Verifikation per Status
    def emergency_stop(self)                                   # feed_hold + soft_reset; setzt streamende Aufrufer frei
```
Pflichten: ein Reader-Thread, ein Schreib-Lock (pyserial unter Windows nicht thread-safe), `?`-Polling mit `status_hz` auch während Streaming, Verbindungsverlust → `link="lost"` + Listener-Event (nie Hängen), Timeouts überall, keine ungebundenen Queues. Listener bekommt Events (Status, Message, Alarm, Banner, link-lost). Nach Soft-Reset: Banner abwarten; Alarm/Locked-Zustand korrekt melden (`$X` nötig).

## Schnittstelle Simulator (Agent S) — `wbot/sim/`

```python
class FluidNCEmulator(Link):   # implementiert Link in-process
    def __init__(self, cfg: Config, *, speed=1.0, physical_start=None, true_overrides: dict|None=None, boot_servo_deg=...)
    plant: Plant                # echte Physik
    trace: list[TraceSeg]       # (t, x0,y0,x1,y1, pen_down, color_slot) in physischen mm
    def inject_alarm(code), drop_link(), ...   # Fehlerinjektion für Tests
class Plant:   # tangentiales Modell (TrueModel) mit optional abweichenden Parametern (Anker-/Radius-/Skalenfehler, pen_offset)
    def motor_to_physical(L_fw_belts) -> (x,y); pen_down(angle)->bool
def make_sim_link(cfg, **kw) -> FluidNCEmulator
```
Emulator-Verhalten (FluidNC v3.9.9 nachgebildet): Boot-Banner (`Grbl 3.9 [FluidNC v3.9.9 ...]`, `[MSG:INFO: Kinematic system: WallPlotter]`), `?` → `<Idle|MPos:x,y,z,a|FS:0,0>` (Z und A nur wenn Achsen konfiguriert; sonst nur 3 Werte), Zustände Idle/Run/Hold:0/Hold:1/Jog/Alarm, `ok`/`error:N`, `ALARM:N`, `$X`, `$J=…`, `$I`, `$G`, `$CD`-Minimaldump, `G0 G1 G4 G90 G91 G92 G21 G54 M-Codes`, trapezförmiges Profil mit `acceleration_mm_s2`, Planner-Puffer (16 Blöcke) → `ok` erst bei Platz, **serieller RX-Puffer 128 Byte (Überlauf = Datenverlust + Fehler → testet Character-Counting)**, naive WallPlotter-Kinematik mit Segmentierung `segment_length_mm`, Servo-Achsen mit Feed-abhängiger Bewegung und Clamp auf das Pulsfenster, `!`/`~`/Ctrl-X/0x85 Echtzeit. `speed` skaliert die Zeit (Tests laufen mit 20–100×). Beim Boot: Firmware glaubt `firmware.boot_position`, Gondel steht physisch bei `physical_start` (Default: Boot-Position), Servo-Achsen bei 0 (→ Stift Mitte!).

## Schnittstelle Planer (Agent G)

```python
@dataclass Stroke: pts: np.ndarray (N,2) Board-mm; color: int (0-basiert Slot)
@dataclass Drawing: strokes: list[Stroke]; name: str
    bounds(); transformed(scale=1, rotate_deg=0, dx=0, dy=0); fit_to(rect, keep_aspect=True, margin=0); to_json(); from_json()
# patterns.py
@dataclass Param(id, label, kind: "float"|"int"|"bool"|"choice", default, min, max, choices, unit)
@dataclass Pattern(id, name, description, params: list[Param], build: Callable[[Config, dict], Drawing])
REGISTRY: dict[str, Pattern]
# planner.py
@dataclass PlanOptions: dry_run=False (Stift bleibt oben, aber Fahrten identisch), clip=True, speed_scale=1.0, park_at_end=True, color_map: dict|None
@dataclass PlanLine: text: str; kind: "move"|"travel"|"draw"|"pen"|"color"|"dwell"|"setup"; phys: (x,y)|None; color: int|None; pen_down: bool|None
@dataclass Plan: lines: list[PlanLine]; estimated_s: float; stats: dict; warnings: list[str]
def plan(drawing, cfg, mapping, opts) -> Plan
def servo_gcode(...)  # Hilfen für Stift/Revolver-Befehle, nutzt ServoModel
```
Planer-Pflichten: alles hostseitig auf `cfg.safe_rect()` begrenzt (Clip, Warnung), jede Koordinate via `mapping.path_to_firmware`, Reihenfolge Stift-hoch → Wartezeit → Revolver → Wartezeit → Stift-runter, Jobstart/-ende Stift hoch, Wartezeiten per `G4 P<s>`, Servo-Feed aus `speed_deg_s·60`, G-Code-Zeilen ≤ 60 Zeichen, deterministisch, Schätzzeit aus Beschleunigung. Strichreihenfolge optimieren (nearest-neighbour je Farbe, Farbwechsel minimal).

## Schnittstelle Firmware-Config (Agent F)

`generate_firmware_config(cfg) -> str` (YAML im Format von `backup/config-live-2026-11-20.yaml`, plus Servo A, plus Hinweis-Kommentare), `verify_dump(cfg, dump_text) -> list[Issue]` (Abgleich mit `$CD`-Ausgabe), `xmodem_upload(client_or_link, text)` (`$Xmodem/Receive=config.yaml`), Boot-Log-Prüfung (`Kinematic system: WallPlotter`, keine `[MSG:ERR`).

## WLAN-Anbindung (`tcp_link.py`, `ws_link.py`, `wifi.py`, `sim/netserver.py`)

Das Board läuft am Whiteboard nur mit Strom; der PC verbindet sich per WLAN statt per COM3 (COM bleibt Rückfall).

* `TcpLink(host, port=23, connect_timeout=5)`: rohes TCP, `TCP_NODELAY` (Echtzeit-Bytes nie verzögert), Keepalive (Windows `SIO_KEEPALIVE_VALS` 5 s/2 s, sonst `TCP_KEEP*`), ein Schreib-Lock, `read(timeout)` per `select`. Telnet-IAC-Sequenzen (`IAC WILL/WONT/DO/DONT x`, `IAC SB … IAC SE`, `IAC IAC`) werden zustandsbehaftet aus den Daten gefiltert und höflich abgelehnt (`DONT`/`WONT`). Hostnamen (auch mDNS `fluidnc.local`) werden getrennt aufgelöst, IPv4 zuerst; Fehler → `LinkError` mit Klartext und mDNS-Hinweis. Jeder Socketfehler → `LinkError`, `close()` idempotent.
* `WsLink(host, port=81)`: `websockets.sync.client.connect` (v17 getestet) über einen eigenen, getunten Socket (`proxy=None`, keine Kompression, kein Library-Ping — die Wächter-Zeit des Clients genügt). Text- und Binärframes; reine ASCII-Schreibzugriffe gehen als Text-, alles mit Byte ≥ 0x80 (z. B. `0x85`) als Binärframe. Frames `PING:…`, `CURRENT_ID:…`, `ACTIVE_ID:…` werden verworfen.
* `make_board_link(protocol, host, port=None)` wählt (Port 23/81 je Protokoll). Config: `connection.transport: wifi`, `connection.wifi: {host, port, protocol}`. API: `POST /api/connect {transport:"wifi", host, protocol?, port?}`; `state.connection.port` = `host:port`, zusätzlich `host`, `protocol`.
* `Machine.connect("wifi", …)`: kein Reset beim Verbinden → Referenz wird für **jeden** Nicht-Sim-Transport gespeichert/wiederhergestellt (nur wenn die Firmware-Position ≤ 0,05 mm zur gespeicherten passt). Loopback-Hosts (Fake-Board) nutzen `config/state/reference-fakeboard.json`. Wächter-Zeit 8 s (seriell 5 s), Verbindungs-Timeout 10 s. Verbindungsverlust = wie seriell: `link=lost`, Job `error`, Referenz `uncertain`, Zustand `disconnected`; `connect()` räumt einen toten Client selbst auf, sodass ein Neuverbinden ohne vorheriges „Trennen“ geht. (Dazu: `jobs._finish_cancel` überschreibt einen `error`-Job nicht mehr mit `cancelled`.)
* `wbot sim-server` (`FakeBoard`): ein `FluidNCEmulator` hinter TCP und WebSocket, einmal gebootet (Verbinden resettet nicht, kein Banner), ein Client zugleich, der neueste gewinnt, `drop_client()` als Fehlerinjektion, WebSocket sendet Housekeeping-Frames. Bind `127.0.0.1`, `--bind 0.0.0.0` nur ausdrücklich. Tests: `wbot_tests/test_tcp_link.py`, `test_ws_link.py`, `test_wifi_e2e.py`, `test_wifi_cli.py`.
* `wbot wifi-commands --ssid S --hostname H` druckt nur die einmaligen FluidNC-Konsolenbefehle (kein Passwort).

**Sicherheit:** FluidNC-Telnet/-WebSocket haben keine Authentifizierung; jeder im LAN kann das Board fahren.

**UNVERIFIED an echter Hardware / v3.9.9 (zuerst prüfen):**
1. Telnet (23) nimmt Zeilen und Echtzeit-Bytes wie seriell an und antwortet auf `?` (Annahme aus Doku/Community, nicht am Board geprüft). Ob beim Verbinden ein Willkommens-/Banner-Text kommt, ist offen (der Client verträgt ihn während des Verbindens).
2. WebSocket: Port 81 (v3.x; ab v4 auf Port 80) laut Community-Wiki; ob das Frame-Format (Binär-/Textframes, Zeilenende pro Frame), ob die Housekeeping-Präfixe vollständig sind und ob der Server Binärframes als Eingabe akzeptiert, ist offen. Subprotokoll: keines angeboten (die WebUI nutzt evtl. `arduino`; `WsLink(subprotocols=[…])` vorhanden).
3. Einstellungsnamen: `$Sta/SSID`, `$Sta/Password`, `$Sta/IPMode`, `$Telnet/Enable`, `$Telnet/Port`, `$Http/Enable` stehen in Community-Wikis (ältere Version); `$System/Hostname` vs. `$Hostname` und `$WiFi/Mode` vs. `$Radio/Mode` sowie ein WebSocket-Schalter sind für v3.9.9 nicht belegt (`wifi-commands` markiert sie; `$S` zeigt die echten Namen).
4. Ob mehrere gleichzeitige Telnet-Clients erlaubt sind bzw. ein neuer den alten verdrängt (das Fake-Board: neuester gewinnt).
5. Latenz/Aussetzer im WLAN (ESP32 Power-Save): Wächter 8 s ist eine Schätzung; bei Fehlalarmen `WIFI_WATCHDOG_S` in `machine.py` erhöhen (Not-Halt selbst ist nicht betroffen).

## Maschinen-Controller (Hauptthread) — `wbot/machine.py`

`Machine(cfg)`: verbindet (sim|serial), hält Referenz/Mapping, Servo-Zustand (Stift hoch/unbekannt, Revolver-Slot), Job-Runner (Thread), Not-Halt. Alle Bewegungsbefehle laufen durch einen Sicherheits-Gate (Bereich, Referenz, Alarm, Servo-Reihenfolge).

## HTTP/WebSocket-API (Vertrag für `ui/`)

Basis `/api`, JSON. Fehler: HTTP 4xx/5xx mit `{"error": "<Klartext, deutsch>", "code": "<slug>"}`. Statische UI unter `/`.

| Methode | Pfad | Body → Antwort |
|---|---|---|
| GET | `/api/state` | → State (siehe unten) |
| GET | `/api/ports` | → `[{device, description}]` |
| POST | `/api/connect` | `{transport:"sim"\|"serial"\|"wifi", port?, baudrate?, host?, protocol?:"telnet"\|"websocket", sim?:{speed?, physical_start?:[x,y], perturb?:{anchor_dx, anchor_dy, radius, scale_left, scale_right, pen_dx, pen_dy}}}` → State |
| POST | `/api/disconnect` | → State |
| POST | `/api/reference` | `{x, y}` (Stift steht jetzt physisch hier) → State |
| POST | `/api/jog` | `{dx, dy, feed?}` mm relativ (physisch, wenn referenziert) → `{ok}` |
| POST | `/api/goto` | `{x, y, feed?, pen?: "up"\|"keep"}` → `{ok}` (Stift hebt vorher) |
| POST | `/api/park` | → `{ok}` |
| POST | `/api/pen` | `{state:"up"\|"down"}` oder `{angle}` → State |
| POST | `/api/revolver` | `{slot: 1..3}` oder `{angle}` (hebt Stift automatisch) → State |
| POST | `/api/servo` | `{servo:"pen"\|"revolver", angle}` rohe Testfahrt in Grad (geprüft gegen Limits) → State |
| POST | `/api/hold` · `/api/resume` · `/api/cancel` · `/api/estop` · `/api/unlock` · `/api/reset` | → State |
| POST | `/api/gcode` | `{line}` Rohbefehl (Konsole) → `{replies:[...]}` |
| GET | `/api/patterns` | → `[{id, name, description, params:[Param]}]` |
| POST | `/api/preview` | `{pattern:{id, params}}` oder `{drawing}` + `{layout?:{scale,rotate,dx,dy,fit}}` → `{drawing, bounds, estimated_s, warnings, stats}` |
| POST | `/api/jobs` | wie preview + `{dry_run?, speed_scale?}` → Job |
| GET | `/api/job` | → Job\|null |
| POST | `/api/svg` | `multipart file` → `{drawing}` |
| GET | `/api/config` · PUT `/api/config` | Config als JSON, PUT mit Teil-Patch → Config |
| GET | `/api/firmware-config` | → `text/plain` YAML |
| GET | `/api/simulator` | → Simulator-Info (Trace, Fehler Ist/Soll) oder null |

State:
```json
{"connection":{"status":"disconnected|connecting|connected|error","transport":"sim|serial|null","port":null,"firmware":null,"error":null},
 "machine":{"state":"disconnected|idle|run|hold|jog|alarm|door|check","alarm":null,"busy":false},
 "position":{"firmware":[x,y],"physical":[x,y],"axes":{"Z":0.0,"A":90.0}},
 "reference":{"set":false,"physical":null,"firmware":null},
 "pen":{"angle":0.0,"up":true},"revolver":{"angle":0.0,"slot":1},
 "limits":{"safe_rect":[xmin,ymin,xmax,ymax],"pen":[-87.8,87.8],"revolver":[-90,90]},
 "job":null,"warnings":[]}
```
Job: `{id,name,state:"planning|running|paused|done|cancelled|error",dry_run,progress,line,total,elapsed_s,eta_s,message}`.

WebSocket `/ws`: Server → Client JSON-Nachrichten `{"type":"state","data":State}` (≤10 Hz, bei Änderung), `{"type":"log","level":"info|warn|error|tx|rx","text":str,"t":epoch}`, `{"type":"job","data":Job}`, `{"type":"trace","data":{"seg":[x0,y0,x1,y1,down,color]}}` (Ist-Spur, nur Simulator/Status-basiert). Client sendet nichts.

## KI-Steuerung per MCP (`wbot/mcp_*.py`)

Ein MCP-Server (SDK `mcp` 2.x, `MCPServer`) macht den Plotter für eine KI bedienbar. Er ist ein **Client der
REST-API** (Abschnitt oben), keine zweite Steuerung: Bewegung läuft immer über `Machine`/`JobManager` und damit durch
Sicherheits-Gate, Referenz-Pflicht, Beschnitt und `safety.py`.

* `mcp_server.py` — Werkzeuge (`get_status`, `get_board_info`, `list_patterns`, `preview_drawing`, `draw_pattern`,
  `draw_strokes`, `draw_text`, `draw_shape(s)`, `draw_svg`, `job_status`, `pause_job`, `resume_job`, `cancel_job`,
  `emergency_stop`, `pen_up`, `move_to`, `select_color`), Server-`instructions`, Ressourcen `wbot://board`,
  `wbot://patterns`, stdio-Start. Nicht angeboten (Begründung im Modul-Docstring): G-Code, connect/disconnect,
  set_reference, unlock/reset, Config, Firmware-Upload, Servo-Winkel.
* `mcp_tools.py` — `Api` (httpx-Client; Fehler = deutsche API-Meldung als Tool-Fehler, Webserver down → klare
  Meldung), Eingabevalidierung (Limits aus `config.mcp`), die **Draw-Pipeline** `plan_and_run`: beschneiden →
  `POST /api/preview` (Schätzung, Warnungen) → PNG rendern → `POST /api/jobs` (kehrt sofort zurück).
  Farben: Werkzeuge kennen nur **1-basierte** Slots/Namen (die API/Strokes 0-basiert; Umrechnung hier).
* `mcp_shapes.py` (Formen, Schraffur mit shapely, Strichschrift), `mcp_render.py` (Pillow-PNG: Tafel, nutzbare Fläche,
  Raster, Striche in Stiftfarben, Leerfahrten grau).
* `mcp_mount.py` — `/mcp` (Streamable HTTP) in der FastAPI-App; ruft die API per `httpx.ASGITransport` im Prozess auf.
  Server wird beim ersten Request gebaut (`mcp` wird erst dann importiert), Token `WBOT_MCP_TOKEN` (Bearer), sonst
  Host-/Origin-Prüfung gegen DNS-Rebinding; `mcp.enabled=false` → 503.
* Standalone: `python -m wbot mcp [--api URL]` (stdio) → derselbe Server, httpx gegen einen laufenden `wbot serve`.
* Konfiguration: `config.mcp` (`enabled`, `allow_motion` = Not-Schalter, `max_strokes`, `max_points`,
  `require_confirm_real_hardware`), bei jedem Aufruf aus `GET /api/config` gelesen.
* Bekannte REST-Eigenheit: `POST /api/jobs`, `goto`, `pen` … **blockieren**, während ein Job läuft (sie warten auf
  `_cmd_lock`), statt sofort `job_running` zu melden. Die MCP-Schicht prüft deshalb vorher selbst (`refuse_if_job_running`).

## Kamera (`wbot/camera/`, `wbot/camera_api.py`, `wbot/calibration_tape.py`)

* `CameraService` (eine pro App, `app.state.camera`, `machine.camera`): Quelle (`device` per OpenCV/DirectShow inkl. OBS Virtual Camera, `url`, `sim`, Standbild), immer nur das neueste Bild, Einstellungen in `config/state/camera.json` (nur mit `persist`).
* Tafel ↔ Bild (`geometry.BoardCamera`): Homographie Tafel(z=0) → entzerrte Pixel aus ≥ 4 Punktpaaren (ArUco-Marker an der Tafel: alle vier Ecken je Marker; oder Tafelecken von Hand/automatisch), optional Objektivmodell aus Schachbrett-Aufnahmen. Kamerazentrum aus der Homographie (Brennweite geschätzt) für Punkte vor der Tafel (Gondel-Marker, Parallaxe).
* Entzerrte Draufsicht `GET /api/camera/frame.jpg?view=board` (Rechteck `view_rect`, `px_per_mm`), die UI legt sie in der Brettansicht unter die Zeichnung (Überblenden).
* Tracking: ArUco-Marker auf der Gondel (Höhe vor der Tafel, Versatz zum Stift einlernbar) → WS `{"type":"camera"}`; Warnung, wenn die Gondel im Stillstand > `tracking.warn_mm` neben der Soll-Position steht.
* Auto-Kalibrierung (`autocal.py`): Messkreuze zeichnen → Gondel links/rechts oben parken → jedes Kreuz in einem 4 px/mm-Ausschnitt finden (Vorlage + Geradenfit beider Arme), verdeckte Kreuze aus der anderen Ansicht → `calibration.fit_geometry`. Übernommen wird nur per `POST /api/calibration/apply`. WS `{"type":"autocal"}`.
* Sim-Kamera (`simcam.py`): schräge, verrauschte Kamera filmt die echte Plant-Spur samt Gondel und Markern – damit sind Einmessen, Tracking und Auto-Kalibrierung ohne Hardware getestet (`wbot_tests/test_camera.py`).
* Maßband-Kalibrierung: Muster `tape-points` (Kreuze A–I), nur Abstände messen, Fit von Riemenmaß (gut bestimmt) und Ankern (teilweise) aus Abstandsresiduen.
* MCP: `camera_snapshot` (Draufsicht oder Rohbild, optional mit Overlay); Quiz: `ask_on_board`, `read_board_area`, `find_free_space` (`wbot/mcp_quiz.py`, `wbot/camera/board_read.py`).

**UNVERIFIED an echter Hardware:** echte Webcam/OBS-Indizes und Auflösungen, Marker-Erkennung bei Raumlicht, Genauigkeit der Kreuzmessung mit echtem Stift und Objektiv.

## Qualitätsregeln

* Tests: pytest, `wbot_tests/`, schnell (< 60 s gesamt), Simulator mit hohem `speed`.
* Kein `print` im Bibliothekscode; `logging`. Dateien < 500 Zeilen.
* Deutsch in UI-Texten und Nutzermeldungen, Englisch in Code.
