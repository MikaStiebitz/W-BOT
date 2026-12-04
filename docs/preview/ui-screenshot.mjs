// Screenshot of the web UI while the simulator draws elements.json in three colours.
// Needs a running server (see README.md):  node ui-screenshot.mjs [http://127.0.0.1:8011] [progress 0..1]
// The simulator runs 10 times faster than real time (SPEED=...): in real time the board view, which keeps the
// last 40 000 trace segments, would already have dropped the first strokes. The time estimate in the picture
// is shorter by the same factor. VIEW=1280x720 and OUT=file.png give other sizes, e.g. a 16:9 one for a profile page.
import { chromium } from 'playwright';
import { readFile } from 'node:fs/promises';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const [base = 'http://127.0.0.1:8011', stopAt = '0.72'] = process.argv.slice(2);
const elements = JSON.parse(await readFile(join(HERE, 'elements.json'), 'utf8'));
const post = (path, body) => fetch(base + path, { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) });

// A fresh simulator whose gondola hangs where the software believes it is.
await post('/api/disconnect', {});
await post('/api/connect', { transport: 'sim', sim: { speed: +(process.env.SPEED || 10), perturb: {}, physical_start: [750, 500] } });
await post('/api/reference', { x: 750, y: 500 });

const [width, height] = (process.env.VIEW || '1440x900').split('x').map(Number);
const browser = await chromium.launch();
const ctx = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: 2, colorScheme: 'dark' });
await ctx.addInitScript((els) => {
  localStorage.setItem('wbot-theme', 'dark');
  localStorage.setItem('wbot-elements', JSON.stringify(els));
}, elements);
const page = await ctx.newPage();
await page.goto(base + '/');
await page.waitForTimeout(3000);                      // preview of the elements
const job = async () => (await fetch(base + '/api/job')).json().catch(() => null);
const before = (await job())?.id;
await page.getByRole('button', { name: 'Draw', exact: true }).last().click();
for (;;) {
  const j = await job();
  if (j && j.id !== before && (j.progress >= +stopAt || j.state !== 'running')) break;
  await page.waitForTimeout(250);
}
for (let i = 0; i < 40; i++) {                        // catch it moving, not in the pause of a pen change
  const s = await (await fetch(base + '/api/state')).json().catch(() => null);
  if (s?.machine?.state === 'run') break;
  await page.waitForTimeout(100);
}
const out = process.env.OUT || join(HERE, '..', 'img', 'ui-simulator.png');
await page.screenshot({ path: out });
console.log(out);
await browser.close();
