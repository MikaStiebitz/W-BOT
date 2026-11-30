// Servo calibration page (/servo/): drive the pen servo (B) and the revolver servo (A) to angles, find the right
// pen up/down angle and revolver slots, try the colour change, and save everything to the config. No board view.
// Nothing moves unless a button is clicked; the E-stop in the header and the space bar always work.
import { h, fmt, sleep, downloadBlob } from '../js/util.js';
import { icon } from '../js/icons.js';
import { store, persist } from '../js/store.js';
import { api, startWs } from '../js/api.js';
import { run, gate, toast, reportError } from '../js/ui.js';
import { numField, selectField, toggle, slider, swatch } from '../js/widgets.js';
import { caps } from '../js/caps.js';
import { mountHeader, triggerEstop } from '../js/panels/header.js';
import { initSliders } from '../js/sliderfx.js';

const SPEEDS = [['0', 'Servo speed (direct)'], ['90', '≈ 90 °/s'], ['30', '≈ 30 °/s'], ['10', '≈ 10 °/s (slow)'], ['4', '≈ 4 °/s (very slow)']];
const STEP_S = 0.5;                       // slow moves send a new angle this often (every command waits ~0.3 s settle time anyway)
const r1 = (v) => Math.round(v * 10) / 10;
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

let stopFlag = false, busy = false;
const speed = selectField({ label: 'Move speed', options: SPEEDS, value: '0' });
const cards = [];
const mism = { pen: false, revolver: false };      // the board runs another servo window than the config
const override = toggle({ label: 'Move anyway (the angles will not match the real ones)', checked: false });
let autosave = () => {};

const stateOf = (which) => (which === 'pen' ? store.get('state')?.pen : store.get('state')?.revolver);
const curAngle = (which) => stateOf(which)?.angle ?? null;
const sendAngle = (which, a) => (which === 'pen' ? api.pen(a) : api.revolver({ angle: a }));
const savedWindow = (which) => store.get('state')?.limits?.[which] ?? [-44, 44];

async function go(which, target) {
  const cur = curAngle(which), v = Number(speed.select.value);
  if (!v || cur == null || Math.abs(target - cur) < 1) { await sendAngle(which, target); return; }
  const n = Math.max(2, Math.ceil(Math.abs(target - cur) / (v * STEP_S)));
  for (let i = 1; i <= n && !stopFlag; i++) await sendAngle(which, cur + (target - cur) * i / n);
}
async function session(label, fn, info) {
  if (busy) return;
  busy = true; stopFlag = false; paintAll();
  try { await fn(); info && (info.textContent = stopFlag ? `${label}: stopped.` : `${label}: done.`); }
  catch (e) { info && (info.textContent = `${label}: aborted.`); reportError(e); }
  finally { busy = false; paintAll(); }
}

