import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { peakAt, recoveredAt, stage } from '../src/story.ts';
const END = 1140, load = (s: string) => JSON.parse(readFileSync(new URL(`../public/data/scenarios/${s}.json`, import.meta.url), 'utf8'));
test('the story never announces a recovery before the queue has recovered', () => {
  for (const s of ['atl', 'ord', 'dfw', 'den']) { const sc = load(s);
    for (const [k, r] of Object.entries<any>(sc.policies)) { if (k === 'no_disruption') continue; const rec = recoveredAt(sc, r, END);
      if (rec.t !== null && !rec.never) assert.equal(rec.t - sc.disruption[0], r.kpis.recovery_min, `${s} ${k} matches the published recovery time`);
      for (let t = 0; t < END; t += 5) { const st = stage(sc, r, t, END).stage; if (st === 'recovered') assert.ok(rec.t !== null && t >= rec.t); if (t < sc.disruption[0]) assert.equal(st, 'normal'); }
      assert.equal(stage(sc, r, END, END).stage, 'end'); assert.ok(peakAt(r, END).n <= r.kpis.peak_queue); } } });
