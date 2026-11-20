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
   Motor LINKS ───┤ X-Motor    (Treibersockel X, TMC2209)│
   Motor RECHTS ──┤ Y1-Motor   (Treibersockel Y, TMC2209)│
                  │ Y2-Motor   ── leer ──                │
                  │ Z-Motor    ── leer, kein Treiber ──  │
                  │                                      │
   Servo A ───────┤ TTL-Klemme      gpio.32  (Revolver)  │
   Servo B ───────┤ Touch-screen    gpio.25  (Stift)     │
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
2. **Nur X und Y bestücken.** Der Z-Sockel bleibt leer — der Stift hängt an
   einem Servo. Ein dritter Treiber dort schadet nicht, wird aber nie
   angesteuert und heizt nur.

3. **Microstepping auf 1/16** — über die **DIP-Schalter** neben jedem Sockel
   (`ON | 1 2 3`), nicht über Jumper. Beim TMC2209 ist die Tabelle *nicht* die
   vom TMC2208:

   | MS2 | MS1 | Schritte |
   |---|---|---|
   | L | L | 1/8 ← Werkszustand |
   | L | H | 1/32 |
   | H | L | 1/64 |
   | **H** | **H** | **1/16 ← das hier** |

   **Welcher DIP-Schalter auf MS1 bzw. MS2 geht und ob `ON` high oder low
   bedeutet, steht nicht auf dem Board** — das ist boardspezifisch und gehört
   zu den Dingen, die du messen musst statt zu raten. Der definitive Test
   steht unten unter [„Microstepping verifizieren"](#microstepping-verifizieren).

   Falsches Microstepping heißt: der halbe (1/8) oder doppelte (1/32) Weg.
   `steps_per_mm` in `config/machine.yaml` steht auf 40 und setzt 1/16 voraus.

   *Fällt auch später noch auf:* die Kalibrierung fittet einen
   Skalierungsfaktor `k` pro Seite und begrenzt ihn auf 0,90–1,10. Läuft `k`
   gegen die Grenze oder konvergiert der Fit nicht, ist es fast immer das
   Microstepping.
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

**Welche Motorbuchse:** die Platine hat vier Motoranschlüsse, aber nur drei
Treibersockel — `Y1-Motor` und `Y2-Motor` hängen beide am Y-Treiber (für
Maschinen mit zwei Portalmotoren). Für den V-Plotter:

| Motor | Buchse | Treibersockel |
|---|---|---|
| links | `X-Motor` | X |
| rechts | `Y1-Motor` | Y |
| — | `Y2-Motor` | bleibt frei |
| — | `Z-Motor` | bleibt frei |

---

## 4. Servos

| Servo | Funktion | Pin | Steckplatz |
|---|---|---|---|
| **A** | Revolver: `A30` / `A90` / `A150` = Farbe 1 / 2 / 3 | `gpio.32` | **TTL-Klemme** (oben rechts, `S-TTL-Vin`) |
| **B** | Stift: `Z0` = unten, `Z20` = oben | `gpio.25` | **Touch-screen-Header** (rechte Kante) |

Beide Pins sind auf dem ESP32 vollwertige Ausgänge (ein Test hält fest, dass
hier nie GPIO 34–39 landen — die sind eingangsseitig und ein Servo daran wäre
lautlos tot).

### Es gibt kein „EXP1" auf diesem Board

`EXP1` ist RAMPS-/SKR-Nomenklatur. Die DLC32 V2.1 hat stattdessen die beiden
Header an der rechten Kante, auf dem Board als **`Touch screen`** beschriftet —
dort liegen die Display-Signale, und damit auch `LCD_CS` = `gpio.25`.

Solange Servo B dort hängt, ist kein Display anschließbar.

**Welcher physische Pin des Headers `gpio.25` führt, lässt sich dem Aufdruck
nicht entnehmen.** Zwei Wege:

* Pinout/Schaltplan der DLC32 V2.1 bei Makerbase nachschlagen, oder
* [ausmessen](#gpio25-am-touch-screen-header-finden) — dauert zwei Minuten und
  ist zuverlässiger als eine Tabelle für die falsche Boardrevision.

Der Pin ist ohnehin **eine Zeile in `config/machine.yaml`**:

```yaml
servo:
  pen:
    output_pin: gpio.25      # was du findest, kommt hier rein
```

Findest du einen bequemeren freien Ausgang (der `BEEPER`- oder
`SPINDLE`-Anschluss wären Kandidaten), trag ihn dort ein und erzeuge die
FluidNC-Config neu. Ein Test prüft, dass kein eingangsseitiger Pin durchrutscht.

### gpio.25 am Touch-screen-Header finden

Ohne Oszilloskop, nur mit einem Multimeter im Gleichspannungsbereich:

1. Servos abziehen, Board über USB versorgen, Config aufgespielt.
2. `G1 Z0 F3000` senden (Stift unten = 1 ms Puls bei 50 Hz = 5 % Tastgrad).
3. Reihum die Pins des Touch-screen-Headers gegen GND messen. Der gesuchte
   Pin steht bei etwa **0,17 V**.
4. `G1 Z20 F3000` senden (2 ms = 10 %). Derselbe Pin springt auf etwa
   **0,33 V**. Alle anderen bleiben, wo sie waren.

Der Sprung von ~0,17 auf ~0,33 V ist eindeutig — ein Multimeter mittelt das
PWM-Signal, und nur dieser eine Pin ändert sich mit dem Kommando.

**Nicht ins Blaue stecken:** vertauschtes 5 V und GND kostet den Servo, und
auf dem Display-Header liegen 3,3-V-Logiksignale, die eine Fehlbeschaltung
übelnehmen.

### Microstepping verifizieren

Definitiv, weil er die Kinematik umgeht:

1. Riemen ab. Ein Stück Klebeband als Marke auf ein Riemenrad.
2. In `config/fluidnc/config.yaml` den ganzen `kinematics:`-Block auskommentieren
   (dann ist X eine direkte Riemenachse) und hochladen.
3. `$J=G91 X80 F500` senden.
4. Das Rad muss sich **genau einmal** drehen — 40 Zähne × 2 mm = 80 mm Riemen
   pro Umdrehung.

Eine halbe Umdrehung → 1/8. Zwei → 1/32. Danach `kinematics:` wieder
einkommentieren und erneut hochladen.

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

## FluidNC flashen

Das Board kommt ab Werk mit der **MKS-Firmware** (Grbl 1.1h, `[PRODUCER:MKS
DLC32]`), nicht mit FluidNC. Die kann keine Wallplotter-Kinematik und hat
keine `config.yaml`. Sie muss ersetzt werden — siehe DECISIONS D-027.

Der DLC32 V2.1 hat **keine BOOT- und keine EN-Taste**, und seine
Auto-Download-Schaltung erreicht `GPIO0` nicht. Ohne den folgenden Handgriff
kommt der Chip nicht in den Download-Modus, egal welche Reset-Sequenz man
probiert (D-028 listet die Messungen).

**1. `GPIO0` brücken.** `GPIO0` liegt als `SDA` auf dem **I2C-Header** —
`SDA` und `GND` verbinden, Jumper stecken lassen. `SCL` ist `gpio.4` und
nützt nichts.

**2. 24 V einschalten.** Der USB-Chip hängt am 24-V-Rail, nicht am USB-Bus:
ohne Netzteil erscheint gar kein COM-Port.

**3. Flashen**, Layout aus dem mitgelieferten `install-wifi.bat`:

```bash
esptool --chip esp32 --port COM3 --baud 460800 --before default-reset --after hard-reset write-flash -z --flash-mode dio --flash-freq 80m --flash-size detect 0x1000 wifi/bootloader.bin 0x8000 wifi/partitions.bin 0xe000 common/boot_app0.bin 0x10000 wifi/firmware.bin
```

Nicht 921600 Baud — der CH340 reißt mitten im Transfer ab.

**4. Brücke entfernen.** Solange `GPIO0` unten liegt, bootet der Chip immer
wieder in den Download-Modus.

**5. Config hochladen** über XMODEM auf der seriellen Schnittstelle:
`$Xmodem/Receive=config.yaml`, dann die Datei senden.

Kontrolle: `boot:0x3 (DOWNLOAD_BOOT)` im ROM-Log heißt, der Download-Modus
sitzt. `boot:0xb` heißt, `GPIO0` ist unten, aber `GPIO2` nicht — dann fehlt
das `DTR`-Signal in der Reset-Sequenz. `boot:0x13` heißt, die Brücke greift
nicht.

Vor dem Flashen ein Backup der Werksfirmware, sie ist nicht ohne Weiteres
nachladbar:

```bash
esptool --chip esp32 --port COM3 --baud 460800 read-flash 0 0x800000 backup/mks-dlc32-stock.bin
```

---

## Was hier nicht verifiziert ist

| | Prüfen mit |
|---|---|
| **Steckerbelegung der TTL-Klemme.** Auf dem Board-Silkscreen ablesen. Führt 12/24 V, nicht 5 V. | Sichtprüfung vor dem Anstecken |
| **Servo-Pins `gpio.25` und `gpio.32`.** Von FluidNC als Ausgänge akzeptiert und im Bootlog bestätigt, aber noch kein Servo drangehängt. | Servo anstecken, `G1 Z…` fahren |

Verifiziert am 2026-08-07 gegen FluidNC v3.9.9 auf dem echten Board:

* **I2SO-Pinbelegung** — Bootlog meldet `stepstick Step:I2SO.1 Dir:I2SO.2`,
  `Step:I2SO.5 Dir:I2SO.6`, `Shared stepper disable I2SO.0`.
* **`i2so`-Block** — `I2SO BCK:gpio.16 WS:gpio.17 DATA:gpio.21`. Der Block hat
  in unserem Generator gefehlt; ohne ihn bedeuten die `I2SO.n`-Namen nichts.
* **Kinematik-Schlüssel** — heißt in 3.9 `WallPlotter`, nicht `wall_plotter`.

Der letzte Punkt ist der gefährlichste: FluidNC meldet bei falschem Namen nur
eine einzelne `Ignored key`-Zeile und **fährt danach kartesisch weiter**. Die
Maschine nimmt jeden Befehl an und setzt jede Koordinate falsch. Deshalb nach
jedem Config-Upload den Bootlog lesen — nicht nur `?` abfragen, der Status
zeigt den Fehler nicht.

Erwarteter Bootlog ohne Beanstandung:

```
[MSG:INFO: Configuration file:config.yaml]
[MSG:INFO: Kinematic system: WallPlotter]
[MSG:INFO: Axis count 4]
```

Keine `[MSG:ERR:`-Zeile. Erscheint eine, ist die Config nicht so geladen, wie
sie dasteht.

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