/* ---------- one card per servo ---------- */
function servoCard(which, title, sub) {
  const isPen = which === 'pen';
  const dirty = { v: false };
  let tgtEdited = false;                    // the target field holds something the user typed: the live angle must not overwrite it
  const mark = () => { dirty.v = true; paintBar(); paintDerived(); };
  const nf = (label, unit, step) => numField({ label, unit, step, onInput: mark, onChange: () => autosave() });
  const F = { swing: nf('Swing each side', '°', 1), trim: nf('Zero trim', '°', 0.1), center: nf('Centre pulse', 'µs', 1), upd: nf('Pulse per degree', 'µs/°', 0.001),
    up: isPen ? nf('Pen up', '°', 0.5) : null, down: isPen ? nf('Pen down', '°', 0.5) : null, slots: [] };

  const angleEl = h('span', { class: 'big' }, '–'), pulseEl = h('small'), axisEl = h('small');
  const track = h('div', { class: 'sv-track' }), ends = h('div', { class: 'sv-ends' });
  const sl = slider({ min: -44, max: 44, step: 'any', value: 0, label: `${title} angle` });
  const tgt = numField({ label: 'Target angle', unit: '°', step: 0.5, value: 0 });
  const goBtn = h('button', { class: 'btn primary', type: 'button' }, icon('send'), 'Go');
  const tgtMsg = h('div', { class: 'note warn', hidden: true });
  const widen = h('button', { class: 'btn sm', type: 'button' }, 'Set swing to fit');
  const pulseF = numField({ label: 'or target pulse', unit: 'µs', step: 1 });
  const pulseBtn = h('button', { class: 'btn', type: 'button' }, 'Go to pulse');
  const derived = h('div', { class: 'sv-derived' }), warn = h('div', { class: 'note warn', hidden: true });
  const fitNote = h('div', { class: 'note warn', hidden: true });
  const fitBtn = h('button', { class: 'btn sm', type: 'button' }, 'Raise the swing');
  const nudges = [-10, -1, 1, 10].map((d) => { const b = h('button', { class: 'btn', type: 'button' }, d > 0 ? `+${d}°` : `${d}°`); b.addEventListener('click', () => { tgt.input.value = String(r1((curAngle(which) ?? 0) + d)); tgtChanged(); goBtn.click(); }); return b; });
  const info = h('div', { class: 'muted', role: 'status' });
  const goTo = (label) => (v) => session(label, () => go(which, v), info).then(() => { tgtEdited = false; });
  const spec = () => store.get('config')?.servos?.[which];

  const tgtChanged = () => { tgtEdited = true; const v = tgt.get(); if (v != null) sl.input.value = String(Math.min(Math.max(v, sl.input.min), sl.input.max)); paintBar(); };
  tgt.input.addEventListener('input', tgtChanged);
  sl.input.addEventListener('input', () => { tgtEdited = true; tgt.input.value = String(Math.round(Number(sl.input.value) * 2) / 2); paintBar(); });
  sl.input.addEventListener('pointerdown', () => { sl.input._drag = true; });
  window.addEventListener('pointerup', () => { sl.input._drag = false; });
  goBtn.addEventListener('click', () => { const v = tgt.get(); if (v == null) { toast('Enter an angle.', 'error'); return; } goTo(`${title} → ${fmt(v, 1)}°`)(v); });
  widen.addEventListener('click', () => { const v = Math.abs(tgt.get() ?? 0); F.swing.input.value = String(Math.ceil(Math.max(v, Number(F.swing.input.value) || 0) + 2)); mark(); });
  pulseBtn.addEventListener('click', () => {
    const p = pulseF.get(), s = spec();
    if (p == null || !s) { toast('Enter a pulse width.', 'error'); return; }
    const a = (p - s.center_us) / s.us_per_deg - (s.trim_deg ?? 0);
    tgt.input.value = String(r1(a)); tgtChanged(); goBtn.click();
  });

  function presetRow(label, f, swatchHex) {
    const g = h('button', { class: 'btn', type: 'button', title: 'Move there' }, icon('send'), 'Go');
    const t = h('button', { class: 'btn', type: 'button', title: 'Copy the angle the servo was last sent to into this field' }, 'Take current');
    g.addEventListener('click', () => { const v = f.get(); if (v == null) { toast('Enter an angle first.', 'error'); return; } tgt.input.value = String(v); tgtChanged(); goTo(label)(v); });
    t.addEventListener('click', () => { const a = curAngle(which); if (a == null) { toast('The servo has not been moved yet.', 'info'); return; } f.input.value = String(Math.round(a * 2) / 2); mark(); });
    cardBtns.push(g, t);
    return h('div', { class: 'sv-row' }, h('div', { class: 'nm' }, swatchHex ? swatch(swatchHex) : null, label), f.el, g, t);
  }
  const cardBtns = [goBtn, pulseBtn, ...nudges];
  const presets = h('div', { class: 'sv-rows' });
  let slotKey = '';

  function buildPresets(cfg) {
    cardBtns.splice(0, cardBtns.length, goBtn, pulseBtn, ...nudges);
    if (isPen) presets.replaceChildren(presetRow('Up', F.up), presetRow('Down', F.down));
    else {
      F.slots = cfg.colors.map((c, i) => nf(`Slot ${i + 1}`, '°', 0.5));
      presets.replaceChildren(...cfg.colors.map((c, i) => presetRow(`${i + 1} · ${c.name}`, F.slots[i], c.hex)));
    }
  }

  function swingOf(s) { return Math.max(Math.abs(s.min_deg), Math.abs(s.max_deg)); }
  function load(cfg) {
    const s = cfg.servos[which], key = isPen ? 'pen' : cfg.colors.length + ':' + cfg.colors.map((c) => c.name + c.hex).join();
    if (key !== slotKey) { slotKey = key; buildPresets(cfg); }
    const put = (f, v) => { if (document.activeElement !== f.input) f.input.value = v ?? ''; };      // never overwrite a field being typed in
    put(F.swing, swingOf(s)); put(F.trim, s.trim_deg ?? 0); put(F.center, s.center_us); put(F.upd, s.us_per_deg);
    if (isPen) { put(F.up, s.up_deg); put(F.down, s.down_deg); } else F.slots.forEach((f, i) => put(f, s.slots_deg[i]));
    dirty.v = false; paintBar(); paintDerived();
  }

  const num = (f) => f.get();
  function patch() {
    const vals = [F.swing, F.trim, F.center, F.upd, ...(isPen ? [F.up, F.down] : F.slots)].map(num);
    if (vals.some((v) => v == null)) throw new Error(`${title}: every field needs a number.`);
    const W = Math.abs(F.swing.get());
    if (!(W > 0)) throw new Error(`${title}: the swing must be above 0°.`);
    const bad = beyond();
    if (bad) throw new Error(`${title}: ${bad.label} (${fmt(bad.v, 1)}°) is beyond the swing ±${fmt(W, 0)}°. Raise the swing first. Nothing was saved.`);
    const p = { trim_deg: F.trim.get(), center_us: F.center.get(), us_per_deg: F.upd.get(), min_deg: -W, max_deg: W, axis_min: -W, axis_travel: 2 * W };
    if (isPen) { p.up_deg = F.up.get(); p.down_deg = F.down.get(); } else p.slots_deg = F.slots.map(num);
    return p;
  }
  function presetsList() {
    return isPen ? [['Pen up', F.up.get()], ['Pen down', F.down.get()]] : F.slots.map((f, i) => [`Slot ${i + 1}`, f.get()]);
  }
  function beyond() {
    const W = Math.abs(F.swing.get() ?? 0);
    let worst = null;
    for (const [label, v] of presetsList()) if (v != null && Math.abs(v) > W + 1e-9 && (!worst || Math.abs(v) > Math.abs(worst.v))) worst = { label, v };
    return worst;
  }
  fitBtn.addEventListener('click', () => { const b = beyond(); if (!b) return; F.swing.input.value = String(Math.ceil(Math.abs(b.v)) + 2); mark(); autosave(); });
  const edWin = () => { const W = Math.abs(F.swing.get() ?? 0), t = F.trim.get() ?? 0, c = F.center.get() ?? 1500, u = F.upd.get() ?? 5.5556; return { W, lo: c + u * (t - W), hi: c + u * (t + W) }; };

  function paintDerived() {
    const { W, lo, hi } = edWin(), s = spec();
    derived.textContent = `Pulse window ${fmt(lo, 0)}…${fmt(hi, 0)} µs for ±${fmt(W, 1)}°. ${s && dirty.v ? `Saved: ±${fmt(swingOf(s), 1)}°.` : ''}`;
    const bd = beyond();
    fitNote.hidden = !bd;
    fitNote.replaceChildren(bd ? `${bd.label} (${fmt(bd.v, 1)}°) is beyond the swing ±${fmt(W, 0)}°, so nothing is saved yet. ` : '', fitBtn);
    warn.hidden = !(lo < 500 || hi > 2500);
    warn.textContent = warn.hidden ? '' : 'This window leaves the 500…2500 µs range a servo accepts. Reduce the swing or the µs per degree.';
  }
  function paintBar() {
    const { W } = edWin(), cur = curAngle(which), mk = [];
    const pct = (a) => `${Math.min(100, Math.max(0, ((a + W) / (2 * W || 1)) * 100))}%`;
    const add = (a, label, cls = '') => { if (a == null || !Number.isFinite(a)) return; mk.push(h('div', { class: 'sv-mk ' + cls, style: { left: pct(a) } }, h('i'), h('span', null, label))); };
    add(0, '', 'zero');
    if (isPen) { add(F.up.get(), `up ${fmt(F.up.get(), 0)}°`); add(F.down.get(), `down ${fmt(F.down.get(), 0)}°`); }
    else F.slots.forEach((f, i) => add(f.get(), String(i + 1)));
    add(tgt.get(), '', 'tgt');
    add(cur, `${fmt(cur, 1)}°`, 'cur');
    track.replaceChildren(...mk);
    ends.replaceChildren(h('span', null, `−${fmt(W, 0)}°`), h('span', null, '0°'), h('span', null, `+${fmt(W, 0)}°`));
    const [lo, hi] = savedWindow(which), v = tgt.get(), out = v != null && (v < lo - 0.25 || v > hi + 0.25);
    tgtMsg.hidden = !out; widen.hidden = !out;
    tgtMsg.replaceChildren(out ? `${fmt(v, 1)}° is outside the saved window ${fmt(lo, 1)}…${fmt(hi, 1)}°, it is not allowed yet. Raise the swing below (Enter or click out of the field: it saves by itself), then it works.` : '', ' ', widen);
  }

  /* ---------- full range test: pulse width in µs inside the board's own window ---------- */
  let win = null, curUs = null, lowUs = null, highUs = null, reading = false;
  const winInfo = h('div', { class: 'sv-derived' }, 'Window of the board: not read yet.');
  const pSl = slider({ min: 500, max: 2500, step: 1, value: 1500, label: `${title} pulse` });
  const pNum = numField({ label: 'Pulse', unit: 'µs', step: 5, value: 1500 });
  const pGo = h('button', { class: 'btn primary', type: 'button' }, icon('send'), 'Go');
  const pMin = h('button', { class: 'btn', type: 'button' }, 'Min'), pMid = h('button', { class: 'btn', type: 'button' }, 'Centre'), pMax = h('button', { class: 'btn', type: 'button' }, 'Max');
  const reps = numField({ label: 'Sweeps', min: 1, max: 100, step: 1, value: 5 }), dwell = numField({ label: 'Hold at each end', unit: 's', min: 0.3, max: 10, step: 0.1, value: 1.5 });
  const sweepBtn = h('button', { class: 'btn', type: 'button' }, 'Sweep min ↔ max');
  const markLo = h('button', { class: 'btn', type: 'button', title: 'The horn stands at the low end of what it can do: remember this pulse' }, 'Mark low end');
  const markHi = h('button', { class: 'btn', type: 'button', title: 'The horn stands at the high end of what it can do: remember this pulse' }, 'Mark high end');
  const useBtn = h('button', { class: 'btn primary', type: 'button' }, 'Use as range');
  const marks = h('div', { class: 'sv-derived' }), pInfo = h('div', { class: 'muted', role: 'status' });
  const pBtns = [pGo, pMin, pMid, pMax, sweepBtn, markLo, markHi];
  const rangeBox = h('details', { class: 'more', open: true }, h('summary', null, 'Full range test (pulse in µs)'),
    h('div', { class: 'stack more-body' },
      h('p', { class: 'muted', style: { fontSize: '14px' } }, 'Drives the horn by pulse width over the whole window the board allows, to find where it really stops. Big jumps work better than small steps (the gear has play). Go to Min and Max, mark where it stands at its mechanical ends, then use them as range.'),
      winInfo, pSl.input, h('div', { class: 'sv-step' }, pNum.el, pGo), h('div', { class: 'sv-step' }, pMin, pMid, pMax),
      h('div', { class: 'sv-step' }, reps.el, dwell.el, sweepBtn),
      h('div', { class: 'sv-step' }, markLo, markHi, useBtn), marks, pInfo));

  const paintMarks = () => { marks.textContent = `Low end: ${lowUs != null ? fmt(lowUs, 0) + ' µs' : '–'} · High end: ${highUs != null ? fmt(highUs, 0) + ' µs' : '–'} · now: ${curUs != null ? fmt(curUs, 0) + ' µs' : '–'}`; };
  async function readWindow() {
    try { const w = await api.servoWindow({ quiet: true }); win = w[which]; } catch { win = null; }
    if (win) { pSl.setLimits(win.min_us, win.max_us); pNum.setLimits(win.min_us, win.max_us); winInfo.textContent = `Window of the board: ${fmt(win.min_us, 0)}…${fmt(win.max_us, 0)} µs (${win.source === 'board' ? 'read from the board' : 'from the config, simulator'}).`; }
    else winInfo.textContent = 'Window of the board: connect first.';
  }
  async function sendPulse(us) { const r = await api.servoPulse(which, us); curUs = r.us; pSl.input.value = String(r.us); pNum.input.value = String(Math.round(r.us)); paintMarks(); }
  const pulseGo = (label, us) => session(label, async () => { if (!win) await readWindow(); if (!win) throw new Error('Connect the board first.'); await sendPulse(us); }, pInfo);
  pSl.input.addEventListener('input', () => { pNum.input.value = pSl.input.value; });
  pSl.input.addEventListener('change', () => pulseGo('Pulse', Number(pSl.input.value)));
  pGo.addEventListener('click', () => { const v = pNum.get(); if (v == null) { toast('Enter a pulse width.', 'error'); return; } pulseGo(`${fmt(v, 0)} µs`, v); });
  pMin.addEventListener('click', () => win && pulseGo('Min', win.min_us)); pMax.addEventListener('click', () => win && pulseGo('Max', win.max_us));
  pMid.addEventListener('click', () => win && pulseGo('Centre', (win.min_us + win.max_us) / 2));
  sweepBtn.addEventListener('click', () => {
    if (!win) { toast('Read the board window first (connect the board).', 'error'); return; }
    const n = Math.max(1, Math.round(reps.get() ?? 5)), hold = Math.max(0.3, dwell.get() ?? 1.5) * 1000;
    session('Sweep', async () => {
      for (let i = 0; i < n && !stopFlag; i++) {
        pInfo.textContent = `Sweep ${i + 1} of ${n}: max …`; await sendPulse(win.max_us); await sleep(hold); if (stopFlag) break;
        pInfo.textContent = `Sweep ${i + 1} of ${n}: min …`; await sendPulse(win.min_us); await sleep(hold);
      }
    }, pInfo);
  });
  markLo.addEventListener('click', () => { if (curUs == null) { toast('Move the servo first.', 'info'); return; } lowUs = curUs; paintMarks(); });
  markHi.addEventListener('click', () => { if (curUs == null) { toast('Move the servo first.', 'info'); return; } highUs = curUs; paintMarks(); });
  useBtn.addEventListener('click', () => {
    if (lowUs == null || highUs == null || highUs <= lowUs) { toast('Mark the low end and the high end first (high must be above low).', 'error'); return; }
    const upd = F.upd.get() ?? 5.5556, mid = (lowUs + highUs) / 2;
    let center = F.center.get() ?? 1500, trim = (mid - center) / upd;
    if (Math.abs(trim) > 30) { center = Math.round(mid); trim = 0; F.center.input.value = String(center); }
    F.trim.input.value = String(Math.round(trim * 10) / 10);
    F.swing.input.value = String(Math.floor((highUs - lowUs) / 2 / upd * 10) / 10);
    mark(); autosave();
    toast(`Range set: swing ±${F.swing.input.value}°, zero trim ${F.trim.input.value}°. The board needs a new config.yaml for it.`, 'warn');
  });
  paintMarks();

  const calib = h('div', { class: 'grid2' }, F.swing.el, F.trim.el, F.center.el, F.upd.el);
  const el = h('section', { class: 'sv-card', 'aria-label': title },
    h('div', { class: 'sect-h' }, h('h2', null, title), h('span', { class: 'faint' }, sub)),
    h('div', { class: 'sv-read' }, angleEl, pulseEl, axisEl), track, ends,
    h('h3', null, 'Move'), sl.input,
    h('div', { class: 'sv-step' }, tgt.el, goBtn, ...nudges), tgtMsg,
    h('div', { class: 'sv-step' }, pulseF.el, pulseBtn), info,
    rangeBox,
    h('h3', null, isPen ? 'Pen up and down' : 'Colour slots'), presets,
    h('h3', null, 'Servo range and zero'), calib, derived, warn, fitNote,
    h('p', { class: 'field-hint' }, 'Swing: how far the horn may turn to either side of the middle. The board clamps to this window (it is the hard limit). Zero trim: the servo angle at which the mechanism stands in its middle. Pulse per degree: ≈ 5.6 if 1000…2000 µs = 180°, ≈ 10.5 if 500…2400 µs = 180°.'));

  function paint(cfg, reason) {
    const s = stateOf(which), sp = cfg.servos[which], lim = savedWindow(which);
    sl.input.min = lim[0]; sl.input.max = lim[1];
    if (s?.angle != null && !sl.input._drag && !tgtEdited) { sl.input.value = String(s.angle); if (document.activeElement !== tgt.input) tgt.set(r1(s.angle)); }
    angleEl.textContent = s?.angle != null ? `${fmt(s.angle, 1)}°` : '–';
    const ax = store.get('state')?.position?.axes?.[sp.axis];
    pulseEl.textContent = s?.angle != null ? `${fmt(sp.center_us + sp.us_per_deg * (s.angle + (sp.trim_deg ?? 0)), 0)} µs` : '';
    axisEl.textContent = ax != null ? `axis ${sp.axis} = ${fmt(ax, 1)}` : '';
    const v = tgt.get(), out = v != null && (v < lim[0] - 0.25 || v > lim[1] + 0.25);
    const mm = mism[which] && !override.get() ? 'The board still runs another servo window, so angles would not be real. Upload the new config.yaml (see above), or tick "Move anyway".' : '';
    for (const b of cardBtns) gate(b, reason || mm || (b === goBtn && out ? 'Outside the saved window.' : ''));
    sl.input.disabled = !!(reason || mm); paintBar();
    if (store.get('state')?.connection?.status !== 'connected') win = null;      // read again after the next connect (the board may have a new config)
    for (const b of pBtns) gate(b, reason);
    pSl.input.disabled = !!reason;
    if (!win && !reason && !reading) { reading = true; readWindow().finally(() => { reading = false; }); }
  }
  return { el, which, load, paint, patch, isDirty: () => dirty.v, F };
}

