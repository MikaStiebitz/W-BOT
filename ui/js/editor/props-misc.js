// Property panels for symbols, traced images and test patterns.
import { h, debounce, lsSet } from '../util.js';
import { store } from '../store.js';
import { api as server } from '../api.js';
import { numField, selectField, toggle, slider, segmented } from '../widgets.js';
import * as M from './model.js';
import { sliderRow, penRow } from './props.js';
import { openSymbols } from './bridge.js';
import { catalogOf } from './library.js';

export function symbolPanel(api) {
  const size = sliderRow({ label: 'Size', min: 8, max: 600, step: 1, unit: 'mm', get: () => api.get().size, set: (v, k) => api.set({ size: v }, k), key: 'size' });
  const err = h('div', { class: 'note danger', role: 'status', hidden: true });
  const change = h('button', { class: 'btn sm', type: 'button', onClick: () => openSymbols(api.id) }, 'Change symbol …');
  return { el: h('div', { class: 'stack' }, change, err, size.el),
    sync(e) { size.sync(e.size); const m = M.info(e.id)?.error; err.hidden = !m; err.textContent = m ?? ''; } };
}

export const TRACE_DEFAULT = { mode: 'auto', detail: 50, invert: false, colors: false, ncolors: 3, shade: false };

/** Options for /api/import from an element's trace settings (colors = multicolour on/off, ncolors = how many pens). */
export function traceRequest(o, pen) {
  return { mode: o.mode, detail: o.detail, invert: o.invert, use_pen_colors: !!o.colors, colors: o.colors ? (o.ncolors ?? 3) : 0, shade: o.shade, pen: pen ?? 0,
    crop: o.crop?.length === 4 ? o.crop : undefined };
}

const HANDLES = ['nw', 'n', 'ne', 'e', 'se', 's', 'sw', 'w'];
const MIN_CROP = 0.05;

/** The image with a draggable crop rectangle. rect = [x0, y0, x1, y1] as fractions; onChange(null) = whole image. */
function cropper(api, onChange) {
  const img = h('img', { class: 'crop-img', alt: '', draggable: 'false' });
  const box = h('div', { class: 'crop-box' }, ...HANDLES.map((p) => h('i', { 'data-p': p })));
  const stage = h('div', { class: 'crop-stage' }, img, box);
  let rect = [0, 0, 1, 1], url = null, fileRef = null, drag = null;
  const full = () => rect[0] <= 0 && rect[1] <= 0 && rect[2] >= 1 && rect[3] >= 1;
  const clamp = (v) => Math.min(1, Math.max(0, v));
  const reset = h('button', { class: 'btn sm ghost', type: 'button', onClick: () => { rect = [0, 0, 1, 1]; paint(); onChange(null); } }, 'Whole image');
  function paint() {
    box.style.left = rect[0] * 100 + '%'; box.style.top = rect[1] * 100 + '%';
    box.style.width = (rect[2] - rect[0]) * 100 + '%'; box.style.height = (rect[3] - rect[1]) * 100 + '%';
    reset.hidden = full();
  }
  stage.addEventListener('pointerdown', (ev) => {
    if (ev.button) return;
    const r = stage.getBoundingClientRect(), p = ev.target.dataset?.p;
    const fx = clamp((ev.clientX - r.left) / r.width), fy = clamp((ev.clientY - r.top) / r.height);
    drag = { mode: p ?? (box.contains(ev.target) && !full() ? 'move' : 'new'), r, fx, fy, start: [...rect] };
    stage.setPointerCapture(ev.pointerId); ev.preventDefault();
  });
  stage.addEventListener('pointermove', (ev) => {
    if (!drag) return;
    const { mode, r, fx, fy, start } = drag, x = clamp((ev.clientX - r.left) / r.width), y = clamp((ev.clientY - r.top) / r.height);
    let [x0, y0, x1, y1] = start;
    if (mode === 'new') { x0 = Math.min(fx, x); x1 = Math.max(fx, x); y0 = Math.min(fy, y); y1 = Math.max(fy, y); }
    else if (mode === 'move') {
      const dx = Math.min(Math.max(x - fx, -x0), 1 - x1), dy = Math.min(Math.max(y - fy, -y0), 1 - y1);
      x0 += dx; x1 += dx; y0 += dy; y1 += dy;
    } else {
      if (mode.includes('w')) x0 = Math.min(x, x1 - MIN_CROP);
      if (mode.includes('e')) x1 = Math.max(x, x0 + MIN_CROP);
      if (mode.includes('n')) y0 = Math.min(y, y1 - MIN_CROP);
      if (mode.includes('s')) y1 = Math.max(y, y0 + MIN_CROP);
    }
    rect = [x0, y0, x1, y1]; paint();
  });
  const end = () => {
    if (!drag) return;
    const was = drag; drag = null;
    if (was.mode === 'new' && (rect[2] - rect[0] < MIN_CROP || rect[3] - rect[1] < MIN_CROP)) rect = was.start;      // a click, not a rectangle
    paint();
    if (rect.some((v, i) => Math.abs(v - was.start[i]) > 1e-4)) onChange(full() ? null : rect.map((v) => Math.round(v * 10000) / 10000));
  };
  stage.addEventListener('pointerup', end); stage.addEventListener('pointercancel', end);
  return { el: h('div', { class: 'stack crop' }, h('span', { class: 'field-label' }, 'Crop'),
    h('div', { class: 'crop-wrap' }, stage), h('div', { class: 'row-s' }, h('span', { class: 'muted', style: { fontSize: '13px' } }, 'Drag on the image to keep only that part.'), reset)),
  sync(e) {
    const f = M.fileOf(api.id);
    if (f !== fileRef) { fileRef = f; if (url) URL.revokeObjectURL(url); url = f ? URL.createObjectURL(f) : null; if (url) img.src = url; else img.removeAttribute('src'); }
    if (!drag) { const c = e.trace?.crop; rect = c?.length === 4 ? [...c] : [0, 0, 1, 1]; paint(); }
  } };
}

