# W-BOT — Wandplotter-Steuerung (v2)

Host-Software für den V-Wandplotter: MKS DLC32 (ESP32) mit FluidNC v3.9.9, zwei Schrittmotoren
an GT2-Riemen, Stift-Servo (Servo B) und Farb-Revolver (Servo A, 3 Farben).
Web-Oberfläche + API in Python (FastAPI), ohne Build-Schritt.

> Der alte Code (`wbbot/`, `web/`, `tests/`) ist nur noch Faktenquelle und wird entfernt, sobald
> der Hardware-Thread ihn nicht mehr braucht. Der Neubau liegt in `wbot/`, `ui/`, `wbot_tests/`.

## Starten

```powershell
.venv\Scripts\python.exe -m wbot serve                 # Simulator, http://127.0.0.1:8000/
.venv\Scripts\python.exe -m wbot serve --connect serial --port COM3   # echte Hardware (nur mit Absicht!)
.venv\Scripts\python.exe -m wbot ports                 # COM-Ports auflisten
.venv\Scripts\python.exe -m wbot serve --connect wifi --board-host wbot.local   # per WLAN (siehe „Betrieb über WLAN“)
.venv\Scripts\python.exe -m wbot firmware-config > config.yaml   # FluidNC-Config erzeugen
.venv\Scripts\python.exe -m pytest                     # alle Tests (Simulator, keine Hardware)
```

Ohne Argumente startet die Oberfläche **im Simulator**. Der COM-Port wird nur mit
`--connect serial --port …` oder über den Reiter „Seriell“ in der Oberfläche geöffnet.

## Wie die Genauigkeit zustande kommt

FluidNC rechnet naiv: Riemenlänge = Abstand Scheibenmittelpunkt → Stift. Der echte Riemen läuft
tangential von der Scheibe und umschlingt sie (je nach Position Fehler von über 10 mm, nahe der Oberkante bis ≈ 80 mm). Die Motoren
sehen nur *Riemenlängen-Änderungen*; deshalb erzwingt `wbot/kinematics.py` genau diese:
jeder Zielpunkt wird so **vorverzerrt**, dass FluidNCs naive Längenänderung gleich der echten ist
(Anker (47|1041) / (1453|1041) — Motoren oben am Tafelrahmen —, 40 Schritte/mm).
Gondel V2: Die Riemen greifen an zwei Punkten (x = ∓8 mm, 176 mm über dem Stift) an und die Gondel
kippt als starrer Körper in die statische Gleichgewichtslage (`wbot/gondola.py`; ~2° im Mittel,
Ignorieren kostet bis ≈ 35 mm). Der Schwerpunkt (`geometry.com_height_mm`, `com_offset_x_mm`) geht
mit ≈ 1–3 mm Zeichenfehler pro mm Messfehler ein — nachmessen/kalibrieren. Lange Linien werden adaptiv unterteilt
(Sehnenfehler ≤ 0,02 mm). Im Simulator mit echter Physik weicht die gezeichnete Spur um
< 0,05 mm von der Sollkontur ab; ohne Vorverzerrung wären es 12–17 mm.

**Referenz:** Die Firmware kennt keine absolute Position. Beim Einschalten glaubt sie (0|0). Die
Gondel muss deshalb **beim Einschalten dort hängen** (Standard: untere linke Ecke, in
`config/wbot.yaml` unter `firmware.boot_physical` änderbar; dann FluidNC-Config neu erzeugen und
hochladen). Danach in der Oberfläche „Gondel steht jetzt hier“ bestätigen. Das Öffnen des
COM-Ports kann das Board resetten (DTR) — dann ist die Referenz neu zu setzen.
Weicht die angegebene Position zu weit vom Firmware-Nullpunkt ab, lehnt die Software ab und
erklärt warum (sonst ließen sich Teile des Boards gar nicht anfahren).

**Nutzbare Zeichenfläche:** x 120–1380 mm, y 10–750 mm (`board.margin_*` in `config/wbot.yaml`,
Begründung und Rechenwerkzeug in `wbot/workspace.py`). Die Motoren sitzen nur 41 mm über der
Tafel und die Riemen greifen an der Gondel V2 176 mm *über* dem Stift an: nahe y ≈ 865 liegt der
Angriffspunkt auf Höhe der Scheibenmitte (Riemen waagerecht, Fehlerverstärkung → ∞), und außerhalb
x 120–1380 trägt ein Riemen kaum noch Last. In den unteren Ecken trägt der ferne Riemen nur ≈ 0,3 N (Durchhang!).

## Sicherheit

* Jede Zeile G-Code läuft vor dem Senden durch `wbot/safety.py` (Bereich, Servo-Grenzen,
  Revolver nur mit sicher gehobenem Stift, keine relativen XY-Fahrten).
