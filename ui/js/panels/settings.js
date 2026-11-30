// Tab "Settings": view and change key config values (GET/PUT /api/config), load the firmware config.
import { h, fmt, getPath, setPath, copyText, downloadBlob } from '../util.js';
import { icon } from '../icons.js';
import { store } from '../store.js';
import { api } from '../api.js';
import { run, toast } from '../ui.js';
import { numField, selectField, toggle } from '../widgets.js';

const G = (title, hint, fields, extra) => ({ title, hint, fields, extra });
const N = (path, label, unit, step = 'any') => ({ path, label, unit, step, kind: 'num' });
const XY = (path, label, unit = 'mm') => ({ path, label, unit, kind: 'xy' });

const GROUPS = [
  G('Board', null, [N('board.width_mm', 'Width', 'mm'), N('board.height_mm', 'Height', 'mm'), N('board.margin_mm', 'Edge margin (sides without their own)', 'mm')]),
  G('Motion', null, [N('motion.travel_feed_mm_min', 'Rapid', 'mm/min', 50), N('motion.draw_feed_mm_min', 'Drawing', 'mm/min', 50),
    N('motion.jog_feed_mm_min', 'Jog', 'mm/min', 50), N('motion.acceleration_mm_s2', 'Acceleration', 'mm/s²', 10), XY('motion.park_position', 'Park position')]),
  G('Predistortion', 'Kinematics accuracy: a smaller tolerance means more points.', [N('motion.predistort_tolerance_mm', 'Tolerance', 'mm', 0.005),
    N('motion.max_chord_mm', 'Longest chord', 'mm'), N('motion.min_chord_mm', 'Shortest chord', 'mm')]),
  G('Pen servo', null, [N('servos.pen.up_deg', 'Up angle', '°', 0.5), N('servos.pen.down_deg', 'Down angle', '°', 0.5), N('servos.pen.settle_s', 'Settle time', 's', 0.05),
    N('servos.pen.speed_deg_s', 'Speed', '°/s', 10), N('servos.pen.center_us', 'Center', 'µs', 1), N('servos.pen.trim_deg', 'Zero trim', '°', 0.1), N('servos.pen.us_per_deg', 'Pulse per degree', 'µs/°', 0.001)]),
  G('Revolver servo', null, [{ path: 'servos.revolver.slots_deg', label: 'Slot angles', unit: '°', kind: 'list' }, N('servos.revolver.settle_s', 'Settle time', 's', 0.05),
    N('servos.revolver.speed_deg_s', 'Speed', '°/s', 10), N('servos.revolver.center_us', 'Center', 'µs', 1), N('servos.revolver.trim_deg', 'Zero trim', '°', 0.1), N('servos.revolver.us_per_deg', 'Pulse per degree', 'µs/°', 0.001)]),
  G('Motors, belts and drive', 'Caution: these values determine the drawing accuracy. Change them only after measuring. The drawing area follows the motor positions while "Follow the motor positions" below is on.', [XY('geometry.anchor_left', 'Left motor'), XY('geometry.anchor_right', 'Right motor'),
    N('drive.pulley_teeth', 'Pulley teeth', '', 1), N('drive.belt_pitch_mm', 'Belt pitch', 'mm', 0.1), N('drive.microsteps', 'Microsteps', '', 1),
    N('geometry.pulley_pitch_radius_mm', 'Pulley radius', 'mm', 0.001), N('geometry.belt_scale_left', 'Belt scale left', '×', 0.0005), N('geometry.belt_scale_right', 'Belt scale right', '×', 0.0005),
    XY('geometry.pen_offset_mm', 'Pen offset'), { path: 'geometry.model', label: 'Model', kind: 'select', options: [['tangent', 'tangent (exact)'], ['naive', 'naive (no predistortion)']] }], 'drive'),
];

const marginsOf = (b) => { const m = b.margin_mm ?? 0; return [b.margin_left_mm ?? m, b.margin_bottom_mm ?? m, b.margin_right_mm ?? m, b.margin_top_mm ?? m]; };
const fwAnchorsOf = (cfg) => {                                   // what the generated FluidNC config contains
  const boot = cfg.firmware.boot_physical ?? [0, 0], sub = (a) => [a[0] - boot[0], a[1] - boot[1]];
  return [cfg.firmware.anchor_left ?? sub(cfg.geometry.anchor_left), cfg.firmware.anchor_right ?? sub(cfg.geometry.anchor_right)];
};
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