/* ---------- colour change ---------- */
const lowerAfter = toggle({ label: 'Lower the pen after the colour change', checked: true });
const pauseF = numField({ label: 'Pause between steps', unit: 's', min: 0, max: 5, step: 0.1, value: 0.3 });
const colorBox = h('div', { class: 'sv-colors' });
const colorInfo = h('div', { class: 'muted', role: 'status' });
const stopBtn = h('button', { class: 'btn danger', type: 'button', hidden: true }, icon('stop'), 'Stop after this step');
stopBtn.addEventListener('click', () => { stopFlag = true; colorInfo.textContent = 'Stopping after the current step …'; });
let colorSig = '';
function changeColor(i) {
  const pen = cards.find((c) => c.which === 'pen'), rev = cards.find((c) => c.which === 'revolver');
  const up = pen.F.up.get(), down = pen.F.down.get(), slot = rev.F.slots[i]?.get();
  if (up == null || down == null || slot == null) { toast('Fill in pen up, pen down and the slot angle first.', 'error'); return; }
  session(`Colour ${i + 1}`, async () => {
    const pause = (pauseF.get() ?? 0.3) * 1000;
    colorInfo.textContent = 'Pen up …'; await go('pen', up); if (stopFlag) return; await sleep(pause);
    colorInfo.textContent = `Revolver to slot ${i + 1} …`; await go('revolver', slot); if (stopFlag) return; await sleep(pause);
    if (lowerAfter.get()) { colorInfo.textContent = 'Pen down …'; await go('pen', down); }
  }, colorInfo);
}

