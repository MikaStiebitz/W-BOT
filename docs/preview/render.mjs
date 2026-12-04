// Renders the revolver animation from scene.html with headless Chromium and ffmpeg.
//
//   node render.mjs hero     -> ../img/hero.gif            (800 x 500, with the step captions)
//   node render.mjs sprite   -> out/revolver-sprite.jpg    (12 x 9 frames of 480 x 270, no captions)
//   node render.mjs frame 2.4 [query]  -> out/frame.png    (one frame at t = 2.4 s, to check a change)
import { chromium } from 'playwright';
import { createServer } from 'node:http';
import { readFile, mkdir, rm } from 'node:fs/promises';
import { execFileSync } from 'node:child_process';
import { dirname, join, extname, normalize } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = join(HERE, '..', '..');
const OUT = join(HERE, 'out');
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json' };
const JOBS = {
  hero: { fps: 50 / 3, query: 'w=800&h=500', w: 800, h: 500 },
  sprite: { fps: 10, query: 'w=480&h=270&overlay=0&tx=-2&ty=18&dist=435', w: 480, h: 270, cols: 12 },
};

// scene.html loads three.js and the mesh export by relative URL, so the repository is served over HTTP.
const server = createServer(async (req, res) => {
  const path = normalize(decodeURIComponent(new URL(req.url, 'http://x').pathname));
  try {
    const body = await readFile(join(ROOT, path));
    res.writeHead(200, { 'content-type': TYPES[extname(path)] ?? 'application/octet-stream' }).end(body);
  } catch { res.writeHead(404).end(); }
});
await new Promise((ok) => server.listen(0, '127.0.0.1', ok));
const base = `http://127.0.0.1:${server.address().port}/docs/preview/scene.html`;

const [mode = 'hero', ...rest] = process.argv.slice(2);
const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
async function open(query, w, h) {
  const page = await browser.newPage({ viewport: { width: w, height: h }, deviceScaleFactor: 1 });
  page.on('pageerror', (e) => console.error('page error:', e.message));
  await page.goto(`${base}?ss=2&${query}`);
  await page.waitForFunction('window.READY === true', null, { timeout: 120000 });
  return page;
}
await mkdir(OUT, { recursive: true });

if (mode === 'frame') {
  const q = new URLSearchParams(rest[1] ?? JOBS.hero.query);
  const page = await open(q.toString(), +(q.get('w') ?? 800), +(q.get('h') ?? 500));
  await page.evaluate((t) => window.setTime(t), +(rest[0] ?? 0));
  await page.screenshot({ path: join(OUT, 'frame.png') });
  console.log('out/frame.png');
} else {
  const job = JOBS[mode];
  if (!job) throw new Error(`unknown mode ${mode}`);
  const frames = join(OUT, mode);
  await rm(frames, { recursive: true, force: true }); await mkdir(frames, { recursive: true });
  const page = await open(job.query, job.w, job.h);
  const n = Math.round((await page.evaluate('window.DURATION')) * job.fps);   // one seamless loop
  for (let i = 0; i < n; i++) {
    await page.evaluate((t) => window.setTime(t), i / job.fps);
    await page.screenshot({ path: join(frames, `f${String(i).padStart(4, '0')}.png`) });
  }
  const input = ['-y', '-loglevel', 'error', '-framerate', String(job.fps), '-i', join(frames, 'f%04d.png')];
  if (mode === 'hero') {
    const gif = join(ROOT, 'docs', 'img', 'hero.gif');
    execFileSync('ffmpeg', [...input, '-vf', 'split[a][b];[a]palettegen=max_colors=256:stats_mode=full[p];[b][p]paletteuse=dither=sierra2_4a:diff_mode=rectangle', '-loop', '0', gif]);
    console.log(`${n} frames -> docs/img/hero.gif`);
  } else {
    const rows = Math.ceil(n / job.cols);
    execFileSync('ffmpeg', [...input, '-vf', `tile=${job.cols}x${rows}`, '-frames:v', '1', '-q:v', '7', '-pix_fmt', 'yuvj420p', join(OUT, 'revolver-sprite.jpg')]);
    console.log(`${n} frames -> out/revolver-sprite.jpg (cols ${job.cols}, rows ${rows}, fps ${job.fps})`);
  }
}
await browser.close();
server.close();