export function mountSettings(root) {
  const ctl = [];            // {path, kind, get(), set(v), cur?(cfg), skip?()}
  const orig = () => store.get('config');
  const dirtyNote = h('span', { class: 'chip', hidden: true }, 'Unsaved changes');
  const saveBtn = h('button', { class: 'btn primary', type: 'button' }, icon('save'), 'Save');
  const resetBtn = h('button', { class: 'btn', type: 'button' }, icon('refresh'), 'Reset');
  const markDirty = () => { dirtyNote.hidden = !Object.keys(patch()).length; paintDerived(); };
  const curOf = (c, cfg) => (c.cur ? c.cur(cfg) : getPath(cfg, c.path));

  function build(f) {
    if (f.kind === 'num') {
      const c = numField({ label: f.label, unit: f.unit, step: f.step, onInput: markDirty });
      ctl.push({ path: f.path, kind: 'num', get: c.get, set: (v) => { c.input.value = v ?? ''; } });
      return c.el;
    }
    if (f.kind === 'select') {
      const c = selectField({ label: f.label, options: f.options, onChange: markDirty });
      ctl.push({ path: f.path, kind: 'select', get: () => c.select.value, set: (v) => { c.select.value = v; } });
      return c.el;
    }
    const n = f.kind === 'xy' ? 2 : 3;
    const cs = Array.from({ length: n }, (_, i) => numField({ label: `${f.label}${f.kind === 'xy' ? (i ? ' Y' : ' X') : ` ${i + 1}`}`, unit: f.unit, onInput: markDirty }));
    ctl.push({ path: f.path, kind: 'arr', get: () => { const v = cs.map((c) => c.get()); return v.some((x) => x == null) ? null : v; },
      set: (v) => cs.forEach((c, i) => { c.input.value = v?.[i] ?? ''; }) });
    return h('div', { style: { display: 'contents' } }, cs.map((c) => c.el));
  }
  const valueOf = (path) => ctl.find((c) => c.path === path)?.get();

  /* Colors */
  const colorBox = h('div', { class: 'cfg-colors' });
  let colorRows = [];
  function loadColors(cols) {
    colorRows = cols.map((c) => ({ name: h('input', { type: 'text', value: c.name, 'aria-label': 'Color name', onInput: markDirty }), hex: h('input', { type: 'color', value: c.hex, 'aria-label': 'Color value', onInput: markDirty }) }));
    colorBox.replaceChildren(...colorRows.flatMap((r) => [r.hex, r.name]));
  }
  const colors = () => colorRows.map((r) => ({ name: r.name.value.trim() || 'Color', hex: r.hex.value }));

  /* Drawing area: follows the motors, or is set by hand */
  const areaAuto = toggle({ label: 'Follow the motor positions', onChange: () => markDirty() });
  const mf = ['Left', 'Bottom', 'Right', 'Top'].map((n) => numField({ label: `${n} margin`, unit: 'mm', step: 5, onInput: () => { areaAuto.set(false); markDirty(); } }));
  ['margin_left_mm', 'margin_bottom_mm', 'margin_right_mm', 'margin_top_mm'].forEach((k, i) => ctl.push({ path: `board.${k}`, kind: 'num', get: mf[i].get,
    set: (v) => { mf[i].input.value = v ?? ''; }, cur: (cfg) => marginsOf(cfg.board)[i], skip: () => areaAuto.get() }));
  ctl.push({ path: 'board.area_auto', kind: 'bool', get: areaAuto.get, set: areaAuto.set, cur: (cfg) => cfg.board.area_auto !== false });
  const areaLine = h('p', { class: 'muted', style: { fontSize: '14px' } });
  const fitBtn = h('button', { class: 'btn', type: 'button', title: 'Largest area where both belts pull and small belt errors stay small, for the saved motor positions' }, icon('target'), 'Fit to the motors now');
  fitBtn.addEventListener('click', () => run(fitBtn, async () => {
    const cfg = await api.fitArea();
    store.set({ config: cfg });
    toast('Drawing area fitted to the motor positions.', 'ok');
    load();
  }));

  /* Firmware anchors (what the board's FluidNC config contains) */
  const fwFollow = toggle({ label: 'The firmware config uses the real motor positions', onChange: () => { markDirty(); paintFw(); } });
  const fwF = ['left X', 'left Y', 'right X', 'right Y'].map((n) => numField({ label: `Firmware ${n}`, unit: 'mm', onInput: markDirty }));
  const fwNote = h('div', { class: 'note warn', hidden: true });
  const fwGrid = h('div', { class: 'cfg-grid' }, fwF.map((c) => c.el));
  const fwDesired = () => {
    if (fwFollow.get()) return { anchor_left: null, anchor_right: null };
    const v = fwF.map((c) => c.get());
    return v.some((x) => x == null) ? null : { anchor_left: [v[0], v[1]], anchor_right: [v[2], v[3]] };
  };
  function paintFw() { fwGrid.hidden = fwFollow.get(); }

  const stepsNote = h('p', { class: 'field-hint' });
  function paintDerived() {
    const cfg = orig();
    if (!cfg) return;
    const teeth = valueOf('drive.pulley_teeth'), pitch = valueOf('drive.belt_pitch_mm'), ms = valueOf('drive.microsteps');
    const spm = teeth && pitch && ms ? cfg.drive.motor_steps_per_rev * ms / (teeth * pitch) : null;
    const r = teeth && pitch ? teeth * pitch / (2 * Math.PI) : null;
    stepsNote.textContent = spm ? `${fmt(spm, 1)} steps per mm (the firmware config uses this) · pitch radius of this pulley ${fmt(r, 3)} mm. A different pulley updates the radius too; upload a new firmware config to the board afterwards.` : '';
  }

  function patch() {
    const cfg = orig(), out = {};
    if (!cfg) return out;
    for (const c of ctl) {
      if (c.skip?.()) continue;
      const v = c.get();
      if (v == null) continue;
      if (!same(v, curOf(c, cfg))) setPath(out, c.path, v);
    }
    if (colorRows.length && JSON.stringify(colors()) !== JSON.stringify(cfg.colors.map((x) => ({ name: x.name, hex: x.hex.toLowerCase() })))) out.colors = colors();
    const fw = fwDesired();
    if (fw && !same(fw, { anchor_left: cfg.firmware.anchor_left ?? null, anchor_right: cfg.firmware.anchor_right ?? null })) out.firmware = { ...(out.firmware ?? {}), ...fw };
    return out;
  }
  function load() {
    const cfg = orig();
    if (!cfg) return;
    for (const c of ctl) c.set(curOf(c, cfg));
    loadColors(cfg.colors);
    const [fl, fr] = fwAnchorsOf(cfg);
    fwFollow.set(cfg.firmware.anchor_left == null && cfg.firmware.anchor_right == null);
    [fl[0], fl[1], fr[0], fr[1]].forEach((v, i) => { fwF[i].input.value = v ?? ''; });
    paintFw();
    paintArea(cfg);
    markDirty();
  }
  function paintArea(cfg) {
    const [l, b, r, t] = marginsOf(cfg.board);
    areaLine.textContent = `Allowed drawing area: X ${fmt(l, 0)}…${fmt(cfg.board.width_mm - r, 0)}, Y ${fmt(b, 0)}…${fmt(cfg.board.height_mm - t, 0)} mm. ${cfg.board.area_auto !== false ? 'It follows the motor positions.' : 'It is set by hand and stays when the motors move.'}`;
    const [fl, fr] = fwAnchorsOf(cfg), g = cfg.geometry;
    const differs = Math.hypot(fl[0] - g.anchor_left[0], fl[1] - g.anchor_left[1]) > 0.05 || Math.hypot(fr[0] - g.anchor_right[0], fr[1] - g.anchor_right[1]) > 0.05;
    fwNote.hidden = !differs;
    fwNote.textContent = differs ? `The firmware config assumes the motors at ${fmt(fl[0], 0)} | ${fmt(fl[1], 0)} and ${fmt(fr[0], 0)} | ${fmt(fr[1], 0)} mm, the real ones are at ${fmt(g.anchor_left[0], 0)} | ${fmt(g.anchor_left[1], 0)} and ${fmt(g.anchor_right[0], 0)} | ${fmt(g.anchor_right[1], 0)} mm. The host compensates, which is right while the board still runs the old firmware config. After you upload the new one, switch on "The firmware config uses the real motor positions" and save.` : '';
  }

  saveBtn.addEventListener('click', () => run(saveBtn, async () => {
    const p = patch();
    if (!Object.keys(p).length) { toast('No changes.', 'info'); return; }
    const cfg = await api.putConfig(p);
    store.set({ config: cfg });
    toast('Settings saved.', 'ok');
    load();
  }));
  resetBtn.addEventListener('click', () => { load(); toast('Changes discarded.', 'info'); });

  root.append(h('div', { class: 'sect', style: { position: 'sticky', top: '0', zIndex: '3', background: 'var(--surface)', paddingBottom: 'var(--sp-3)' } },
    h('div', { class: 'row', style: { alignItems: 'center' } }, saveBtn, resetBtn, dirtyNote)));
  for (const g of GROUPS) {
    root.append(h('div', { class: 'sect' }, h('h2', null, g.title), g.hint ? h('div', { class: 'note warn' }, g.hint) : null,
      h('div', { class: 'cfg-grid' }, g.fields.map(build)), g.extra === 'drive' ? stepsNote : null));
    if (g.extra === 'drive') {
      root.append(h('div', { class: 'sect', id: 'drawing-area' }, h('h2', null, 'Drawing area'),
        h('p', { class: 'muted', style: { fontSize: '14px' } }, 'The part of the board the pen may reach. Near the motors the belts get flat and small errors grow, so it depends on where the motors are.'),
        areaAuto.el, areaLine, h('div', { class: 'cfg-grid' }, mf.map((c) => c.el)), h('div', { class: 'row' }, fitBtn)));
    }
  }
  root.append(h('div', { class: 'sect' }, h('h2', null, 'Colors (revolver slots)'), colorBox,
    h('p', { class: 'field-hint' }, 'The number of colors is tied to the revolver slots.')));

  /* Firmware config */
  const pre = h('pre', { class: 'fw mono', hidden: true });
  let fwText = '';
  const getFw = async () => (fwText = await api.firmwareConfig());
  const showBtn = h('button', { class: 'btn', type: 'button' }, 'Show');
  const dlBtn = h('button', { class: 'btn', type: 'button' }, icon('download'), 'Download');
  const cpBtn = h('button', { class: 'btn', type: 'button' }, icon('copy'), 'Copy');
  showBtn.addEventListener('click', () => run(showBtn, async () => { if (!pre.hidden) { pre.hidden = true; showBtn.textContent = 'Show'; return; } await getFw(); pre.textContent = fwText; pre.hidden = false; showBtn.textContent = 'Hide'; }));
  dlBtn.addEventListener('click', () => run(dlBtn, async () => { await getFw(); downloadBlob(fwText, 'config.yaml', 'text/yaml'); toast('config.yaml downloaded.', 'ok'); }));
  cpBtn.addEventListener('click', () => run(cpBtn, async () => { await getFw(); toast((await copyText(fwText)) ? 'Firmware config copied.' : 'Copy not available.', 'info'); }));
  root.append(h('div', { class: 'sect' }, h('h2', null, 'Firmware config (FluidNC)'),
    h('p', { class: 'muted', style: { fontSize: '14px' } }, 'Generated from the values above (steps per mm, motor positions, servo windows). The file is only loaded here, not uploaded to the machine.'),
    fwNote, fwFollow.el, fwGrid, h('div', { class: 'row' }, showBtn, dlBtn, cpBtn), pre));

  let loaded = false;                       // the first load fills every field, whatever the empty form looks like
  store.on('config', () => { if (!loaded || !Object.keys(patch()).length) { load(); loaded = !!orig(); } else if (orig()) paintArea(orig()); }, { immediate: true });
}
