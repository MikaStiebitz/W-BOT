# Electronics: wiring, flashing, bring-up

MKS DLC32 V2.1 (ESP32) running FluidNC v3.9.9, two TMC2209 drivers in standalone mode, two MG90S servos.

> **Read first.** Never plug or unplug a driver or a motor while the board is powered; a driver hot-plugged under voltage is usually dead. Hang the counterweights **before** the motors get power; an unpowered motor holds nothing and the gondola falls. There are **no end stops** and no homing; the software enforces the allowed area.

```
 24 V / 5 A ──► DC jack (5.5 × 2.1, centre positive)
                    │
               ┌────┴──────────────────────────────────┐
               │       MKS DLC32 V2.1 (ESP32)          │
 left motor  ──┤ X motor  (driver socket X, TMC2209)   │
 right motor ──┤ Y1 motor (driver socket Y, TMC2209)   │
               │ Y2 / Z motor sockets: unused           │
 servo A     ──┤ TTL terminal       gpio.32 (revolver) │
 servo B     ──┤ I2C header, SCL    gpio.4  (pen)      │
 PC          ──┤ USB (CH340, 115200)                   │
 Wi-Fi       ──┤ HTTP 80 · WebSocket 81 · Telnet 23    │
               └───────────────────────────────────────┘
```

The pin assignments are generated into the FluidNC config from `config/wbot.yaml` (`wbot firmware-config`); if you pick another pin, change it there and regenerate.

## Axis assignment is fixed

The motor on the **X socket pulls the left belt**, the one on the **Y socket pulls the right belt**. Swapping them mirrors every drawing. If a motor turns the wrong way, do not swap wires: set `drive.invert_left` or `drive.invert_right` in `config/wbot.yaml`.

## 1. Power

| | |
|---|---|
| Supply | 24 V / 5 A, 5.5 × 2.1 mm plug, **centre positive**, into the DC jack |

**Servos need 5 V, not 24 V.** Two MG90S together draw slightly over 1 A at start-up. The board's 5 V regulator is meant for logic. If the servos twitch or the board resets when the pen lifts, give the servos their own supply:

- **Clean:** a 5 V step-down (BEC, ≥ 2 A) from the 24 V. Servo plus and minus on the BEC, servo **signal** to the board, and **connect the BEC ground to the board ground**. Without a common ground the PWM signal has no reference and the servo runs into its stop.
- **For first tests only:** 5 V from the board, one servo at a time.

**Check the pinout of the TTL terminal on the board silkscreen before connecting a servo.** That terminal carries 12/24 V, not 5 V; a swapped supply pin destroys the servo.

## 2. Drivers (TMC2209, standalone)

Always unpowered when inserting.

1. **Orientation:** the `EN` pin of the module goes to the `EN` marking of the socket. Wrong way round kills the driver at power-on. Both drivers point the same way.
2. **Populate X and Y only.** The Z socket stays empty (the pen is a servo).
3. **Microstepping 1/16** via the **DIP switches** next to each socket (not jumpers). For the TMC2209 the table is not that of the TMC2208:

   | MS2 | MS1 | Steps |
   |---|---|---|
   | L | L | 1/8 (factory) |
   | L | H | 1/32 |
   | H | L | 1/64 |
   | **H** | **H** | **1/16 (this one)** |

   Which DIP switch is MS1 or MS2 and whether `ON` means high is **board-specific and not printed on the board**; measure instead of guessing (see "Verify microstepping"). Wrong microstepping means half (1/8) or double (1/32) travel. `steps_per_mm` is 40 and assumes 1/16 with a 40-tooth pulley.
4. **Vref ≈ 0.85 V** at the trimmer against GND, measured **with 24 V applied**, motor connected but at rest. The current that results from Vref depends on the module's sense resistor; 0.85 V applies to the module the author used. Do not turn the trimmer while the motor runs.

## 3. Motors

NEMA 17 (e.g. 17CS04A-170E), four-wire bipolar. Only the two **coil pairs** must stay together; which pair is A and which B only changes the direction. Without a datasheet: short two wires together and turn the shaft by hand; noticeable resistance means those two are a pair.

Motor sockets: left → `X-Motor`, right → `Y1-Motor`. `Y2-Motor` and `Z-Motor` stay free (the board has four motor connectors but only three driver sockets).

## 4. Servos

| Servo | Function | Pin | Where |
|---|---|---|---|
| **A** | Revolver: A30 / A90 / A150 = colour 1 / 2 / 3 | `gpio.32` | TTL terminal |
| **B** | Pen: Z−44 = down, Z+44 = up | `gpio.4` | SCL pin of the I2C header |

The angles 30/90/150 instead of the mechanical −60/0/+60 are not a mistake: FluidNC axes cannot go negative without homing, so the range is shifted by +90°; mechanically nothing changes. The pen servo is limited to ±44° by the firmware pulse window (1256–1744 µs); that window is the hard limit and was proven on the board.

Both pins are real outputs on the ESP32 (never use GPIO 34–39 for servos; they are input-only and the servo would silently do nothing).

