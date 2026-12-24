// Clicks through the playback rules in a real browser. Usage: node e2e/playback.mjs [base url]
import { chromium } from 'playwright-core';
import { existsSync, readdirSync } from 'node:fs';
import assert from 'node:assert/strict';
const root = '/opt/pw-browsers/', exe = process.env.CHROME ?? (existsSync(root) ? readdirSync(root).filter(x => x.startsWith('chromium-')).flatMap(x => readdirSync(root + x).map(y => `${root}${x}/${y}/chrome`)).find(existsSync) : undefined);
const base = process.argv[2] ?? 'http://127.0.0.1:4173/', b = await chromium.launch({ executablePath: exe }), errs = [];
const open = async (w, h, u, o = {}) => { const c = await b.newContext({ viewport: { width: w, height: h }, ...o }), p = await c.newPage(); p.on('console', m => m.type() === 'error' && errs.push(m.text())); p.on('pageerror', e => errs.push(String(e)));
  await p.addInitScript(() => { const r = window.requestAnimationFrame.bind(window); window.__n = 0; window.requestAnimationFrame = f => { window.__n++; return r(f); }; }); await p.goto(base + u); await p.waitForSelector('.timeline'); return p; };
const time = p => p.$eval('.timeline input', e => Number(e.value)), mode = p => p.$eval('.play', e => e.dataset.mode), seek = (p, v) => p.$eval('.timeline input', (e, v) => { Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(e, v); e.dispatchEvent(new Event('input', { bubbles: true })); }, String(v));
const rate = async p => { const a = await p.evaluate(() => window.__n); await p.waitForTimeout(600); return (await p.evaluate(() => window.__n)) - a; };
const ok = (n, x) => { assert.ok(x, n); console.log('ok', n); };
let p = await open(1440, 900, '#/lab?s=den&t=200');
ok('no Restart button and no text on the playback button', (await p.$$eval('button', l => l.every(x => !/restart/i.test(x.textContent + x.ariaLabel)))) && (await p.$eval('.play', e => e.textContent)) === '');
ok('starts paused', (await p.getAttribute('.play', 'aria-label')) === 'Play simulation');
await p.click('.play'); await p.waitForTimeout(500); ok('play moves time', (await time(p)) > 200 && (await p.getAttribute('.play', 'aria-label')) === 'Pause simulation');
const one = await rate(p);
await p.click('.play'); const t1 = await time(p); await p.waitForTimeout(400); ok('pause keeps the time', (await time(p)) === t1);
await p.click('.play'); await p.waitForTimeout(400); ok('play resumes from the same place', (await time(p)) > t1 && (await time(p)) < t1 + 30); await p.click('.play');
await p.click('[aria-label="Back 15 simulated minutes"]'); const t2 = await time(p); await p.click('[aria-label="Forward 15 simulated minutes"]'); ok('skip buttons move 15 minutes', Math.abs((await time(p)) - t2 - 15) <= 1);
await seek(p, 1139); await p.click('.play'); await p.waitForTimeout(500); ok('stops at the end and offers replay', (await time(p)) === 1140 && (await p.getAttribute('.play', 'aria-label')) === 'Replay simulation');
ok('final state stays visible', (await p.$$eval('.story p', l => l.map(x => x.dataset.stage))).every(x => x === 'end'));
for (let i = 0; i < 3; i++) { await p.click('.play'); await p.waitForTimeout(250); const t = await time(p); ok(`replay ${i + 1} starts from zero and plays`, t >= 0 && t < 30 && (await mode(p)) === 'playing'); if (i < 2) { await seek(p, 1140); ok('scrubbing to the end completes', (await mode(p)) === 'done'); } }
const many = await rate(p); ok(`one animation loop after replays (${one} then ${many} frames)`, many < one * 1.5);
ok('replay keeps the choices', (await p.$eval('.controls select', e => e.value)) === 'den');
await seek(p, 1140); await seek(p, 700); ok('scrubbing back from the end pauses', (await mode(p)) === 'paused');
const near = async v => { await seek(p, v); await p.waitForTimeout(120); return p.evaluate(() => { const s = document.querySelector('.stamp').getBoundingClientRect(), i = document.querySelector('.timeline input'), r = document.querySelector('.timeline').getBoundingClientRect(), x = r.left + 8 + (i.value / i.max) * (r.width - 16); return { off: Math.abs(s.left + s.width / 2 - x), in: s.left >= r.left - 1 && s.right <= r.right + 1 }; }); };
for (const v of [0, 300, 570, 900, 1140]) { const z = await near(v); ok(`timestamp at ${v}: inside the track${v % 1140 ? ', centered on the thumb' : ''}`, z.in && (v % 1140 === 0 || z.off < 2)); }
await p.click('.play'); await p.selectOption('.controls select', 'atl'); await p.waitForTimeout(700); ok('a new scenario resets time and pauses', (await mode(p)) === 'paused' && (await time(p)) === 150);
await p.focus('.timeline input'); await p.keyboard.press('Space'); ok('space plays from the timeline', (await mode(p)) === 'playing'); await p.keyboard.press('Space');
await p.goto(base + '#/lab?v=recovery'); await p.waitForSelector('.info button'); const i = p.locator('.info button').first();
await i.hover(); ok('information opens on hover', await p.isVisible('[role=tooltip]')); await p.mouse.move(5, 5); await p.waitForTimeout(100); ok('and closes on leave', !(await p.isVisible('[role=tooltip]')));
await i.click(); await p.keyboard.press('Escape'); ok('Escape closes it', !(await p.isVisible('[role=tooltip]')));
await p.locator('.marks button').last().focus(); for (let k = 0; k < 12 && !(await p.isVisible('[role=tooltip]')); k++) await p.keyboard.press('Tab'); ok('opens on keyboard focus', await p.isVisible('[role=tooltip]'));
const m = await open(390, 844, '#/lab?v=recovery', { hasTouch: true, isMobile: true }); await m.waitForSelector('.info button');
for (const el of await m.$$('.info button')) { await el.scrollIntoViewIfNeeded(); await el.tap(); const r = await m.$eval('[role=tooltip]', e => { const b = e.getBoundingClientRect(); return b.left >= 0 && b.right <= innerWidth; }); assert.ok(r); await m.touchscreen.tap(8, 500); } ok('touch opens every tooltip inside the screen', true);
p = await open(1440, 900, '#/queueing'); await seek(p, 480); ok('queueing lab also offers replay', (await mode(p)) === 'done'); await p.click('.play'); await p.waitForTimeout(200); ok('and replays', (await time(p)) < 40);
assert.deepEqual(errs, []); console.log('no browser errors'); await b.close();
