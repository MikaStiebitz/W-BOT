# Wiring and commissioning

MKS DLC32 V2.1 (ESP32) with FluidNC, two TMC2209 drivers in standalone mode, two
MG90S servos.

> **Before the first power-up:** read the section ["What is not verified
> here"](#what-is-not-verified-here) at the end. Three items come from the
> documentation, not from your board — they are listed there together with the
> command to check each one.

---

## Overview

```
   24 V / 5 A ──► DC jack (5.5 × 2.1, positive centre)
                       │
                  ┌────┴─────────────────────────────────┐
                  │        MKS DLC32 V2.1 (ESP32)        │
                  │                                      │
   Motor LEFT ────┤ X-Motor    (driver socket X, TMC2209)│
   Motor RIGHT ───┤ Y1-Motor   (driver socket Y, TMC2209)│
                  │ Y2-Motor   ── empty ──               │
                  │ Z-Motor    ── empty, no driver ──    │
                  │                                      │
   Servo A ───────┤ TTL terminal    gpio.32  (revolver)  │
   Servo B ───────┤ Touch-screen    gpio.25  (pen)       │
                  │                                      │
   PC ────────────┤ USB (CH340, 115200)                  │
   WiFi ──────────┤ HTTP 80 · WebSocket 81 · Telnet 23   │
                  └──────────────────────────────────────┘
```

The axis assignment is **not freely selectable** — it is fixed in the generated
FluidNC config:

```yaml
kinematics:
  wall_plotter:
    left_axis: 0     # X  ->  left belt
    right_axis: 1    # Y  ->  right belt
```

The motor on the **X socket pulls the left belt**, the one on the **Y socket
the right belt**. If they are swapped, every drawing comes out mirrored.

---

## 1. Power supply

| | |
|---|---|
| Power supply | 24 V / 5 A, barrel plug 5.5 × 2.1 mm, **positive centre** |
| Connection | DC jack of the DLC32 |

**Servos need 5 V, not 24 V.** Two MG90S draw slightly more than 1 A together
at start-up. The DLC32's 5 V regulator really only supplies the logic — it can
cope with this, but doesn't have to. If the servos twitch or the board resets
when the pen is lifted, this is the cause:

* **Clean solution:** a dedicated 5 V step-down converter (BEC, ≥ 2 A) fed from
  the 24 V. Connect servo plus and minus to it, keep the **signal** wire on the
  board, and **connect the GND of the BEC and the board** — without a common
  ground the PWM signal has no reference and the servo runs into its end stop.
* **For first tests:** 5 V from the board, but only one servo at a time.

---

## 2. Installing the drivers (TMC2209, standalone)

**Always with the power off.** A driver that is plugged in or pulled out while
powered is almost always destroyed immediately — the same applies if a motor is
disconnected while the board is switched on.

1. **Orientation** — the `EN` pin of the module must go onto the `EN` marking
   of the socket. Installed the wrong way round, the driver dies at power-up.
   Both drivers face the same direction.
2. **Fit X and Y only.** The Z socket stays empty — the pen hangs on a servo. A
   third driver there does no harm, but it is never driven and just heats up.

3. **Microstepping to 1/16** — using the **DIP switches** next to each socket
   (`ON | 1 2 3`), not jumpers. For the TMC2209 the table is *not* the one for
   the TMC2208:

   | MS2 | MS1 | Steps |
   |---|---|---|
   | L | L | 1/8 ← factory state |
   | L | H | 1/32 |
   | H | L | 1/64 |
   | **H** | **H** | **1/16 ← this one** |

   **Which DIP switch maps to MS1 or MS2, and whether `ON` means high or low,
   is not printed on the board** — this is board-specific and is one of the
   things you have to measure instead of guess. The definitive test is below
   under ["Verifying microstepping"](#verifying-microstepping).

   Wrong microstepping means half (1/8) or double (1/32) the travel.
   `steps_per_mm` in `config/machine.yaml` is set to 40 and assumes 1/16.

   *It also shows up later:* the calibration fits a scale factor `k` per side
   and limits it to 0.90–1.10. If `k` runs into the limit or the fit does not
   converge, it is almost always the microstepping.
3. **Vref ≈ 0.85 V** (from your specification), measured at the trimmer against
   GND — **with 24 V applied**, motor connected but at rest. Over USB alone no
   motor voltage is present, so the measurement would be worthless. Do not turn
   the potentiometer while the motor is running.

   The current that results from a given Vref depends on the Rsense of the
   specific module — the 0.85 V applies to your module, not in general.

---

## 3. Motors

NEMA 17 17CS04A-170E, four-wire bipolar. All that matters is that the two
**phase pairs** stay together; which pair goes to A and which to B only changes
the direction of rotation.

**Finding the pairs without a datasheet:** short two wires together and turn
the shaft by hand. Noticeable resistance → those two belong together. No
resistance → try another pair.

Direction of rotation wrong? Don't re-plug, set it in `config/machine.yaml`
instead:

```yaml
drive:
  invert_left: true      # or invert_right
```

This generates `direction_pin: I2SO.2:low` in the firmware config.

**Which motor socket:** the board has four motor connectors but only three
driver sockets — `Y1-Motor` and `Y2-Motor` are both on the Y driver (for
machines with two gantry motors). For the V-plotter:

| Motor | Socket | Driver socket |
|---|---|---|
| left | `X-Motor` | X |
| right | `Y1-Motor` | Y |
| — | `Y2-Motor` | stays free |
| — | `Z-Motor` | stays free |

---

## 4. Servos

| Servo | Function | Pin | Connector |
|---|---|---|---|
| **A** | Revolver: `A30` / `A90` / `A150` = colour 1 / 2 / 3 | `gpio.32` | **TTL terminal** (top right, `S-TTL-Vin`) |
| **B** | Pen: `Z0` = down, `Z20` = up | `gpio.25` | **Touch-screen header** (right edge) |

Both pins are full output pins on the ESP32 (a test ensures that GPIO 34–39
never end up here — those are input-only, and a servo on one of them would be
silently dead).

### There is no "EXP1" on this board

`EXP1` is RAMPS/SKR nomenclature. The DLC32 V2.1 instead has the two headers on
the right edge, labelled **`Touch screen`** on the board — the display signals
are located there, and with them `LCD_CS` = `gpio.25`.

As long as servo B is connected there, no display can be attached.

**Which physical pin of the header carries `gpio.25` cannot be read from the
printing.** Two ways:

* Look up the DLC32 V2.1 pinout/schematic at Makerbase, or
* [measure it](#finding-gpio25-on-the-touch-screen-header) — takes two minutes
  and is more reliable than a table for the wrong board revision.

The pin is in any case **one line in `config/machine.yaml`**:

```yaml
servo:
  pen:
    output_pin: gpio.25      # whatever you find goes here
```

If you find a more convenient free output (the `BEEPER` or `SPINDLE` connector
would be candidates), enter it there and regenerate the FluidNC config. A test
checks that no input-only pin slips through.

### Finding gpio.25 on the touch-screen header

Without an oscilloscope, using only a multimeter in the DC voltage range:

1. Disconnect the servos, power the board over USB, config uploaded.
2. Send `G1 Z0 F3000` (pen down = 1 ms pulse at 50 Hz = 5 % duty cycle).
3. Measure the pins of the touch-screen header against GND one after another.
   The pin you are looking for reads about **0.17 V**.
4. Send `G1 Z20 F3000` (2 ms = 10 %). The same pin jumps to about
   **0.33 V**. All the others stay where they were.

The jump from ~0.17 to ~0.33 V is unambiguous — a multimeter averages the PWM
signal, and only this one pin changes with the command.

**Don't plug things in blindly:** swapping 5 V and GND costs you the servo, and
the display header carries 3.3 V logic signals that do not tolerate a wiring
mistake.

### Verifying microstepping

Definitive, because it bypasses the kinematics:

1. Remove the belts. Put a piece of adhesive tape on a belt wheel as a mark.
2. In `config/fluidnc/config.yaml`, comment out the entire `kinematics:` block
   (X is then a direct belt axis) and upload it.
3. Send `$J=G91 X80 F500`.
4. The wheel must turn **exactly once** — 40 teeth × 2 mm = 80 mm of belt per
   revolution.

Half a revolution → 1/8. Two → 1/32. Afterwards uncomment `kinematics:` again
and upload once more.

For each servo: signal to the pin, 5 V and GND as in section 1. The connector
pinout of the TTL terminal is printed on the board — look at it before plugging
in; a swapped 5 V/GND costs you the servo.

The angles `30/90/150` instead of the mechanical `−60/0/+60` are not a mistake:
FluidNC axes cannot go negative without homing, so the range is shifted by
+90°. Mechanically nothing changes.

---

## 5. Belts and counterweights

* GT2 open belt, 6 mm, over the 40-tooth wheel — **not** onto a spool. This
  makes the belt travel exactly linear to the motor rotation.
* Loose end on each side with ≈ 80 g counterweight.
* The two clamping points on the gondola are offset by 12 mm; the kinematic
  point is their midpoint.

**Attach the counterweights before the motors get power.** An unpowered motor
holds nothing — the gondola falls.

---

## 6. Connecting to the software

```bash
# USB
wbbot serve --port COM5

# WiFi (FluidNC in STA mode)
wbbot serve --host 192.168.1.42

# without hardware
wbbot serve
```

Permanently in `config/machine.yaml`:

```yaml
connection:
  transport: serial      # serial | websocket | simulator
  serial:
    port: COM5
    baudrate: 115200
```

Which COM port: Windows Device Manager → *Ports (COM & LPT)* →
`USB-SERIAL CH340`.

---

## 7. Commissioning sequence

This sequence is chosen so that every fault becomes apparent before it can
damage anything.

**1 — Firmware and config**

```bash
wbbot fluidnc-config -o config/fluidnc/config.yaml
```

Upload the file via the FluidNC WebUI, restart the board.

**2 — Check the config against the board.** The one step you should not
skip:

```
$CD
```

Save the output and compare:

```python
from wbbot.config import load_config
from wbbot.driver.fluidnc_config import verify_against_controller
print(verify_against_controller(load_config(), open("dump.yaml").read()))
```

Reports missing or deviating keys in plain language. If names differ: add a
schema in `wbbot/driver/fluidnc_config.py`, **do not** edit the generated file
by hand — it gets overwritten.

**3 — Servos first, without belts.** Only the pen moves.

```gcode
G1 Z20 F3000     ; pen up
G1 Z0  F3000     ; pen down
G1 A30 F3000     ; colour 1
G1 A90 F3000     ; colour 2
G1 A150 F3000    ; colour 3
```

Or in the web UI under *Calibrate → Adjust servos*. The pen must touch down
reliably, but not press — too much pressure splays the tip and pushes the
gondola away from the board.

**4 — Motors, still without belts.** Short moves, check the direction of
rotation, set `invert_left` / `invert_right` if necessary.

**5 — Attach belts and counterweights**, hang the gondola by hand at a known
position.

**6 — Calibrate.** Two ways:

* *Corner calibration* (≈ 2 min): move the gondola manually to all four board
  corners, confirming each one. Fits the anchor positions.
* *Measurement pattern* (≈ 20 min): the machine draws numbered crosses, and you
  measure them with a tape measure. Fits all ten parameters and, based on the
  residual error, chooses between the naive and the tangent model.

Only after that is it decided whether the pre-distortion is needed at all —
that is a question of measurement, not of theory.

---

## Flashing FluidNC

The board ships from the factory with the **MKS firmware** (Grbl 1.1h,
`[PRODUCER:MKS DLC32]`), not with FluidNC. It cannot do wall-plotter
kinematics and has no `config.yaml`. It has to be replaced — see DECISIONS
D-027.

The DLC32 V2.1 has **no BOOT and no EN button**, and its auto-download circuit
does not reach `GPIO0`. Without the following manual step, the chip does not
enter download mode, no matter which reset sequence is tried (D-028 lists the
measurements).

**1. Bridge `GPIO0`.** `GPIO0` is available as `SDA` on the **I2C header** —
connect `SDA` and `GND`, leave the jumper in place. `SCL` is `gpio.4` and is of
no use.

**2. Switch on 24 V.** The USB chip is on the 24 V rail, not on the USB bus:
without the power supply no COM port appears at all.

**3. Flash**, layout taken from the supplied `install-wifi.bat`:

```bash
esptool --chip esp32 --port COM3 --baud 460800 --before default-reset --after hard-reset write-flash -z --flash-mode dio --flash-freq 80m --flash-size detect 0x1000 wifi/bootloader.bin 0x8000 wifi/partitions.bin 0xe000 common/boot_app0.bin 0x10000 wifi/firmware.bin
```

Not 921600 baud — the CH340 drops out in the middle of the transfer.

**4. Remove the bridge.** As long as `GPIO0` is held low, the chip keeps
booting into download mode.

**5. Upload the config** via XMODEM on the serial interface:
`$Xmodem/Receive=config.yaml`, then send the file.

Check: `boot:0x3 (DOWNLOAD_BOOT)` in the ROM log means download mode is active.
`boot:0xb` means `GPIO0` is low but `GPIO2` is not — then the `DTR` signal is
missing from the reset sequence. `boot:0x13` means the bridge is not taking
effect.

Before flashing, back up the factory firmware; it cannot easily be reloaded:

```bash
esptool --chip esp32 --port COM3 --baud 460800 read-flash 0 0x800000 backup/mks-dlc32-stock.bin
```

---

## What is not verified here

| | Check with |
|---|---|
| **Connector pinout of the TTL terminal.** Read it off the board silkscreen. Carries 12/24 V, not 5 V. | Visual inspection before plugging in |
| **Servo pins `gpio.25` and `gpio.32`.** Accepted by FluidNC as outputs and confirmed in the boot log, but no servo has been attached yet. | Attach a servo, run `G1 Z…` |

Verified on 2026-08-07 against FluidNC v3.9.9 on the real board:

* **I2SO pin assignment** — the boot log reports `stepstick Step:I2SO.1 Dir:I2SO.2`,
  `Step:I2SO.5 Dir:I2SO.6`, `Shared stepper disable I2SO.0`.
* **`i2so` block** — `I2SO BCK:gpio.16 WS:gpio.17 DATA:gpio.21`. The block was
  missing from our generator; without it the `I2SO.n` names mean nothing.
* **Kinematics key** — in 3.9 it is called `WallPlotter`, not `wall_plotter`.

The last item is the most dangerous: with a wrong name FluidNC only reports a
single `Ignored key` line and **carries on in Cartesian mode**. The machine
accepts every command and gets every coordinate wrong. That is why you should
read the boot log after every config upload — don't just query `?`, the status
does not show the error.

Expected boot log without any complaints:

```
[MSG:INFO: Configuration file:config.yaml]
[MSG:INFO: Kinematic system: WallPlotter]
[MSG:INFO: Axis count 4]
```

No `[MSG:ERR:` line. If one appears, the config has not been loaded as written.

---

## Safety

* **Never plug or unplug** drivers or motors **while powered**.
* Attach the **counterweights before switching on**.
* There are **no limit switches**. Homing and firmware soft limits are
  switched off; the software enforces the permitted range on the host side —
  before every generated coordinate and once more in the G-code writer. Do not
  enable `soft_limits` in the firmware as long as there is no reliable machine
  zero point.
* **Emergency stop:** space bar, the big button in the UI, or the MCP tool.
* If the connection drops during a movement, the software goes into an
  emergency stop — not into a pause. A position that nobody knows cannot be
  resumed safely.
