# Assembly guide

This guide covers the gondola (the pen carrier), its adjustment, and the typical trouble spots. Parts are named as in [printing.md](printing.md); hardware counts are in the [bill of materials](bom.md).

<p align="center"><img src="img/hero.gif" alt="Gondola animation" width="640"></p>

## How the gondola works

- **Park ring instead of a ramp.** Each pen carriage rests with a radial 2 mm steel pin on a flat ring (top face 64 mm above the board). When the colour changes, all three steel pins slide at the same height over the smooth, bed-side face of the ring.
- **Lifting pad in a gap of the ring.** At the writing position a piece of the ring is missing. A lifter carriage on two rods sits there: raised, its pad is flush with the ring; lowered, it releases the pen. The joint is cut at an angle so the steel pin always bridges it.
- **Crank and rod with a dead centre.** Servo B turns a crank (radius 6.3 mm); a 14 mm connecting rod pushes the lifter carriage. In the "pen up" position crank and rod are in line, so the height hardly depends on the servo angle and the springs cannot push the servo back. The stroke is 7.6 mm; the pen lifts 5 mm.
- **Servo A sits inside the drum.** The servo horn engages a slot in a fixed horn anchor; the servo body turns the drum. There is no bracket above the revolver. The drum runs on a 608ZZ bearing clamped between bearing ring and horn anchor.
- **Metal guides.** Every carriage runs on a 2 mm rod with a steel spring and a 1.5 mm rod as anti-rotation guide.
- **No screw in plastic.** Every joint has a nut in a pocket or slot. Walls around screws are at least 2.4 mm.
- **Belt.** One continuous, uncut belt runs around a rounded web in the belt arm and is held by a toothed clamp on each side. It leaves the gondola at x = ±8 mm, 176 mm above the pen tip.

The Fusion component `50_Gondel_V2` is the gondola; `51_Druckteile_V2` has the parts laid out in print position (in the archive `cad/fusion/V-Shape-Plotter.f3d`).

<p align="center">
  <img src="img/gondola-overview.png" alt="Gondola overview" width="420">
  <img src="img/gondola-top-open.png" alt="Top view without drum cover" width="420">
</p>

## Before you start

Tighten screws **hand-tight** only; the nuts sit in plastic. Work in the order below, building four sub-assemblies on the table before joining them: base module, lifter module, drum cassette, then servo A and pens.

## A. Press in the pins

1. Press one 14 mm pin into the nose of each of the three pen carriages until it stops inside. It protrudes 7 mm.
2. Press the black double-arm servo horn into the slot of all three horn anchors and take the anchor where it sits snug with no play.
3. Press the second 14 mm pin into the lifter carriage from the end face (4 mm protrusion).
4. Press the 8 mm pin into the small hole in the crank next to the centre hole. It protrudes 3 mm on the smooth side; the slotted side stays free.
5. Nothing is drilled in the servo horns.

A drop of cyanoacrylate fixes a loose pin.

## B. Base module

1. Put three M3 nuts into the pockets in the middle of the base plate from below. Place the bearing block (it fits only one way; the nut slot in its column faces the belt arm). Fasten with 3 × M3 × 12.
2. Slide an M3 nut into the slot of the bearing-block column.
3. Slide an M3 nut into the bottom and the top of each post. Screw the posts from below with M3 × 12, slots facing outward.
4. Glide feet: nut into the pocket, M3 × 8 from above.
5. Belt arm: two M4 nuts into the base plate from below, screw the arm on with 2 × M4 × 16. Put two M5 nuts into the clamp block from below and an M3 nut into each of the two outer slots from above. **Do not cut the belt:** lay the middle of the belt on edge from above into the channel, smooth back around the rounded web, teeth outward. Put a belt clamp (`24_Riemenklemme`) on each side with the ribs toward the belt. Lay the belt cover on and fasten with 2 × M5 × 20. Finally drive in the two M3 × 12 from the outside until the clamps bite into the belt teeth. To shift the belt later, loosen only these two M3.

## C. Lifter module

1. Press two M2 nuts into the pockets on the inside of the servo wall. Insert servo B from outside through the cut-out, shaft pointing inward and down. Fasten with 2 × M2 × 8.
2. Hold the lifter carriage with the pad up between the blocks. Push both 49 mm rods from above through the carriage into the blind holes of the lower block.
3. Put the head piece on the rod ends, an M3 nut in its slot, and fasten from behind with M3 × 12.
4. **Check:** the lifter carriage must fall by itself when you tilt the module.
5. Lay the black single-arm horn into the slot of the crank. Drive servo B to "pen up". Put the connecting rod on the hinge pin of the lifter carriage and on the crank pin, then press the horn onto the shaft so the crank pin points exactly at the lifter carriage and the rod is straight. Tighten the horn screw through the centre hole of the crank.

## D. Park ring

