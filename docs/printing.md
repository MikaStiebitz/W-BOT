# Printing notes

All STL files are already in **print orientation**; nothing needs support material. File names are German (the project started that way); the table below translates them. Bambu Studio projects and the exact presets are included.

## Files

| Path | Content |
|---|---|
| `cad/stl/gondola/` | All gondola V2 parts, 20 distinct parts plus fit tests |
| `cad/stl/frame/` | Motor mounts, idlers, DLC32 holder, counterweights, clamp riders |
| `cad/3mf/WBOT_Complete_v1.0.3mf` | **The main project: every printed part of the machine** (54 objects) on three plates, ready to slice in Bambu Studio. See below |
| `cad/3mf/WBOT_Komplett_Duese08.3mf` | Same parts split by nozzle, part 1: everything that can go through a 0.8 mm nozzle, two plates |
| `cad/3mf/WBOT_Komplett_Duese04.3mf` | Same parts split by nozzle, part 2: everything that needs a 0.4 mm nozzle (sliding and fit parts), one plate |
| `cad/3mf/WBOT_Anker_Klemmbacken_H2S_Duese04.3mf` | Retrofit for the adjustable horn anchor (D-051): `03a_Anker_Basis`, 2x `03b_Klemmbacke`, `06_Trommel_oben` with access holes. One plate, 0.4 mm nozzle, PETG HF, no supports, about 2 h 10 min, 62 g. The deck in this file uses the 0.4 nozzle fits. Jaws are the tall version (11 mm) since 22.11. |
| `cad/3mf/WBOT_Klemmbacken_hoch_H2S_Duese04.3mf` | Only the two tall clamp jaws (reprint after the first fit showed the horn sits higher than in CAD). 19 min, 4.4 g |
| `cad/3mf/*Lochprobe*`, `*Passprobe*` | Fit tests, print these first |
| `cad/bambu-presets/nozzle-0.8/`, `nozzle-0.4/` | Machine, process, and filament presets used for the projects |

## The complete project

Open `WBOT_Complete_v1.0.3mf` in Bambu Studio (made with 2.9.1 for a Bambu Lab H2S). It contains every part, once, with the right quantities, on three plates:

| Plate | Name in the project | Nozzle | Objects |
|---|---|---|---:|
| 1 | "0,8 (0,4 optional)" | 0.8 mm (a 0.4 mm nozzle also works) | 23 |
| 2 | "0,8 (0,4 optional)" | 0.8 mm (a 0.4 mm nozzle also works) | 6 |
| 3 | "Needs 0,4" | **0.4 mm only** (sliding and press-fit parts) | 25 |

The project is saved with the 0.8 mm printer preset (0.32 mm layers, 2 walls, 15 % infill, PLA/PETG filament slots). **Before slicing plate 3, switch to the 0.4 mm nozzle preset** (`cad/bambu-presets/nozzle-0.4`, 0.20 mm layers) and slice again. The two `Komplett` projects below hold the same parts split by nozzle, with the exact presets we tested.

## Why two nozzles

On a Bambu H2S with a 0.8 mm nozzle, sliding fits for the 2 mm and 1.5 mm rods could not be printed reliably: the 2 mm rod moved only with force in the printed carriage and the 1.5 mm rod would not go in at all. So the large, uncritical parts come from the 0.8 mm nozzle, and every sliding or press-fit part from the 0.4 mm nozzle. If you only own a 0.4 mm nozzle, print everything with it (slower, but the clearances are friendlier); expect to adjust the fit values in `cad/source/gondola_v2_fusion.py` (see "Fits").

| Project | Plates | Time | Filament |
|---|---|---|---|
| `WBOT_Komplett_Duese08.3mf` | 2 | 6 h 13 min + 1 h 27 min | 461 g + 115 g |
| `WBOT_Komplett_Duese04.3mf` | 1 | 2 h 42 min | 65 g (includes two belt clamps and two idlers) |

Estimates from a slice with Bambu PLA Basic.

## Settings used

- Layer height **0.32 mm** (0.8 mm nozzle) / **0.20 mm** (fit tests, 0.4 mm parts), **3 walls (2.4 mm)**, **25 % infill**
- **PLA** is fine for everything. PETG is a good choice for the park ring, lifter carriage and the three pen carriages because it slides slightly better on steel
- Textured PEI plate, except: **park ring and lifter carriage print with their sliding face on the bed, so use the smooth plate** and minimal elephant-foot compensation

## Print the fit test first

