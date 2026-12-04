# README previews

The animation and the screenshot at the top of the main README are generated, not recorded, so they can be redone whenever the design or the UI changes.

| Picture | Made by | From |
|---|---|---|
| `docs/img/hero.gif` | `node render.mjs hero` | `scene.html` + the mesh export of the gondola |
| Sprite sheet for the GitHub profile | `node render.mjs sprite` | the same scene, 16:9, without captions |
| `docs/img/ui-simulator.png` | `node ui-screenshot.mjs` | the real web UI drawing `elements.json` in the simulator |

Needs Node 20+, ffmpeg and once `npm install && npx playwright install chromium` in this folder.

## Revolver animation

`scene.html` is a small three.js scene. It loads the bodies of `50_Gondel_V2` as exported from Fusion (`v1.0/cad/montage_export/meshes_v39_gondola.json`, world coordinates in mm) and moves them the way the machine does:

- the drum with pens, sleeves, servo carrier and servo A turns about its axis (x = 0, y = 34), the drive shaft stands still;
- servo B's crank swings 88°, the connecting rod raises the pad, and the pad lifts the active pen 5 mm until its pin is flush with the park ring.

The lifter dimensions are the constants of `v1.0/cad/source/gondola_v2_fusion.py`; body names decide which group a body moves with (`groupOf` in `scene.html`), so new bodies need a line there. The timeline (`setTime(t)`) is one seamless loop over all three colours.

```sh
node render.mjs frame 2.4     # one frame at t = 2.4 s -> out/frame.png, to check a change
node render.mjs hero          # docs/img/hero.gif
node render.mjs sprite        # out/revolver-sprite.jpg
```

After a design change, export the meshes again: run `export_meshes_fusion.py` inside Fusion (it only reads the design), copy the file to `v1.0/cad/montage_export/` under the new version number and pass it with `?meshes=` or change the default in `scene.html`.

## UI screenshot

```sh
python docs/preview/make_demo_config.py                              # out/demo.yaml: tidy motor positions and pen colours
python -m wbot --config docs/preview/out/demo.yaml serve --http-port 8011
node docs/preview/ui-screenshot.mjs                                   # takes the picture when the job is 72 % done
```

The simulator runs at ten times real time (`SPEED=10`, under a minute): in real time the board view, which keeps the last 40 000 trace segments, would already have dropped the first strokes. The time estimate shown in the picture is shorter by the same factor. What is drawn is in `elements.json` (the same element list the editor keeps in the browser). `VIEW=1280x720 OUT=out/ui-16x9.png` gives another size, for example the 16:9 picture on the profile page.
