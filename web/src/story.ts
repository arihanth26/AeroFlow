import type { PolicyRun, Scenario } from './data';
/** What is happening at the disrupted airport, read from the simulated queue. No message claims a recovery that has not happened. */
export type Stage = 'normal' | 'start' | 'build' | 'hold' | 'clearing' | 'still' | 'lull' | 'recovered' | 'near' | 'end';
export const BAND = 5;
const at = (r: PolicyRun, t: number) => r.queue5[Math.max(0, Math.min(r.queue5.length - 1, Math.floor(t / 5)))];
/** Minute from which the queue stays within five aircraft of the normal day. null: not by the end of the timeline. start: it never left. */
export function recoveredAt(sc: Scenario, r: PolicyRun, end: number): { t: number | null; never: boolean } {
  const base = sc.policies.no_disruption; let last = -1;
  for (let t = sc.disruption[0]; t <= end; t += 5) if (at(r, t) > at(base, t) + BAND) last = t;
  return last < 0 ? { t: sc.disruption[0], never: true } : last + 5 > end ? { t: null, never: false } : { t: last + 5, never: false };
}
export const peakAt = (r: PolicyRun, end: number) => { let b = 0; for (let t = 0; t <= end; t += 5) if (at(r, t) > at(r, b)) b = t; return { t: b, n: at(r, b) }; };
export function stage(sc: Scenario, r: PolicyRun, t: number, end: number): { stage: Stage; text: string } {
  const [d0, d1] = sc.disruption, q = at(r, t), rise = q - at(r, t - 20), rec = recoveredAt(sc, r, end), n = `${q} ${q === 1 ? 'aircraft is' : 'aircraft are'} waiting.`;
  if (r === sc.policies.no_disruption) return { stage: 'normal', text: `Full capacity all day, for comparison. ${n}` };
  if (t >= end) return { stage: 'end', text: rec.t === null ? 'End of the simulation. The queue had not returned to normal. Compare the final delays and cancellations.' : 'End of the simulation. Compare the final delays, completed flights and cancellations.' };
  if (t < d0) return { stage: 'normal', text: `Aircraft are moving normally. ${n}` };
  if (rec.never) return { stage: 'near', text: `The queue has stayed close to normal. ${n}` };
  if (rec.t !== null && t >= rec.t) return { stage: 'recovered', text: `The airport queue is back close to its normal level. ${n}` };
  if (t < d0 + 20) return { stage: 'start', text: `Runway capacity has just fallen. More aircraft are arriving than the airport can handle. ${n}` };
  if (t < d1) return rise > 1 ? { stage: 'build', text: `The queue is growing because demand is above capacity. ${n}` } : { stage: 'hold', text: `Capacity is still low, but the queue is not growing now. ${n}` };
  if (q <= at(sc.policies.no_disruption, t) + BAND) return { stage: 'lull', text: `The queue is short for now, but more late aircraft are still on their way. ${n}` };
  return rise > 1 ? { stage: 'still', text: `Capacity is back, but the queue is still growing as late aircraft keep coming. ${n}` } : { stage: 'clearing', text: `Capacity is back and the airport is clearing the backlog. ${n}` };
}
