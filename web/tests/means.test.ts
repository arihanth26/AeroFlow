import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { changed, comparePlans, strategy } from '../src/means.ts';
const J = (f: string) => JSON.parse(readFileSync(new URL(`../public/data/${f}.json`, import.meta.url), 'utf8'));
test('plan comparisons follow the numbers', () => { const s = J('scenarios/atl').policies, t = comparePlans('the optimized plan', s.milp_historical.kpis, 'the original schedule', s.original_fcfs.kpis).join(' '); assert.match(t, /cuts additional delay by 55%/); assert.match(t, /shortens the longest queue by 70%/); assert.match(t, /cancels 157 flights/); assert.match(t, /costs 11% less/);
  const d = J('scenarios/den').policies; assert.match(comparePlans('the optimized plan', d.milp_historical.kpis, 'the original schedule', d.original_fcfs.kpis).join(' '), /costs 19% more/); });
test('trade-off changes describe the direction correctly', () => { const P = J('pareto').points; for (const p of P) for (const q of P) { const t = changed(p, q, p.airborne_wait_min, q.airborne_wait_min).join(' '), dc = p.cancelled - q.cancelled; if (p.cancel_price !== q.cancel_price) { if (dc < 0) assert.match(t, /protects/); if (dc > 0) assert.match(t, /leads to/); } assert.ok(!/NaN|undefined/.test(t)); } });
test('strategy readings are complete for both experiments', () => { const r = J('results'); for (const P of [r.recovery.policies, r.replay.policies]) for (const k of Object.keys(P)) { const t = strategy(P, k).join(' '); assert.ok(t.length > 40 && !/NaN|undefined|Infinity/.test(t), k + t); } assert.match(strategy(r.replay.policies, 'opt_gnn').join(' '), /costs 16% less than the simple landing rule/); assert.match(strategy(r.replay.policies, 'arrivals_first').join(' '), /no flight is cancelled/); });