## 5. Belt and counterweights

- GT2, open, 6 mm, over the pulley, **not** on a spool, so belt length is exactly linear in motor rotation.
- Each free end carries a counterweight (about 150 g); the two clamp points on the gondola are 16 mm apart and the kinematic point is their middle.
- **Hang the counterweights before powering the motors.**

## 6. Firmware

The board ships with **MKS firmware** (Grbl 1.1h), which has no wall-plotter kinematics and no `config.yaml`. It has to be replaced with FluidNC.

The DLC32 V2.1 has **no BOOT and no EN button**, and its auto-download circuit does not reach `GPIO0`. To enter download mode:

1. **Bridge `GPIO0`.** `GPIO0` is the `SDA` pin on the **I2C header**: connect `SDA` to `GND` and leave the jumper on. (`SCL` is `gpio.4`, which is the pen servo pin; keep it free of that jumper.)
2. **Switch on 24 V.** The USB chip hangs on the 24 V rail, not the USB bus: without the supply no COM port appears.
3. **Flash.** Using the layout from the vendor's `install-wifi.bat`:

   ```powershell
   esptool --chip esp32 --port COM3 --baud 460800 --before default-reset --after hard-reset write-flash -z --flash-mode dio --flash-freq 80m --flash-size detect 0x1000 wifi/bootloader.bin 0x8000 wifi/partitions.bin 0xe000 common/boot_app0.bin 0x10000 wifi/firmware.bin
   ```

   Not 921600 baud: the CH340 drops out mid-transfer.
4. **Remove the bridge.** While `GPIO0` is low, the chip keeps booting into download mode.
5. **Upload the config** over XMODEM on the serial port: `$Xmodem/Receive=config.yaml`, then send the file (`wbot/xmodem_upload.py`).

Take a **backup of the factory firmware** before flashing; it cannot simply be downloaded again:

```powershell
esptool --chip esp32 --port COM3 --baud 460800 read-flash 0 0x800000 mks-dlc32-factory-backup.bin
```

*Keep that backup private: a full flash dump can contain your Wi-Fi password.*

Generate the config (from `config/wbot.yaml`) and check it after upload:

```powershell
python -m wbot firmware-config > config.yaml
```

After every upload, read the boot log. A good boot shows `Kinematic system: WallPlotter`, `Axis count 4`, and **no** `[MSG:ERR:` line. FluidNC answers a wrong kinematics name with a single `Ignored key` line and **then drives cartesian**: the machine accepts every command and gets every coordinate wrong. `?` status polling does not reveal this. (`wbot/fluidnc_config.py` has `check_boot_log` and `verify_dump` for this.)

## 7. Bring-up order

Each step is arranged so a mistake shows itself before it can break something.

1. **Firmware and config** as above, board restarted, boot log checked.
2. **Verify the config against the board:** send `$CD` and compare the dump (`wbot probe`, or `wbot.fluidnc_config.verify_dump`).
3. **Servos first, without belts.** Only the pen moves:

   ```gcode
   G1 Z44 F3000     ; pen up
   G1 Z-44 F3000    ; pen down
   G1 A30 F3000     ; colour 1
   G1 A90 F3000     ; colour 2
   G1 A150 F3000    ; colour 3
   ```

   Or use the *Servos* tab of the web UI. The pen must touch down safely, not press; too much pressure spreads the pen tip and pushes the gondola off the board.
4. **Motors, still without belts.** Short moves, check the direction, set `invert_left` / `invert_right` if needed.
5. **Belts and counterweights on.** Hang the gondola at the boot position (default: lower left corner, `firmware.boot_physical` in `config/wbot.yaml`).
6. **Connect, set the reference** ("gondola is here now" in the UI), jog with small steps, then draw the calibration grid dry (pen up) before drawing for real; compare with a tape measure.

### Verify microstepping

The definitive test bypasses the kinematics:

1. Belts off. Put a piece of tape as a mark on a pulley.
2. In the FluidNC config, comment out the whole `kinematics:` block (X is then a direct belt axis) and upload.
3. Send `$J=G91 X80 F500`.
4. The pulley must turn **exactly once**: 40 teeth × 2 mm = 80 mm of belt per revolution.

Half a turn means 1/8, two turns 1/32. Then re-enable `kinematics:` and upload again.

### Find the pen servo pin (if you use a different one)

With a multimeter on DC volts and servos disconnected, board on USB:

1. Send `G1 Z-44 F3000` (1 ms pulse at 50 Hz is about 5 % duty).
2. Measure the header pins against GND. The pin you want shows about 0.17 V.
3. Send `G1 Z44 F3000` (2 ms pulse is about 10 % duty). That pin jumps to about 0.33 V; every other pin stays where it was.

Do not connect servos blindly: swapped 5 V and GND kills the servo, and 3.3 V logic signals on display headers do not like miswiring.

## 8. Wi-Fi

Once the board runs FluidNC you can drive it wirelessly (see [software.md](software.md)). FluidNC's Telnet and WebSocket have **no authentication**. Use a network you trust and never forward the ports to the internet.
