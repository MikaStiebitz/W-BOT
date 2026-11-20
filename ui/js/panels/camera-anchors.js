// Reiter "Kamera": Motoren (Anker) im Bild finden oder setzen, ihre echte Lage messen und in die Konfiguration übernehmen.
import { h, fmt } from '../util.js';
import { icon } from '../icons.js';
import { store } from '../store.js';
import { api } from '../api.js';
import { run, toast, confirmDialog, gate } from '../ui.js';
import { toImage } from '../camera.js';

const LABELS = ['Motor links: Mitte der Riemenscheibe', 'Motor rechts: Mitte der Riemenscheibe'];
const xy = (v) => `${fmt(v[0], 1)} | ${fmt(v[1], 1)}`;

export function mountAnchors(root, sect, p, view) {
  let result = null, editing = false;
  const findBtn = h('button', { class: 'btn primary', type: 'button' }, icon('target'), 'Motoren suchen');
  const handBtn = h('button', { class: 'btn', type: 'button' }, 'Von Hand setzen');
  const measBtn = h('button', { class: 'btn primary', type: 'button', hidden: true }, 'Messen');
  const cancelBtn = h('button', { class: 'btn', type: 'button', hidden: true }, 'Abbrechen');
  const applyBtn = h('button', { class: 'btn', type: 'button', hidden: true }, icon('save'), 'In Konfiguration übernehmen');
  const hint = h('div', { class: 'note', hidden: true }, 'Die zwei Punkte im Livebild auf die Mitten der Riemenscheiben ziehen (beim Ziehen erscheint eine Lupe), dann „Messen“.');
  const out = h('div', { class: 'stack' });

  function startEdit(points) {
    editing = true; result = null;
    view.edit(points, { labels: LABELS, max: 2 });
    paint();
  }
  function stopEdit() { editing = false; view.edit(null); paint(); }

  findBtn.addEventListener('click', () => run(findBtn, async () => {
    try { const r = await api.cameraMotors(); startEdit(r.image_points); }
    catch { startEdit(configPoints()); }       // Meldung kam als Toast, weiter von Hand
  }));
  handBtn.addEventListener('click', () => startEdit(configPoints()));
  cancelBtn.addEventListener('click', stopEdit);
  measBtn.addEventListener('click', () => run(measBtn, async () => {
    const pts = view.editPoints();
    if (!pts || pts.length < 2) { toast('Bitte beide Punkte setzen.', 'error'); return; }
    const [a, b] = pts[0][0] <= pts[1][0] ? pts : [pts[1], pts[0]];
    result = await api.cameraAnchors({ left: a, right: b });
    result.points = [a, b];
    paint();
  }));
  applyBtn.addEventListener('click', () => run(applyBtn, async () => {
    const r = result;
    const ok = await confirmDialog({ title: 'Anker übernehmen?', text: `Anker links ${xy(r.config_left)} → ${xy(r.anchor_left)} mm, rechts ${xy(r.config_right)} → ${xy(r.anchor_right)} mm. Alle Zeichnungen werden danach mit dieser Lage vorverzerrt. Die Firmware bleibt unverändert. Danach den erlaubten Zeichenbereich (Einstellungen) prüfen und mit Messkreuzen fein kalibrieren.`, ok: 'Übernehmen' });
    if (!ok) return;
    const res = await api.cameraAnchors({ left: r.points[0], right: r.points[1], apply: true });
    if (res.config) store.set({ config: res.config });
    toast('Anker übernommen und gespeichert.', 'ok');
    result = { ...res, points: r.points, applied: true };
    stopEdit();
  }));

  function configPoints() {
    const cam = store.get('camera'), g = cam?.geometry, geo = store.get('config')?.geometry;
    const z = cam?.settings?.anchor_z_mm ?? 41, [w, hh] = cam?.source?.size ?? [1920, 1080];
    const fallback = [[w * 0.3, hh * 0.15], [w * 0.7, hh * 0.15]];
    if (!g || !geo) return fallback;
    return [geo.anchor_left, geo.anchor_right].map((a, i) => {
      const q = toImage(g, a[0], a[1], z);
      return q && q[0] >= 0 && q[0] <= w && q[1] >= 0 && q[1] <= hh ? q : fallback[i];
    });
  }

  function paint() {
    const cam = store.get('camera');
    const why = !cam?.source ? 'Erst eine Kamera wählen.' : !cam?.calibrated ? 'Erst die Tafel einmessen (Abschnitt 3).' : '';
    gate(findBtn, why); gate(handBtn, why);
    findBtn.hidden = handBtn.hidden = editing;
    measBtn.hidden = cancelBtn.hidden = hint.hidden = !editing;
    out.replaceChildren();
    const r = result;
    applyBtn.hidden = !r || r.applied;
    if (!r) return;
    const cell = (v, l) => h('div', { class: 'stat' }, h('b', null, v), h('span', null, l));
    out.append(h('div', { class: 'stats' },
      cell(xy(r.anchor_left), `Anker links (Konfig ${xy(r.config_left)})`),
      cell(xy(r.anchor_right), `Anker rechts (Konfig ${xy(r.config_right)})`),
      cell(`${fmt(r.distance_mm, 1)} mm`, `Abstand der Anker (Konfig ${fmt(r.config_distance_mm, 1)})`),
      cell(`± ${fmt(r.uncertainty_mm, 1)} mm`, 'Messgenauigkeit, grob')));
    out.append(h('p', { class: 'muted', style: { fontSize: '14px' } }, `Abweichung zur Konfiguration: links ${fmt(r.deviation_mm[0], 1)} mm, rechts ${fmt(r.deviation_mm[1], 1)} mm.`));
    for (const w of r.warnings ?? []) out.append(h('div', { class: 'note warn' }, w));
    if (r.applied) out.append(h('div', { class: 'note ok' }, 'Übernommen. Zum Feinschliff danach die automatische Kalibrierung mit Messkreuzen laufen lassen.'));
  }

  root.append(sect('4 Motoren (Anker) messen',
    p('Wo die Riemenscheiben wirklich sitzen, bestimmt die Genauigkeit am stärksten. Die Kamera misst ihre Lage relativ zur Tafel (mit Korrektur für den Abstand vor der Tafel). Dafür müssen beide Motoren im Bild sein. Das ist eine grobe Messung auf wenige Millimeter, die Feinkalibrierung mit Messkreuzen baut darauf auf.'),
    h('div', { class: 'grid2' }, findBtn, handBtn), hint, h('div', { class: 'grid2' }, measBtn, cancelBtn), out, applyBtn));
  store.on('camera', paint, { immediate: true });
}
