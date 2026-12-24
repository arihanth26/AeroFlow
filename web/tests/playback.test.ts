import test from 'node:test';
import assert from 'node:assert/strict';
import { buttonFor, clampLabel, reduce, type Act, type Play } from '../src/playback.ts';
import { TERMS } from '../src/glossary.ts';
const run = (s: Play, ...a: Act[]) => a.reduce(reduce, s), zero: Play = { t: 0, end: 100, mode: 'ready' };

test('play, pause and resume keep the time', () => {
  const a = run(zero, { do: 'toggle' }, { do: 'tick', by: 30 }); assert.deepEqual([a.t, a.mode], [30, 'playing']);
  const b = run(a, { do: 'toggle' }, { do: 'tick', by: 9 }); assert.deepEqual([b.t, b.mode, buttonFor(b.mode)], [30, 'paused', 'Play simulation']);
  const c = run(b, { do: 'toggle' }, { do: 'tick', by: 5 }); assert.deepEqual([c.t, buttonFor(c.mode)], [35, 'Pause simulation']);
});
test('it stops at the end, offers replay, and replay starts from zero at once', () => {
  const a = run(zero, { do: 'toggle' }, { do: 'tick', by: 500 }, { do: 'tick', by: 5 }); assert.deepEqual([a.t, a.mode, buttonFor(a.mode)], [100, 'done', 'Replay simulation']);
  for (let i = 0, s = a; i < 3; i++) { s = run(s, { do: 'toggle' }); assert.deepEqual([s.t, s.mode], [0, 'playing']); s = run(s, { do: 'tick', by: 100 }); assert.equal(s.mode, 'done'); }
});
test('scrubbing to the end completes, and scrubbing back pauses', () => {
  const a = run(zero, { do: 'seek', t: 100 }); assert.equal(a.mode, 'done');
  assert.deepEqual(run(a, { do: 'seek', t: 60 }), { t: 60, end: 100, mode: 'paused' });
  assert.equal(run(a, { do: 'step', by: -15 }).mode, 'paused');
  assert.equal(run(zero, { do: 'step', by: -15 }).t, 0);
});
test('a new scenario resets time and stops playback', () => { assert.deepEqual(run(zero, { do: 'toggle' }, { do: 'load', t: 40, end: 200 }), { t: 40, end: 200, mode: 'paused' }); });
test('the time label stays inside the track', () => { assert.equal(clampLabel(0, 80, 400), 0); assert.equal(clampLabel(400, 80, 400), 320); assert.equal(clampLabel(200, 80, 400), 160); });
test('glossary entries are short', () => { for (const [k, [n, t]] of Object.entries(TERMS)) { assert.ok(t.split(/\s+/).length <= 25, `${k} is ${t.split(/\s+/).length} words`); assert.ok(n.length > 2 && !t.includes('\u2014')); } });