* Stift-Servo vorerst ±44° (Pulsfenster 1256–1744 µs = Hard-Limit in der Firmware, am Board bewiesen; mehr erst nach Freigabe wegen mechanischem Anschlag).
  MG90S: 1000–2000 µs = 180°.
* Reihenfolge immer: Stift heben → warten → Revolver drehen → warten → Stift senken.
* Nach dem Einschalten steht Z auf 0° (Mitte, weder oben noch unten) und der Revolver auf −66° (Fensterende): die erste Fahrt hebt den
  Stift automatisch. Stift oben +44°, unten −44°; Revolver-Fenster ±66°, Slots −60/0/+60°.
* Not-Halt: Leertaste oder roter Button. Verbindungsverlust während einer Fahrt = Not-Halt.
* Keine Endschalter, kein Homing: der erlaubte Bereich wird nur im Host erzwungen.

## Inbetriebnahme-Checkliste (echte Hardware)

1. Gegengewichte dran, Gondel in die Boot-Position hängen, Strom an.
2. FluidNC-Config erzeugen (`firmware-config`), hochladen, neu starten; Boot-Log prüfen
   (`Kinematic system: WallPlotter`, `Axis count 4`, keine `[MSG:ERR`) — `wbot/fluidnc_config.py`
   hat `check_boot_log` und `verify_dump` ($CD).
3. Verbinden, Referenz setzen, Servo-Test (Reiter „Servos“): Stift ±, Revolver 1/2/3.
4. Jog mit kleinen Schritten, Drehrichtung prüfen (`drive.invert_left/right`).
5. Testbild „Kalibrier-Gitter“ oder „Messkreuze“ im Trockenlauf, dann echt; mit Maßband
   vergleichen.

## Betrieb über WLAN

Das Board kann am Whiteboard **nur mit Strom** laufen und vom PC per WLAN gesteuert werden; COM3 bleibt
der Rückfallweg. FluidNC (v3.9.9) bietet Telnet (Port 23), WebSocket (Port 81) und HTTP (Port 80).
Die Software spricht dasselbe Zeilenprotokoll wie seriell (auch die Echtzeit-Bytes `? ! ~ Ctrl-X`).

**Einmalig einrichten** (Board per Kabel, Konsole 115200 Baud):

```powershell
.venv\Scripts\python.exe -m wbot wifi-commands --ssid MeinWLAN --hostname wbot   # NUR Ausgabe, sendet nichts
```

Das gibt die FluidNC-Befehle aus (`$Sta/SSID=…`, `$Sta/Password=<DEIN-WLAN-PASSWORT>` zum selbst Einsetzen,
Hostname, Modus STA, Telnet/WebSocket an) und sagt, wie die IP im Boot-Log (`Connected - IP is …`) zu finden ist.
Ein Passwort steht nirgends im Projekt. Einstellungsnamen, die für v3.9.9 nicht belegt sind, sind mit
`UNVERIFIED` markiert: erst `$S` tippen und prüfen, dann setzen.

**Verbinden:**

```powershell
.venv\Scripts\python.exe -m wbot probe --board-host wbot.local            # nur lesen: Version, Achsen, $CD-Abgleich
.venv\Scripts\python.exe -m wbot serve --connect wifi --board-host wbot.local
.venv\Scripts\python.exe -m wbot serve --connect wifi --board-host 192.168.1.50 --protocol websocket
```

(`--host` ist weiter die HTTP-Bind-Adresse der Oberfläche, das Board heißt `--board-host`.) In der Oberfläche:
„WLAN“ wählen, Host eintragen (optional `host:port`), Telnet oder WebSocket, „Verbinden“. Host und Protokoll
werden im Browser gemerkt. Funktioniert `wbot.local` nicht (kein mDNS/Bonjour am PC), die IP nehmen.
Standardwerte stehen in `config/wbot.yaml` unter `connection.wifi`.

**Unterschiede zu seriell:** Das Verbinden per WLAN setzt das Board **nicht zurück** (kein DTR) und es kommt
kein Boot-Banner. Die Firmware-Position und damit die Referenz überleben ein Trennen/Neuverbinden: ist die
Gondel seit dem letzten Speichern nicht bewegt worden, wird die Referenz wiederhergestellt (Hinweis in der
Oberfläche, bitte prüfen). Nach Not-Halt, Verbindungsverlust oder Bewegung seit dem Speichern ist sie weg bzw.
„unsicher“ und muss neu bestätigt werden. Ein Verbindungsverlust während einer Fahrt ist wie seriell ein
Not-Halt: Job abgebrochen (`error`), Referenz unsicher; das Board arbeitet nur noch seinen Puffer ab. Die
Wächter-Zeit ohne Daten beträgt per WLAN 8 s (seriell 5 s); Not-Halt-Bytes gehen sofort raus.