Print `19_Passprobe` (0.8 mm) or `23_Lochprobe_04` (0.4 mm, about 23 min) and try rods, nuts and the 608ZZ bearing in it **before** printing the large parts. Your printer will differ from the author's.

Measured on the author's machine (0.8 mm nozzle): small standing holes come out about 0.6 mm tighter than drawn, lying holes about 0.3 mm tighter, large contours barely change. The values used in the model:

| Feature | Model value | Result |
|---|---:|---|
| 2 mm rod, slide fit (carriages) | 2.7 mm | still binds with a 0.8 mm nozzle, hence the 0.4 mm nozzle |
| 2 mm rod, press fit, standing | 2.6 mm | needs a little force, does not wobble |
| 2 mm pin, press fit, standing (crank pin) | 2.55 mm | slightly tighter |
| 2 mm pin, press fit, lying (driver pin, hinge pin) | 2.2 mm | 2.3 mm only holds lightly |
| Connecting-rod joints | 2.75 mm | rotate freely |
| 1.5 mm rod, press fit | 2.3 mm | 2.1 does not go in; 2.3 has some play (rod is captive) |
| 1.5 mm rod, anti-rotation slot | 1.95 mm | straight walls shrink less |
| M3 nut pocket | 5.75 mm | tight |
| M2 nut pocket | 4.2 mm | fits |
| Bearing seat / journal | 22.2 mm / 7.9 mm | no play |

Screw holes in the 0.8 mm parts are drawn oversize to compensate (M3 3.8, M2 2.8, M4 4.8, M5 5.8 mm; nut slots 6.1 × 3.0 for M3 and 4.4 × 2.3 for M2). If a screw binds, run a 3 mm drill through the hole.

### Fits

All fits are numbers at the top of `cad/source/gondola_v2_fusion.py` (`FITS`). The script runs inside Autodesk Fusion, rebuilds every part, checks collisions in all drum and lifter positions, and exports the STL files. Change a value there and regenerate if your printer needs different clearances.

## Post-processing

- Ream the sliding bores of the carriages by hand with a 2.1–2.2 mm drill until the rod falls through under its own weight. Do the same for the lifter carriage with a 1.6–1.7 mm drill.
- Deburr and chamfer the ends of the sawn steel rods or they scrape in the bores.
- Pens thinner than 18 mm sit in a split insert (11, 13, 15 or 17 mm; each also covers about 1 mm below its size). Print only the size matching your pens, three of them. The Staedtler Lumocolor 351 uses the 17 mm insert.

## Part names

| File prefix | English name | Qty |
|---|---|---:|
| `01_Grundplatte` | base plate | 1 |
| `02_Lagerbock` | bearing block | 1 |
| `03_Hornanker_A/B/C` | horn anchor, tight / medium / wide | print all three, use the snuggest |
| `04_Trommel_unten`, `06_Trommel_oben` | drum, lower / upper | 1 each |
| `05_Lagerring` | bearing ring | 1 |
| `07_Stiftschlitten` | pen carriage | 3 |
| `08_Parkring` | park ring | 1 |
| `09_Stuetze` | post | 4 |
| `10_Hubtraeger` | lifter bracket | 1 |
| `11_Hubschlitten` | lifter carriage with pad | 1 |
| `12_Kopfstueck` | head piece | 1 |
| `13_Pleuel_13.70 … 14.30` | connecting rod, five lengths (tuning) | 1 (use 14.00 first) |
| `14_Kurbel` | crank | 1 |
| `15_Riemenarm` | belt arm | 1 |
| `16_Riemendeckel` | belt cover | 1 |
| `17_Gleitfuss` | glide foot | 3 |
| `18_Servo_Distanz_1mm` | servo spacer plates | 4 needed |
| `19_Passprobe`, `22/23_Lochprobe` | fit tests | — |
| `20_Einstelllehre_5mm` | pen height gauge | 1 |
| `21_Stifteinsatz_xx` | pen insert for the given pen diameter | 3 |
| `24_Riemenklemme` | belt clamp | 2 |
| `30c_Klemmreiter_stehend` | clamp rider | 3 |
| `30n_Motorhalter_links/rechts` | motor mount, left / right | 1 each |
| `33n_Umlenkrolle` | idler pulley | 2 |
| `35n_DLC32_Halter` | DLC32 board holder | 1 |
| `38n_Gegengewicht_Koerper/Deckel/Klemmplatte` | counterweight body / lid / clamp plate | 2 sets |

The counterweight shell is about 45 g printed plus 8 g of hardware, so about 97 g of filler brings each side to 150 g. The belt clamps `24_Riemenklemme` print standing with their ribs sideways, with a 0.4 mm nozzle.