/** Traces an image file with the element's options and stores the result in the element. */
export async function trace(id) {
  const el = M.getEl(id), file = M.fileOf(id);
  if (!el || !file) return;
  const o = { ...TRACE_DEFAULT, ...(el.trace ?? {}) };
  try {
    const r = await server.importFile(file, traceRequest(o, el.color));
    const stale = o.crop && !r.info?.crop;                // an old server ignores the crop
    if (M.getEl(id)) M.update(id, { drawing: r.drawing, info: r.info ?? null,
      warnings: [...(r.warnings ?? []), ...(stale ? ['The crop was not applied: the W-BOT server is still running old code. Restart it (stop and run it again), then reload the page.'] : [])] });
  } catch { /* api.js already showed the notice */ }
}

export function imagePanel(api) {
  const el0 = api.get();
  const hasFile = () => !!M.fileOf(api.id) && !/svg/i.test(api.get()?.name ?? '');
  const opt = () => ({ ...TRACE_DEFAULT, ...(api.get()?.trace ?? {}) });
  const setOpt = (patch) => { const t = { ...opt(), ...patch }; const { crop, ...keep } = t; lsSet('wbot-trace', keep); api.set({ trace: t }); retrace(); };
  const crop = cropper(api, (c) => setOpt({ crop: c }));
  const retrace = debounce(() => trace(api.id), 350);
  const ALL_MODES = [
    { value: 'auto', label: 'Auto', title: 'Picks the best style for the image' },
    { value: 'photo', label: 'Photo', title: 'Outlines and inner lines of objects (photos, renders)' },
    { value: 'lines', label: 'Lines', title: 'Centre lines of thin strokes (line art, handwriting)' },
    { value: 'outline', label: 'Outline', title: 'Edges of dark areas (logos, silhouettes)' },
    { value: 'fill', label: 'Fill', title: 'Hatching with the pen width (solid areas, slow)' }];
  const mode = segmented({ label: 'Drawing style', fill: true, value: opt().mode, options: ALL_MODES, onChange: (v) => setOpt({ mode: v }) });
  let canPhoto = true;
  catalogOf().then((c) => { if (c?.trace_modes) { canPhoto = c.trace_modes.includes('photo'); mode.buttons.forEach((b) => { if (!c.trace_modes.includes(b.dataset.v)) b.hidden = true; }); } });
  const detail = sliderRow({ label: 'Detail', min: 0, max: 100, step: 5, get: () => opt().detail, set: (v) => setOpt({ detail: v }), key: 'detail' });
  const shade = toggle({ label: 'Shade dark areas', checked: opt().shade, onChange: (v) => setOpt({ shade: v }) });
  const multi = segmented({ label: 'Colours', fill: true, value: opt().colors ? 'multi' : 'single',
    options: [{ value: 'single', label: 'One pen', title: 'Everything with the pen you pick' },
      { value: 'multi', label: 'Multicolour', title: 'Splits the image into the colours of the pens in the revolver' }],
    onChange: (v) => setOpt({ colors: v === 'multi' }) });
  const nPens = () => Math.max(1, (store.get('config')?.colors ?? []).length);
  const count = segmented({ label: 'Number of colours', fill: true, value: opt().ncolors,
    options: [1, 2, 3].map((n) => ({ value: n, label: n === 1 ? '1 colour' : `${n} colours`, title: `Uses the ${n === 1 ? 'pen' : n + ' pens'} that fit the image best` })),
    onChange: (v) => setOpt({ ncolors: v }) });
  const pen = penRow(() => api.get()?.color ?? 0, (i) => { api.set({ color: i }); retrace(); });
  const penLine = h('div', { class: 'row-s' }, h('span', { class: 'field-label', style: { flex: 'none', width: '64px' } }, 'Pen'), pen.el);
  const used = h('div', { class: 'muted', style: { fontSize: '13px' } });
  const invert = toggle({ label: 'Invert (light on dark)', checked: opt().invert, onChange: (v) => setOpt({ invert: v }) });
  const size = sliderRow({ label: 'Size', min: 20, max: 1400, step: 5, unit: 'mm', get: () => api.get().size, set: (v, k) => api.set({ size: v }, k), key: 'size' });
  const opts = h('div', { class: 'stack' }, crop.el, mode.el, detail.el, multi.el, count.el, penLine, used, shade.el, invert.el);
  const note = h('div', { class: 'muted file-meta' });
  return { el: h('div', { class: 'stack' }, note, size.el, opts),
    sync(e) {
      size.sync(e.size); opts.hidden = !hasFile(); if (!opts.hidden) crop.sync(e);
      const o = opt(); mode.set(o.mode); detail.sync(o.detail); shade.el.hidden = !canPhoto || !(o.mode === 'photo' || (o.mode === 'auto' && e.info?.mode === 'photo'));
      invert.el.hidden = !shade.el.hidden; shade.set(o.shade); invert.set(o.invert);
      multi.set(o.colors ? 'multi' : 'single'); count.set(o.ncolors); count.el.hidden = !o.colors; penLine.hidden = !!o.colors; pen.sync();
      count.buttons.forEach((b, i) => { b.hidden = i + 1 > nPens(); });
      const names = (store.get('config')?.colors ?? []);
      used.hidden = !o.colors || !e.info?.pens;
      used.textContent = 'Pens used: ' + (e.info?.pens ?? []).map((i) => names[i]?.name ?? `Pen ${i + 1}`).join(', ');
      note.textContent = e.info ? `${e.name ?? 'Image'} · ${e.info.pixels?.join(' × ')} px · ${e.info.mode}` : (e.name ?? 'Image');
    } };
}

