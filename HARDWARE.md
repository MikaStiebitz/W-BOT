# Verkabelung und Inbetriebnahme

MKS DLC32 V2.1 (ESP32) mit FluidNC, zwei TMC2209 im Standalone-Betrieb, zwei
MG90S-Servos.

> **Vor dem ersten Einschalten:** Abschnitt [„Was hier nicht verifiziert
> ist"](#was-hier-nicht-verifiziert-ist) am Ende lesen. Drei Angaben stammen
> aus der Dokumentation, nicht von deinem Board — sie stehen dort mit dem
> jeweiligen Prüfbefehl.

---

## Übersicht

```
   24 V / 5 A ──► DC-Buchse (5,5 × 2,1, Pluspol innen)
                       │
                  ┌────┴─────────────────────────────────┐
                  │        MKS DLC32 V2.1 (ESP32)        │
                  │                                      │
   Motor LINKS ───┤ X-Treibersockel   TMC2209            │
   Motor RECHTS ──┤ Y-Treibersockel   TMC2209            │
                  │ Z-Treibersockel   ── leer ──         │
                  │                                      │
   Servo B ───────┤ EXP1  gpio.25   (Stift heben/senken) │
   Servo A ───────┤ TTL   gpio.32   (Farbrevolver)       │
                  │                                      │
   PC ────────────┤ USB (CH340, 115200)                  │
   WLAN ──────────┤ HTTP 80 · WebSocket 81 · Telnet 23   │
                  └──────────────────────────────────────┘
```

Die Achszuordnung ist **nicht frei wählbar** — sie steht so in der erzeugten
FluidNC-Config:

```yaml
kinematics:
  wall_plotter:
    left_axis: 0     # X  ->  linker Riemen
    right_axis: 1    # Y  ->  rechter Riemen
```

Der Motor am **X-Sockel zieht den linken Riemen**, der am **Y-Sockel den
rechten**. Vertauscht spiegelt jede Zeichnung.

---

## 1. Stromversorgung

| | |
|---|---|
| Netzteil | 24 V / 5 A, Hohlstecker 5,5 × 2,1 mm, **Pluspol innen** |
| Anschluss | DC-Buchse der DLC32 |

**Servos brauchen 5 V, nicht 24 V.** Zwei MG90S ziehen im Anlauf zusammen
leicht über 1 A. Der 5-V-Regler der DLC32 versorgt eigentlich nur die Logik —
er kann das, muss aber nicht. Wenn die Servos zucken oder das Board beim
Stiftheben resettet, ist das die Ursache:

* **Sauber:** eigenes 5-V-Step-Down (BEC, ≥ 2 A) aus den 24 V. Servo-Plus und
  ‑Minus daran, **Signal** weiter ans Board, und **GND von BEC und Board
  verbinden** — ohne gemeinsame Masse ist das PWM-Signal bezugslos und der
  Servo läuft in den Anschlag.
* **Fürs erste Testen:** 5 V vom Board, aber nur einen Servo gleichzeitig.

---

## 2. Treiber einsetzen (TMC2209, Standalone)

**Immer stromlos.** Ein Treiber, der unter Spannung gesteckt oder gezogen
wird, ist in aller Regel sofort defekt — genauso, wenn ein Motor bei
eingeschaltetem Board abgezogen wird.

1. **Orientierung** — der `EN`-Pin des Moduls muss auf die `EN`-Markierung des
   Sockels. Verkehrt herum stirbt der Treiber beim Einschalten. Beide Treiber
   zeigen in dieselbe Richtung.
2. **Microstepping auf 1/16.** Über die Jumper unter dem Sockel (MS1/MS2). Beim
   TMC2209 ist die Tabelle *nicht* die vom TMC2208:

   | MS2 | MS1 | Schritte |
   |---|---|---|
   | L | L | 1/8 ← Werkszustand |
   | L | H | 1/32 |
   | H | L | 1/64 |
   | **H** | **H** | **1/16 ← das hier** |

   Ohne Jumper bekommst du 1/8 und damit den **halben Weg** — `steps_per_mm`
   in `config/machine.yaml` steht auf 40, was 1/16 voraussetzt.

   *Prüfen ohne Messen:* die Kalibrierung fittet einen Skalierungsfaktor `k`
   pro Seite und begrenzt ihn auf 0,90–1,10. Läuft `k` gegen die Grenze oder
   konvergiert der Fit nicht, ist fast immer das Microstepping falsch.
3. **Vref ≈ 0,85 V** (aus deiner Spezifikation) am Trimmer gegen GND messen —
   **mit anliegenden 24 V**, Motor angeschlossen, aber in Ruhe. Über USB
   allein liegt keine Motorspannung an, die Messung wäre wertlos. Nicht am
   Poti drehen, während der Motor läuft.

   Der Strom, der aus einer Vref folgt, hängt vom Rsense des konkreten Moduls
   ab — die 0,85 V gelten für dein Modul, nicht allgemein.

---

## 3. Motoren

NEMA 17 17CS04A-170E, vierdrahtig bipolar. Entscheidend ist nur, dass die
beiden **Phasenpaare** zusammenbleiben; welches Paar auf A und welches auf B
liegt, ändert nur die Drehrichtung.

**Paare finden, ohne Datenblatt:** zwei Drähte gegeneinander kurzschließen und
die Welle von Hand drehen. Spürbarer Widerstand → die beiden gehören zusammen.
Kein Widerstand → anderes Paar probieren.

Drehrichtung stimmt nicht? Nicht umstecken, sondern in `config/machine.yaml`:

```yaml
drive:
  invert_left: true      # oder invert_right
```

Das erzeugt `direction_pin: I2SO.2:low` in der Firmware-Config.

Der **Z-Sockel bleibt leer** — der Stift hängt an einem Servo, nicht an einem
Schrittmotor.

---

## 4. Servos

| Servo | Funktion | Pin | Steckplatz |
|---|---|---|---|
| **B** | Stift: `Z0` = unten, `Z20` = oben | `gpio.25` | EXP1 (LCD_CS) |
| **A** | Revolver: `A30` / `A90` / `A150` = Farbe 1 / 2 / 3 | `gpio.32` | TTL/Laser-Klemme |

Beide Pins sind auf dem ESP32 vollwertige Ausgänge (ein Test hält fest, dass
hier nie GPIO 34–39 landen — die sind eingangsseitig und ein Servo daran wäre
lautlos tot).

**EXP1 belegt den Display-Anschluss.** Solange Servo B dort steckt, kein LCD.

Jeder Servo: Signal an den Pin, 5 V und GND wie in Abschnitt 1. Die
Steckerbelegung der TTL-Klemme steht auf dem Board — vor dem Anstecken
ansehen, ein vertauschtes 5 V/GND kostet den Servo.

Die Winkel `30/90/150` statt der mechanischen `−60/0/+60` sind kein Fehler:
FluidNC-Achsen können ohne Referenzfahrt nicht ins Negative, deshalb ist der
Bereich um +90° verschoben. Mechanisch ändert sich nichts.

---

## 5. Riemen und Gegengewichte

* GT2 offen, 6 mm, über das 40‑Zahn‑Rad — **nicht** auf eine Spule. Deshalb ist
  der Riemenweg exakt linear zur Motordrehung.
* Loses Ende je Seite mit ≈ 80 g Gegengewicht.
* Die beiden Klemmpunkte an der Gondel sitzen 12 mm versetzt; der kinematische
  Punkt ist ihre Mitte.

**Gegengewichte anhängen, bevor die Motoren Strom bekommen.** Ein
stromloser Motor hält nichts — die Gondel fällt.

---

## 6. Verbindung zur Software

```bash
# USB
wbbot serve --port COM5

# WLAN (FluidNC im STA-Modus)
wbbot serve --host 192.168.1.42

# ohne Hardware
wbbot serve
```

Dauerhaft in `config/machine.yaml`:

```yaml
connection:
  transport: serial      # serial | websocket | simulator
  serial:
    port: COM5
    baudrate: 115200
```

Welcher COM-Port: Windows-Gerätemanager → *Anschlüsse (COM & LPT)* →
`USB-SERIAL CH340`.

---

## 7. Reihenfolge der Inbetriebnahme

Diese Reihenfolge ist so gewählt, dass jeder Fehler auffällt, bevor er etwas
beschädigen kann.

**1 — Firmware und Config**

```bash
wbbot fluidnc-config -o config/fluidnc/config.yaml
```

Datei über die FluidNC-WebUI hochladen, Board neu starten.

**2 — Config gegen das Board prüfen.** Der eine Schritt, den du nicht
überspringen solltest:

```
$CD
```

Ausgabe speichern und vergleichen:

```python
from wbbot.config import load_config
from wbbot.driver.fluidnc_config import verify_against_controller
print(verify_against_controller(load_config(), open("dump.yaml").read()))
```

Meldet fehlende oder abweichende Schlüssel im Klartext. Weichen Namen ab: ein
Schema in `wbbot/driver/fluidnc_config.py` ergänzen, **nicht** die erzeugte
Datei von Hand ändern — sie wird überschrieben.

**3 — Servos zuerst, ohne Riemen.** Bewegt sich nur der Stift.

```gcode
G1 Z20 F3000     ; Stift oben
G1 Z0  F3000     ; Stift unten
G1 A30 F3000     ; Farbe 1
G1 A90 F3000     ; Farbe 2
G1 A150 F3000    ; Farbe 3
```

Oder im Web-UI unter *Kalibrieren → Servos einstellen*. Der Stift muss sicher
aufsetzen, aber nicht pressen — zu viel Druck spreizt die Spitze und drückt
die Gondel vom Board weg.

**4 — Motoren, noch ohne Riemen.** Kurze Fahrten, Drehrichtung prüfen,
gegebenenfalls `invert_left` / `invert_right` setzen.

**5 — Riemen und Gegengewichte anbringen**, Gondel von Hand an eine bekannte
Stelle hängen.

**6 — Kalibrieren.** Zwei Wege:

* *Ecken-Kalibrierung* (≈ 2 min): Gondel manuell in alle vier Boardecken
  fahren, jeweils bestätigen. Fittet die Ankerpositionen.
* *Messmuster* (≈ 20 min): Maschine zeichnet nummerierte Kreuze, du misst sie
  mit dem Massband. Fittet alle zehn Parameter und wählt anhand des
  Restfehlers zwischen naivem und Tangentenmodell.

Erst danach entscheidet sich, ob die Vorverzerrung überhaupt gebraucht wird —
das ist eine Messfrage, keine Theoriefrage.

---

## Was hier nicht verifiziert ist

Drei Dinge stammen aus der Dokumentation und nicht von deinem Board. Alle drei
haben einen Prüfbefehl:

| | Prüfen mit |
|---|---|
| **I2SO-Pinbelegung** der Treiber (`I2SO.0/1/2/5/6`). Standard für DLC32 V2.1, aber Revisionen unterscheiden sich. | `$CD` — Abschnitt `axes:` vergleichen |
| **`wall_plotter`-Schlüsselnamen.** Zwischen FluidNC 3.6 und 3.7 von `wallplotter` zu `wall_plotter` gewandert; deshalb gibt es beide Schemata. | `$CD` bzw. `verify_against_controller()` |
| **Steckerbelegung der TTL-Klemme.** Auf dem Board-Silkscreen ablesen. | Sichtprüfung vor dem Anstecken |

Passt Punkt 1 oder 2 nicht, lädt FluidNC die Datei nicht — und fällt dabei
**still auf seine eingebauten Defaults zurück**. Das sieht aus, als sei alles
in Ordnung, fährt die Maschine aber mit der falschen Kinematik. Deshalb `$CD`
nach jedem Config-Upload.

---

## Sicherheit

* **Nie unter Spannung** Treiber oder Motoren stecken/ziehen.
* **Gegengewichte vor dem Einschalten** anbringen.
* Es gibt **keine Endschalter**. Homing und Firmware-Softlimits sind
  ausgeschaltet, die Software erzwingt den erlaubten Bereich hostseitig —
  vor jeder erzeugten Koordinate und noch einmal im G-Code-Writer. Schalte
  `soft_limits` in der Firmware nicht ein, solange es keinen verlässlichen
  Maschinennullpunkt gibt.
* **Not-Halt:** Leertaste, der große Button im UI, oder das MCP-Werkzeug.
* Reißt die Verbindung während einer Bewegung ab, geht die Software in den
  Not-Halt — nicht in eine Pause. Eine Position, die niemand kennt, lässt sich
  nicht gefahrlos fortsetzen.