/* ---------- save / board check ---------- */
const saveBtn = h('button', { class: 'btn primary', type: 'button', title: 'Every change is also saved by itself when you leave a field' }, icon('save'), 'Save to config');
const dirtyChip = h('span', { class: 'chip', hidden: true }, 'Unsaved changes');
const checkBtn = h('button', { class: 'btn', type: 'button', title: 'Reads the running configuration of the board ($CD, no motion) and compares it' }, 'Check board config');
const dlBtn = h('button', { class: 'btn', type: 'button' }, icon('download'), 'Download config.yaml');
const boardBox = h('div', { class: 'note info' }, 'The board keeps its own copy of the servo windows. After changing the swing, zero trim, centre or pulse per degree, upload a freshly generated config.yaml to the board and restart it.');
const issuesEl = h('ul', { class: 'sv-issues', hidden: true });

async function save(auto = false) {
  const servos = {};
  try { for (const c of cards) servos[c.which] = c.patch(); } catch (e) { if (!auto) toast(e.message, 'error'); return; }
  const before = store.get('config').servos;
  const cfg = await api.putConfig({ servos });
  store.set({ config: cfg });
  for (const c of cards) c.load(cfg);
  const windowChanged = ['pen', 'revolver'].some((k) => ['min_deg', 'max_deg', 'trim_deg', 'center_us', 'us_per_deg'].some((f) => before[k][f] !== cfg.servos[k][f]));
  toast(windowChanged ? 'Saved. The servo window changed: the board needs a new config.yaml.' : 'Saved to the config.', windowChanged ? 'warn' : 'ok');
  if (windowChanged) { boardBox.className = 'note warn'; boardBox.textContent = 'The servo window changed. Download the new config.yaml, upload it to the board and restart the board. Until then the board still clamps to its old window.'; }
  if (store.get('state')?.connection?.status === 'connected') checkBoard(true);
}
saveBtn.addEventListener('click', () => run(saveBtn, () => save(false)));
let saveTimer = null;
autosave = () => { clearTimeout(saveTimer); saveTimer = setTimeout(() => save(true).catch(reportError), 400); };
dlBtn.addEventListener('click', () => run(dlBtn, async () => { downloadBlob(await api.firmwareConfig(), 'config.yaml', 'text/yaml'); toast('config.yaml downloaded.', 'ok'); }));
async function checkBoard(quiet = false) {
  try {
    const r = await api.firmwareCheck({ quiet });
    issuesEl.replaceChildren(...r.issues.map((i) => h('li', { class: i.severity }, i.message)));
    const cfg = store.get('config');
    for (const k of ['pen', 'revolver']) mism[k] = r.ok === false && r.issues.some((i) => i.severity === 'error' && i.key.startsWith(`axes.${cfg.servos[k].axis.toLowerCase()}.`));
    issuesEl.hidden = !r.issues.length;
    boardBox.className = 'note ' + (r.ok == null ? 'info' : r.ok ? 'ok' : 'warn');
    boardBox.textContent = r.ok == null ? r.note : r.ok ? 'The board runs exactly this config (servo windows match).' : 'The board runs a different config than the host expects:';
  } catch { /* the error is already shown */ }
}
checkBtn.addEventListener('click', () => run(checkBtn, () => checkBoard(false)));