**Testen ohne Hardware (Fake-Board im Netz):**

```powershell
.venv\Scripts\python.exe -m wbot sim-server --tcp-port 2323 --ws-port 2324 --speed 20   # Emulator hinter Telnet/WebSocket
.venv\Scripts\python.exe -m wbot serve --connect wifi --board-host 127.0.0.1 --board-port 2323
```

(oder in der Oberfläche „WLAN“, Host `127.0.0.1:2323`). Der komplette Weg Oberfläche → Machine → TcpLink →
Netz → Emulator läuft damit heute; `--protocol websocket --board-port 2324` testet den WebSocket-Weg samt
`PING:`/`CURRENT_ID:`/`ACTIVE_ID:`-Frames. Das Fake-Board bindet `127.0.0.1`; `--bind 0.0.0.0` nur mit Absicht.
Dessen Referenz landet in `config/state/reference-fakeboard.json`, nie in der des echten Boards.

**Sicherheit:** FluidNC-Telnet und -WebSocket haben **keine Anmeldung**. Jeder im selben Netz kann das Board
fahren (inkl. Servos). Nur in einem vertrauenswürdigen Netz betreiben, nicht ins Internet weiterleiten.

**Noch nicht an echter Hardware geprüft (UNVERIFIED):** das genaue Verhalten von FluidNC v3.9.9 über WLAN,
siehe `docs/ARCHITECTURE.md`, Abschnitt „WLAN-Anbindung“.

## KI-Steuerung per MCP

Eine KI (Claude Code, Claude Desktop) kann den Plotter **zeichnen lassen, zeigen und bedienen**: über einen
MCP-Server (`wbot/mcp_server.py`), der nur **hochwertige, sichere Werkzeuge** anbietet. Alle Bewegungen laufen durch
dieselbe REST-/Machine-Schicht wie die Web-Oberfläche — Stift-vor-Revolver-Regel, Beschnitt auf die nutzbare
Fläche, Referenz-Pflicht und G-Code-Prüfung (`wbot/safety.py`) gelten unverändert. Die KI teilt sich Verbindung
und Zustand mit der Oberfläche (sie sieht und stoppt denselben Job).

**Was die KI kann:** `get_status`, `get_board_info` (Tafel, nutzbare Fläche, Farben 1–3, Koordinaten: Ursprung unten
links, x rechts, y oben, mm), `list_patterns`, `preview_drawing` (liefert ein **PNG** der geplanten Zeichnung samt
Schätzzeit, damit die KI sieht, was sie zeichnen wird), `draw_pattern`, `draw_strokes`, `draw_text` (Strichschrift),
`draw_shape` / `draw_shapes` (Linie, Polylinie, Rechteck, Kreis, Ellipse, Polygon, Bogen, optional schraffiert),
`draw_svg`, `job_status`, `pause_job`, `resume_job`, `cancel_job` (hebt den Stift), `emergency_stop`, `pen_up`,
`move_to`, `select_color`. Alle Zeichen-Werkzeuge kennen `preview_only` (nur rendern, nichts bewegt sich) und
`dry_run` (Stift bleibt oben), beschneiden auf die nutzbare Fläche mit Warnung und **blockieren nicht**: sie liefern
Job-ID und Schätzung zurück, die KI fragt `job_status` ab. Läuft schon ein Job, wird sofort abgelehnt.

**Was die KI bewusst nicht kann** (braucht einen Menschen am Board): rohen G-Code senden, verbinden/trennen,
Referenz setzen, nach Alarm entsperren/zurücksetzen, Konfiguration ändern, Firmware hochladen, Servo-Winkel direkt
fahren. Fehlt etwas davon (nicht verbunden, keine Referenz, Alarm), sagt das Werkzeug es auf Deutsch und die KI
soll es dir ausrichten.

**Zwei Betriebsarten** (eine Implementierung):

1. *Eingebunden* in den Webserver unter `/mcp` (Streamable HTTP, ruft die API ohne Netzwerk im Prozess auf):

   ```powershell
   .venv\Scripts\python.exe -m wbot serve
   claude mcp add --transport http wbot http://127.0.0.1:8000/mcp
   ```

