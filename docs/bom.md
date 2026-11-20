# Bill of materials

Everything you need to buy for a 1500 × 1000 mm board. Printed parts are listed in [printing.md](printing.md). Quantities for the gondola are exact (from the Fusion model); quantities marked **≈** are estimates you should check against your own board.

> **Prices and shops** are deliberately left out. Search the part names; all of these are common hobby parts.

## Electronics and motion

| Qty | Part | Notes |
|---:|---|---|
| 1 | **MKS DLC32 V2.1** (ESP32 controller) | Runs [FluidNC](https://github.com/bdring/FluidNC) v3.9.9 (the factory firmware is Grbl and has no wall-plotter kinematics) |
| 2 | **TMC2209** stepper driver module (StepStick format) | Standalone mode, 1/16 microstepping |
| 2 | **NEMA 17** stepper motor, 1.7 A class (e.g. 17CS04A-170E) | 200 steps/rev |
| 2 | **GT2 pulley**, 6 mm belt, 5 mm bore | The software is configured for **40 teeth** (`drive.pulley_teeth`, 40 steps/mm). With other tooth counts, change `drive.pulley_teeth` and `geometry.pulley_pitch_radius_mm` in `config/wbot.yaml` |
| ≈ 5 m | **GT2 belt, 6 mm wide, open** | One continuous piece. It is *not* cut at the gondola; it runs gondola → pulley → counterweight on each side |
| 2 | **MG90S** micro servo with horn set | Servo A turns the colour drum, servo B lifts the pen. Black horns: 1 × double-arm, 1 × single-arm |
| 1 | **24 V / 5 A** power supply, 5.5 × 2.1 mm plug, centre positive | Powers the board and motors |
| 1 | **5 V step-down (BEC), ≥ 2 A** | Recommended for the servos (see [electronics.md](electronics.md)) |
| 1 | Wire, connectors, USB cable (data) | |

## Whiteboard and mounting

| Qty | Part | Notes |
|---:|---|---|
| 1 | **Whiteboard, 1500 × 1000 mm** | Developed on an Amazon Basics board; any flat board of about this size works. The geometry is in `config/wbot.yaml` |
| 3 | Whiteboard markers, **Staedtler Lumocolor 351** (or any marker that fits a 11–17 mm insert) | The gondola holds three |
| — | Frame mounting hardware | Depends on your board's frame; the motor mounts clamp onto it |

## Gondola hardware

Exact counts for one gondola:

| Qty | Part | Where |
|---:|---|---|
| 29 | M3 × 12 screw | Bearing block 3, posts 4, park ring on posts 4, park ring on lifter bracket 2, stops 2, head piece 1, lower drum 5, bearing ring 3, pen clamps 3, belt clamps 2 |
| 1 | M3 × 20 screw | Horn anchor |
| 3 | M3 × 8 screw | Glide feet |
| 33 | M3 nut | One per M3 screw |
| 4 | M2 × 8 screw + 4 M2 nuts | Servo A (2), servo B (2) |
| 2 | M4 × 16 screw + 2 M4 nuts | Belt arm on base plate |
| 2 | M5 × 20 screw + 2 M5 nuts | Belt cover on the centre web |
| 1 | **608ZZ** bearing (8 × 22 × 7) | Drum bearing |
| 3 | Compression spring **0.3 × 4 × 20 mm**, stainless (304) | One per pen carriage. Spring rate is estimated; a 0.3 × 4 × 25 spring is the fallback if a pen does not follow the pad down |

**Steel rod (cut to length, deburr and chamfer the ends):**

| Qty | Ø | Length | Use |
|---:|---:|---:|---|
| 3 | 2 mm | 51 mm | Pen carriage guide |
| 3 | 2 mm | 14 mm | Driver pin in each pen carriage |
| 1 | 2 mm | 14 mm | Hinge pin in the lifter carriage |
| 1 | 2 mm | 8 mm | Crank pin |
| 2 | 2 mm | 49 mm | Lifter carriage guide |
| 3 | 1.5 mm | 51 mm | Anti-rotation rod for the carriages |

Total: 315 mm of Ø 2 mm and 153 mm of Ø 1.5 mm rod. Buy 1 m of each and you have spares. (Older drafts list 9 mm and 6 mm pins; the horn anchor and crank now have slots, so those are no longer needed.)

## Frame parts (motor mounts, idlers, counterweights)

| Qty | Part | Notes |
|---:|---|---|
| 8 | M3 × 12 screw + nut | Counterweight lids (4 per counterweight, two counterweights) |
| 4 | M3 × 16 screw + nut | Counterweight belt clamp plates (2 per counterweight) |
| ≈ 200 g | Filler for the counterweights (sand, steel shot, lead shot) | About 97 g per counterweight gives 150 g in total with the printed shell. Tune to your gondola |
| — | M3 / M4 screws for NEMA 17 mounting (4 per motor, M3 × 8–12) and the idlers, board holder, frame clamps | Exact counts for the frame parts are not tallied yet; buy an M3/M4 assortment |

## Tools and consumables

- 3D printer (a Bambu Lab H2S was used; 0.8 mm and 0.4 mm nozzles) — see [printing.md](printing.md)
- Drill bits 2.1–2.2 mm and 1.6–1.7 mm (to ream the printed guide bores), 3 mm (for stubborn screw holes)
- Small saw or cutters and a file for the steel rod, sandpaper
- Multimeter (for finding the servo pin, see [electronics.md](electronics.md)), PC with a USB port
- Thin cyanoacrylate glue for pins that sit loose
