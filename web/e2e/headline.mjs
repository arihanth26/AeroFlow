// Checks the information icons on the home page: same layout with and without them, tooltips inside the screen, keyboard and touch. Usage: node e2e/headline.mjs [base url] [folder for screenshots]
import { chromium } from 'playwright-core';
import { existsSync, readdirSync } from 'node:fs';
import assert from 'node:assert/strict';
const root = '/opt/pw-browsers/', exe = process.env.CHROME ?? (existsSync(root) ? readdirSync(root).filter(x => x.startsWith('chromium-')).flatMap(x => readdirSync(root + x).map(y => `${root}${x}/${y}/chrome`)).find(existsSync) : undefined);
const base = process.argv[2] ?? 'http://127.0.0.1:4173/', dir = process.argv[3], b = await chromium.launch({ executablePath: exe }), ok = (n, x) => { assert.ok(x, n); console.log('ok', n); };
const TIP = '[role=tooltip]', words = s => s.trim().split(/\s+/).length;
for (const [w, h, touch] of [[1440, 900], [1280, 800], [768, 1024, true], [390, 844, true], [320, 640, true]]) {
  const c = await b.newContext({ viewport: { width: w, height: h }, hasTouch: !!touch, isMobile: !!touch }), p = await c.newPage(), errs = []; p.on('pageerror', e => errs.push(String(e))); p.on('console', m => m.type() === 'error' && errs.push(m.text()));
  await p.goto(base); await p.waitForSelector('.scale.big .info button'); await p.waitForTimeout(500);
  const I = p.locator('.scale.big .info button'); assert.equal(await I.count(), 4); assert.deepEqual(await p.$$eval('.scale.big dd', l => l.map(x => x.textContent)), ['222', '13.8%', '83%', '$680K']);
  const box = () => p.$$eval('.scale.big, .scale.big > div, .scale.big dd', l => l.map(e => { const r = e.getBoundingClientRect(); return [r.x, r.y + scrollY, r.width, r.height].map(Math.round); }));
  const with_ = await box(); await p.addStyleTag({ content: '.scale.big .info{display:none!important}' }); const without = await box(); await p.evaluate(() => document.head.lastElementChild.remove());
  ok(`${w} px: the icons do not move the numbers`, JSON.stringify(with_) === JSON.stringify(without) || (console.log(with_, without), false));
  for (let k = 0; k < await p.locator('main .info button').count(); k++) { const e = p.locator('main .info button').nth(k); if (!(await e.isVisible())) continue; await e.evaluate(x => x.scrollIntoView({ block: 'center' })); await p.waitForTimeout(40); touch ? await e.tap() : await e.click(); await p.waitForSelector(TIP);
    const r = await p.$eval(TIP, e => { const t = e.getBoundingClientRect(), i = e.parentElement.querySelector('button').getBoundingClientRect(); return { in: t.left >= 0 && t.right <= innerWidth && t.top >= 0 && t.bottom <= innerHeight, clear: t.bottom <= i.top + 8 || t.top >= i.bottom - 8, text: e.textContent, body: e.textContent.slice(e.querySelector('b').textContent.length), by: e.parentElement.querySelector('button').getAttribute('aria-describedby') === e.id }; });
    assert.ok(r.in && r.clear && r.by && words(r.body) <= 45 && !/undefined|NaN|\u2014/.test(r.text), `${w}: ${JSON.stringify(r)} ${words(r.body)} words`); if (dir && w !== 768 && w !== 1280 && r.text.match(/Historical disr|Lower modeled|win rate|time benefit|Three|One sim/)) await p.screenshot({ path: `${dir}/tip-${w}-${k}.png` });
    if (w === 1440) console.log(`   ${words(r.body)} words: ${r.text}`); if (k % 2 && !touch) await p.keyboard.press('Escape'); else touch ? await p.touchscreen.tap(4, h - 4) : await p.mouse.click(4, h - 60); await p.waitForTimeout(40); assert.equal(await p.locator(TIP).count(), 0, 'closes'); }
  ok(`${w} px: every tooltip opens, stays on screen and closes`, true);
  if (!touch) { await p.mouse.move(4, 4); await I.first().evaluate(x => x.scrollIntoView({ block: 'center' })); await I.first().hover(); ok('opens on hover', await p.isVisible(TIP)); await p.mouse.move(4, 4); await p.waitForTimeout(60); await p.locator('.scale.big').evaluate(e => { e.tabIndex = -1; e.focus(); }); for (let k = 0; k < 4; k++) { await p.keyboard.press('Tab'); assert.ok(await p.isVisible(TIP), 'focus'); } ok('opens on keyboard focus, in order', /Passenger time benefit/.test(await p.textContent(TIP))); }
  assert.ok(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth)); assert.deepEqual(errs, []); await c.close(); }
await b.close();