2. *Standalone* per stdio (`python -m wbot mcp [--api http://127.0.0.1:8000]`): ein kleiner Prozess, den der
   MCP-Client startet und der an einen **laufenden** `wbot serve` weiterleitet (so teilen sich Oberfläche und KI
   dieselbe Maschine). Läuft der Webserver nicht, melden die Werkzeuge das klar („Der W-BOT-Webserver ist nicht
   erreichbar … `python -m wbot serve` starten“). Da `wbot` nicht als Paket installiert ist, `PYTHONPATH` setzen:

   ```powershell
   claude mcp add wbot -e PYTHONPATH="C:\Users\Mika Stiebitz\Documents\wbbot" -- "C:\Users\Mika Stiebitz\Documents\wbbot\.venv\Scripts\python.exe" -m wbot mcp
   ```

   Claude Desktop (`claude_desktop_config.json`):

   ```json
   {
     "mcpServers": {
       "wbot": {
         "command": "C:\\Users\\Mika Stiebitz\\Documents\\wbbot\\.venv\\Scripts\\python.exe",
         "args": ["-m", "wbot", "mcp", "--api", "http://127.0.0.1:8000"],
         "env": { "PYTHONPATH": "C:\\Users\\Mika Stiebitz\\Documents\\wbbot" }
       }
     }
   }
   ```

**Beispiel-Prompts:** „Zeichne ein Haus in Blau mit rotem Dach“ · „Schreibe HALLO groß in die Mitte“ · „Zeig mir
zuerst eine Vorschau, mach dann einen Trockenlauf und zeichne es danach“ · „Zeichne den Kalibrier-Raster in Schwarz“ ·
„Ist der Plotter bereit? Wie weit ist der Job?“ · „Stopp!“ (→ `emergency_stop`).

**Konfiguration** (`config/wbot.yaml`, Abschnitt `mcp`, wird bei jedem Aufruf neu gelesen):

| Schlüssel | Standard | Bedeutung |
|---|---|---|
| `enabled` | `true` | `false`: `/mcp` antwortet 503, der stdio-Server bietet nur `emergency_stop` |
| `allow_motion` | `true` | `false` = **Not-Schalter**: nur Status, Vorschau, Pause/Abbruch und Not-Halt, nichts bewegt sich |
| `max_strokes` / `max_points` | 2000 / 200000 | Obergrenzen pro Zeichnung (größere Eingaben werden abgelehnt) |
| `require_confirm_real_hardware` | `false` | `true`: Zeichnen auf echter Hardware (seriell/WLAN) nur mit `confirm=true` der KI, also nach Rückfrage bei dir |

**Sicherheitshinweise:** Der Endpunkt hört nur dort, wo die Web-Oberfläche hört (Standard `127.0.0.1`); Host- und
Origin-Header werden gegen DNS-Rebinding geprüft. Soll `/mcp` auch aus dem Netz erreichbar sein, vorher ein Token
setzen: Umgebungsvariable `WBOT_MCP_TOKEN` vor `wbot serve`, dann verlangt `/mcp` `Authorization: Bearer <Token>`
(`claude mcp add --transport http wbot http://<host>:8000/mcp --header "Authorization: Bearer <Token>"`). Die REST-API
und die Web-Oberfläche selbst haben weiterhin keine Anmeldung. Beim ersten Test mit echter Hardware:
`allow_motion: false` lassen und nur Vorschauen ansehen, dann `require_confirm_real_hardware: true` setzen und
zunächst mit `dry_run` fahren. Nach einem `emergency_stop` muss ein Mensch prüfen, entsperren und die Referenz
neu bestätigen. Abhängigkeit: `pip install mcp httpx` (MCP-SDK 2.x).

## Aufbau

| Pfad | Inhalt |
|---|---|
| `wbot/mcp_server.py`, `mcp_tools.py`, `mcp_shapes.py`, `mcp_render.py`, `mcp_mount.py` | KI-Steuerung per MCP (Werkzeuge, Pipeline, Formen/Text, PNG-Vorschau, `/mcp`-Einbindung) |
| `wbot/config.py`, `config/wbot.yaml` | Konfiguration (pydantic) |
| `wbot/kinematics.py`, `wbot/gondola.py` | echtes + naives Riemenmodell, Vorverzerrung (`Mapping`), Gondel als starrer Körper (Kipp) |
| `wbot/servo.py` | Winkel ↔ Puls ↔ FluidNC-Achse, Grenzen |
| `wbot/planner.py`, `drawing.py`, `patterns.py`, `svgimport.py` | Zeichnung → G-Code, Testbilder, SVG |
| `wbot/fluidnc/` | Protokoll, Links (seriell, `tcp_link`, `ws_link`, `wifi`), Streaming-Client (Character-Counting) |
| `wbot/sim/` | FluidNC-Emulator + physikalische Strecke („Wahrheit“), Fehlerinjektion, `netserver` (Fake-Board im Netz) |
| `wbot/machine.py`, `jobs.py`, `safety.py` | Controller, Job-Runner, G-Code-Prüfung |
| `wbot/api/` | REST + WebSocket |
| `wbot/fluidnc_config.py`, `xmodem_upload.py` | Firmware-Config erzeugen/prüfen/hochladen |
| `ui/` | Web-Oberfläche (`ui/dev/` = Mock-Backend zur UI-Entwicklung) |
| `docs/ARCHITECTURE.md` | Schnittstellen und API-Vertrag |