1. Lay the park ring on the four posts, **smooth side up**, and fasten with 4 × M3 × 12 in the countersinks.
2. Slide M3 nuts into the slots of the two blocks on the lifter bracket. Hold the bracket under the two lower ears of the ring and thread in 2 × M3 × 12 loosely.
3. Slide the bracket until the pad is centered in the angled gap (about 0.3 mm air each side), then tighten.
4. Stops: put an M3 × 12 from below into each of the two free holes at the top of the ring and lock with a nut on top. The nuts are the end stops for the driver pins at about 70°.

## E. Drum cassette

1. Slide two M2 nuts into the slots of the servo box on the upper drum from the long outer side.
2. Press the bearing into the lower drum from below. Put three M3 nuts into the pockets on top, then screw the bearing ring on from below with 3 × M3 × 12.
3. Lay the upper drum upside down, columns up. Push the three 2 mm rods into the outer blind holes and the three 1.5 mm rods into the inner ones.
4. Slide one spring over each 2 mm rod.
5. Put an M3 nut in the slot on top of each carriage and thread an M3 × 12 two turns. Push the carriages on upside down: spring pocket toward the cover disc, driver pin outward.
6. Lay the horn anchor loosely in the middle, slot toward the cover disc. It stays captive in the cassette. Slide M3 nuts into the slots of the five columns. Place the lower drum so all rods enter their blind holes and fasten with 5 × M3 × 12.
7. **Check:** every carriage can be pushed 6.5 mm against its spring and springs back by itself.

## F. Insert the cassette

1. Put the lifter up; the pad is flush with the ring.
2. Lower the cassette from above. The bearing slides over the journal, the three driver pins rest on ring and pad. Press the cassette down against the springs.
3. Turn the drum to the middle position. Put the M3 × 20 from above through the servo box into the horn anchor and turn it until it drops onto the tongue of the journal. Then tighten.
4. **Check:** the drum turns smoothly, with no wobble, 70° left and right to the stops.
5. Drive servo A to A90, push the double-arm horn on parallel to the long servo side, and screw it. Put the servo into the box with the shaft down and rock the drum slightly until the horn drops into the slot of the horn anchor. The tabs must sit flush; if there is a gap, put a spacer plate under each tab. Fasten with 2 × M2 × 8.
6. Route the servo cable up in a loose loop; the drum turns 132°.

## G. Insert the pens

1. Lay the gondola flat on the table on its three glide feet, lifter up.
2. For pens thinner than 18 mm insert the matching pen insert from above first, slot facing away from the clamp screw. Put the setting gauge under a pen bore. Push the pen from above through drum and carriage until the tip rests on the gauge. Tighten the clamp screw lightly. Repeat for all three pens.

To swap the cassette, loosen the two M2 at servo A and the M3 × 20 in the horn anchor; lift the drum with the pens out upwards.

## Adjustment

Three things are set once: the servo angles in `config/wbot.yaml`, the flushness of the pad, and the pen height.

| `wbot.yaml` value | Old | New | Why |
|---|---:|---:|---|
| `servos.pen.up_deg` | 20 | **44** | crank at dead centre, pen 5 mm above the board (1744 µs) |
| `servos.pen.down_deg` | 0 | **−44** | crank swung 88°, pad 7.6 mm lower (1256 µs) |
| `servos.pen.min_deg` / `max_deg` | ±44 | ±44 | unchanged |
| `servos.revolver.slots_deg` | −60, 0, 60 | −60, 0, 60 | unchanged (A30 / A90 / A150) |
| `servos.revolver.min_deg` / `max_deg` | ±90 | **±66** | hard window 1133–1867 µs; mechanical stop at 70° |

(The repository already contains the new values.)

- **Pen servo direction.** If your servo turns the other way, swap the two values (up −44, down 44) and re-seat the horn. The crank may swing to either side.
- **Real servo travel.** The crank must visibly make a quarter turn between "up" and "down". If it turns only about 45°, the 5.56 µs/° assumption is wrong and the pulse window has to be twice as wide.
- **Revolver window.** If the window is still ±90, servo A drives against the stop at power-on. Nothing breaks, but the servo gets warm. Set the window before the first run with the drum installed.
- **Servo A horn.** Mount the double-arm horn so it is parallel to the long servo side at A90. The spline indexes in 17° steps; trim the rest with `servos.revolver.trim_deg` (D-049) until the middle driver pin sits centered on the pad. Software trim is good for about +-15 deg; for anything else use the adjustable horn anchor (D-050): drum zero is then set mechanically from the front, no disassembly.
- **Colour order.** Which colour writes at A30 and which at A150 depends on your servo's direction. Just insert the pens accordingly.
- **Pad flush.** Drive "pen up" and lay a ruler over ring and pad. If the pad is lower than the ring, use a longer connecting rod (14.15 or 14.30); if higher, a shorter one (13.85 or 13.70). Target: at most 0.15 mm step.
- **Pen height.** Use the 5 mm gauge as in step G. If a line is too faint, set the pen 0.5–1 mm lower. The carriage has 1.5 mm of reserve to the hard stop.
- **Pressure on the board.** The gondola hangs slightly tilted on the belts and rests on the two glide feet at pen-tip height. The belts can hardly pull toward the board, so contact force is only a few percent of the gondola weight. The spring is therefore deliberately soft. If the gondola visibly lifts off its feet when the pen lowers, the spring is too strong or the pen sits too low.

