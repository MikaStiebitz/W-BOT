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

## Aufbau

| Pfad | Inhalt |
|---|---|
| `wbot/config.py`, `config/wbot.yaml` | Konfiguration (pydantic) |
| `wbot/kinematics.py`, `wbot/gondola.py` | echtes + naives Riemenmodell, Vorverzerrung (`Mapping`), Gondel als starrer Körper (Kipp) |
| `wbot/servo.py` | Winkel ↔ Puls ↔ FluidNC-Achse, Grenzen |
| `wbot/planner.py`, `drawing.py`, `patterns.py`, `svgimport.py` | Zeichnung → G-Code, Testbilder, SVG |
| `wbot/fluidnc/` | Protokoll, serieller Link, Streaming-Client (Character-Counting) |
| `wbot/sim/` | FluidNC-Emulator + physikalische Strecke („Wahrheit“), Fehlerinjektion |
| `wbot/machine.py`, `jobs.py`, `safety.py` | Controller, Job-Runner, G-Code-Prüfung |
| `wbot/api/` | REST + WebSocket |
| `wbot/fluidnc_config.py`, `xmodem_upload.py` | Firmware-Config erzeugen/prüfen/hochladen |
| `ui/` | Web-Oberfläche (`ui/dev/` = Mock-Backend zur UI-Entwicklung) |
| `docs/ARCHITECTURE.md` | Schnittstellen und API-Vertrag |