/* ---------- mount ---------- */
function paintAll() {
  const s = store.get('state'), cfg = store.get('config'), c = caps(s, store.get('job'));
  if (!cfg) return;
  for (const card of cards) {
    if (!card._cfg || (card._cfg !== cfg && !card.isDirty())) { card.load(cfg); card._cfg = cfg; }
    card.paint(cfg, c.servo || (busy ? 'A move is running.' : ''));
  }
  const sig = JSON.stringify(cfg.colors);
  if (sig !== colorSig) {
    colorSig = sig;
    colorBox.replaceChildren(...cfg.colors.map((col, i) => { const b = h('button', { class: 'btn color-btn', type: 'button' }, swatch(col.hex), h('span', { class: 'nm' }, `${i + 1} · ${col.name}`)); b.addEventListener('click', () => changeColor(i)); return b; }));
  }
  for (const b of colorBox.children) gate(b, c.servo || (busy ? 'A move is running.' : ''));
  stopBtn.hidden = !busy;
  dirtyChip.hidden = !cards.some((x) => x.isDirty());
  checkBtn.disabled = !c.connected;
}

function mountPage() {
  mountHeader(document.getElementById('top'));
  cards.push(servoCard('pen', 'Pen servo B', 'axis Z · lifts and lowers the pen'), servoCard('revolver', 'Revolver servo A', 'axis A · turns the colour drum'));
  const main = document.getElementById('servo-main');
  main.append(
    h('div', { class: 'sv-bar' }, h('a', { class: 'sv-back', href: '/' }, '← W-BOT'), h('h1', { style: { margin: 0, fontSize: '18px' } }, 'Servo calibration'), h('span', { class: 'grow' }),
      dirtyChip, saveBtn, checkBtn, dlBtn),
    boardBox, issuesEl, override.el,
    h('div', { class: 'sv-cards' }, ...cards.map((c) => c.el)),
    h('section', { class: 'sv-card' }, h('div', { class: 'sect-h' }, h('h2', null, 'Colour change'), h('span', { class: 'faint' }, 'pen up → revolver to the slot → pen down')),
      h('p', { class: 'muted', style: { fontSize: '14px' } }, 'Uses the angles typed above, saved or not. Pick a slow speed to watch it.'),
      speed.el, colorBox, h('div', { class: 'grid2' }, lowerAfter.el, pauseF.el), stopBtn, colorInfo));
  store.on(['state', 'config', 'job'], paintAll, { immediate: true });
  let wasConnected = false;
  store.on('state', () => { const c = store.get('state')?.connection?.status === 'connected'; if (c && !wasConnected) checkBoard(true); if (!c) { mism.pen = mism.revolver = false; } wasConnected = c; }, { immediate: true });
}