## Frame, counterweights, belt

<p align="center">
  <img src="img/counterweight-open.png" alt="Counterweight, open" width="320">
  <img src="img/counterweight-back.png" alt="Counterweight, rear" width="320">
</p>

- **Motors** sit on the board frame near the top corners (anchors at x = 47 and 1453 mm, y = 1041 mm, 41 mm above the board; see `geometry.anchor_*` in `config/wbot.yaml`). Print the left and right motor mounts and fix them to the frame (the three clamp riders and the Fusion model show how), fit a pulley on each motor shaft and an idler (`33n_Umlenkrolle`) where the belt turns down. This part of the guide is still thin; open `cad/fusion/V-Shape-Plotter.f3d` for the reference layout.
- **Belt:** GT2, 6 mm, open, over the pulley — **not** wound on a spool, so belt travel is exactly linear in motor rotation. The free end on each side carries a counterweight (about 150 g with filler).
- **Counterweights:** body with an integral belt jaw, lid (4 × M3 × 12 into nuts in side slots) and clamp plate (2 × M3 × 16). Fill the chamber (49 cm³) with about 97 g of filler.
- **Hang the counterweights before powering the motors.** An unpowered stepper holds nothing; the gondola falls.
- Mount the DLC32 on its holder next to the board.

## Possible trouble spots

These are the places where the mechanism can bind, with what is already designed against it. The numbers are calculated, not measured.

| Place | What can happen | Built-in remedy | If it still sticks |
|---|---|---|---|
| Joint between park ring and lifter pad | Steel pin drops into the gap or catches on the edge | Gap is angled so the pin always rests on both sides; edges chamfered 0.4 mm | Break edges with sandpaper |
| Lifter carriage skewed, rubs on ring | With 0.35 mm of bore clearance the pad tip can wander 0.45 mm sideways | 0.8 mm air each side, 2 mm rods, 28 mm of guide length | Loosen bracket, re-center pad in the gap |
| Pad not flush with ring | Step at colour change; the pad tips about 0.2 mm under load | Dead centre makes height independent of servo angle | Use a longer connecting rod (14.15 or 14.30) |
| Lifter carriage jams on its rods | The rod pulls 13 mm off-axis; about a third of the force becomes friction | Servo B has roughly 20× force reserve | Ream the bores |
| Pen carriage does not follow the pad down | The weak spring must overcome rod friction (guide rod sits 11 mm off the pin, about a quarter of the spring force is lost) | — | Ream the bore, use a 0.3 × 4 × 25 spring |
| Drum turns while the pen is down | The steel pin hits the ring edge, servo A stalls | Only software prevents this | Lift pen, then turn (the software does this) |
| Servo A goes beyond ±66° | Drum hits the stop nut at 70°; servo gets warm | Window set in `wbot.yaml` | Limit the window |
| Horn has play in the anchor | Colours don't hit the same spot | Horn anchor in three widths | Take the next-tighter anchor |
| Belt slips in the channel | Clamps don't grip the teeth deeply enough | Toothed clamp on each side presses the belt onto the web; friction holds even without clean ribs | Re-tighten the two M3; use M3 × 16 if needed |

## Open points / assumptions to verify on the real part

The gondola has been collision-checked over 34 positions (drum −70° to +70°, lifter swung both ways) with no overlap. These assumptions still need confirmation on a printed gondola:

- **Servo dimensions:** designed to the MG90S drawing (18.5 mm bottom to tab top, 32.5 mm overall, so 14 mm from tab to shaft end). Horn slots tolerate 0.3 mm less and 0.6 mm more; spacer plates cover more.
- **Servo horns:** black horns with 1 mm holes on a 2 mm grid; the single-arm horn is 19.5 mm long. Horn anchor and crank hold the horn in a trapezoid slot (5.5 mm wide at the hub, 4.0 mm at the tip, 16 mm long), nothing is drilled. Arm width is not measured on your horns, hence three anchor widths.
- **Spring rate:** estimated 0.14 N/mm for 0.3 × 4 × 20 (the coil count is not specified).
- **Pen diameter:** pens up to 18.5 mm fit directly; thinner ones get an insert (11, 13, 15, 17 mm).
- **Software:** the new pen angles and revolver window in `wbot.yaml` (done in this repo).

The revolver may only turn with the pen **up**. With the lifter down, the driver pin runs against the ring edge. The software enforces the order lift → wait → turn → wait → lower.