export function patternPanel(api) {
  const pat = () => store.get('patterns').find((p) => p.id === api.get()?.pattern);
  const size = sliderRow({ label: 'Size', min: 20, max: 1400, step: 5, unit: 'mm', get: () => api.get().size, set: (v, k) => api.set({ size: v }, k), key: 'size' });
  const box = h('div', { class: 'stack' });
  let shown = null;
  function paint() {
    const p = pat();
    box.replaceChildren();
    if (!p) return;
    const vals = { ...Object.fromEntries(p.params.map((q) => [q.id, q.default])), ...(api.get().params ?? {}) };
    const setV = (id, v) => { vals[id] = v; api.set({ params: { ...vals } }, 'p' + id); };
    box.append(h('p', { class: 'muted', style: { fontSize: '13.5px' } }, p.description));
    for (const q of p.params) {
      if (q.kind === 'bool') box.append(toggle({ label: q.label, checked: !!vals[q.id], onChange: (v) => setV(q.id, v) }).el);
      else if (q.kind === 'choice') box.append(selectField({ label: q.label, options: (q.choices ?? []).map((c) => (typeof c === 'object' ? [c.value, c.label ?? c.value] : [c, c])), value: String(vals[q.id]), onChange: (v) => setV(q.id, v) }).el);
      else {
        const isInt = q.kind === 'int';
        const num = numField({ label: q.label, unit: q.unit, min: q.min, max: q.max, step: isInt ? 1 : 'any', value: vals[q.id], onChange: (v) => { if (v != null) setV(q.id, isInt ? Math.round(v) : v); } });
        box.append(num.el);
      }
    }
  }
  return { el: h('div', { class: 'stack' }, size.el, box),
    sync(e) { size.sync(e.size); if (shown !== e.pattern) { shown = e.pattern; paint(); } } };
}
export { slider };