/* ---------- data ---------- */
async function refreshAll(first = false) {
  const q = { quiet: !first };
  const [st, cfg, ports] = await Promise.allSettled([api.state(q), api.config(q), api.ports({ quiet: true })]);
  if (cfg.status === 'fulfilled') { store.set({ config: cfg.value }); if (!store.get('transport')) store.set({ transport: cfg.value?.connection?.transport ?? 'sim' }); }
  if (ports.status === 'fulfilled' && Array.isArray(ports.value)) store.set({ ports: ports.value });
  void st;
}
window.addEventListener('unhandledrejection', (e) => { e.preventDefault(); reportError(e.reason); });
const textEntry = (t) => !!t && (t.tagName === 'TEXTAREA' || t.isContentEditable || (t.tagName === 'INPUT' && ['text', 'search', 'url', 'email', 'password', 'tel'].includes(t.type)));
window.addEventListener('keydown', (e) => {
  if (e.code !== 'Space' || textEntry(e.target) || e.target?.tagName === 'SELECT') return;
  e.preventDefault(); e.stopPropagation();
  if (!e.repeat) triggerEstop();
}, true);

initSliders();
persist('wbot-transport', 'transport');
persist('wbot-port', 'port');
mountPage();
refreshAll(true);
startWs({ onMessage: (msg) => { if (msg?.type === 'state') store.set({ state: msg.data }); else if (msg?.type === 'job') store.set({ job: msg.data }); }, onOpen: () => refreshAll(false) });
