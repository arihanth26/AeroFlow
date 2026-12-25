/** Plain-language readings of computed results. Pure functions, so tests can check that the words follow the numbers. */
import type { Kpis } from './data';
const n0 = (x: number) => Math.round(x).toLocaleString('en-US'), pct = (a: number, b: number) => 100 * (a / b - 1);
const move = (x: number, up: string, down: string) => (Math.abs(x) < 1 ? null : `${x < 0 ? down : up} by ${n0(Math.abs(x))}%`);
/** One finished run against another. */
export function comparePlans(name: string, a: Kpis, base: string, b: Kpis): string[] {
  const d = pct(a.excess_delay_min, b.excess_delay_min), q = pct(a.peak_queue, b.peak_queue), c = pct(a.cost_min, b.cost_min), x = a.cancelled - b.cancelled, out: string[] = [];
  const parts = [b.excess_delay_min > 0 ? move(d, 'raises additional delay', 'cuts additional delay') : null, b.peak_queue > 0 ? move(q, 'lengthens the longest queue', 'shortens the longest queue') : null].filter(Boolean);
  out.push(parts.length ? `Compared with ${base}, ${name} ${parts.join(' and ')}.` : `${name[0].toUpperCase() + name.slice(1)} and ${base} end up with similar delay and queues.`);
  if (x > 0) out.push(`It cancels ${n0(x)} ${b.cancelled ? 'more ' : ''}flights to get there, so it favors relieving congestion over keeping every flight.`);
  else if (x < 0) out.push(`It keeps ${n0(-x)} more flights in the timetable.`);
  else if (a.cancelled === 0) out.push('Neither cancels a flight, so every scheduled flight still operates.');
  out.push(Math.abs(c) < 1 ? 'Overall, the two cost about the same.' : c < 0 ? `Overall it costs ${n0(-c)}% less, at the assumed prices.` : `Overall it costs ${n0(c)}% more, at the assumed prices.`);
  return out;
}
/** Moving from one point of the trade-off chart to another. */
export function changed(p: any, q: any, waitP: number, waitQ: number): string[] {
  const dc = p.cancelled - q.cancelled, dd = (p.excess_delay_min - q.excess_delay_min) / 60, out: string[] = [];
  if (p.cancel_price !== q.cancel_price) out.push(`${p.cancel_price > q.cancel_price ? 'A higher' : 'A lower'} cancellation penalty ${dc < 0 ? `protects ${n0(-dc)} more flights` : dc > 0 ? `leads to ${n0(dc)} more cancellations` : 'did not change the number of cancellations'}.`);
  if (p.queue_price !== q.queue_price) out.push(`${p.queue_price > q.queue_price ? 'A higher' : 'A lower'} waiting penalty ${p.peak_queue < q.peak_queue ? `shortens the longest queue by ${q.peak_queue - p.peak_queue} aircraft` : p.peak_queue > q.peak_queue ? `lengthens the longest queue by ${p.peak_queue - q.peak_queue} aircraft` : 'leaves the longest queue the same'}${p.cancel_price === q.cancel_price && dc ? `, with ${n0(Math.abs(dc))} ${dc > 0 ? 'more' : 'fewer'} cancellations` : ''}.`);
  if (Math.abs(dd) >= 1) out.push(dd > 0 ? `${dc < 0 ? 'The same runway has to handle more aircraft, so additional' : 'Additional'} delay rises by ${n0(dd)} hours.` : `Additional delay falls by ${n0(-dd)} hours.`);
  const w = (waitP - waitQ) / 60; if (Math.abs(w) >= 1) out.push(`Time spent waiting to land ${w > 0 ? 'rises' : 'falls'} by ${n0(Math.abs(w))} hours.`);
  return out;
}
/** A strategy from the averaged experiments, against the original schedule and the simple landing rule. */
export function strategy(P: Record<string, any>, k: string, rule = 'arrivals_first'): string[] {
  const o = P.original_fcfs, v = P[k], r = P[rule], c = pct(v.cost_min.mean, o.cost_min.mean), out: string[] = [];
  if (k === 'original_fcfs') return ['Nobody intervenes. Flights keep their order, queue for the runway, and no flight is cancelled.', 'This is the baseline for every percentage in the table.'];
  const d = pct(v.excess_delay_min.mean, o.excess_delay_min.mean), air = pct(v.airborne_wait_min.mean, o.airborne_wait_min.mean), can = v.cancelled.mean;
  out.push(`On average it ${c < 0 ? `costs ${n0(-c)}% less` : `costs ${n0(c)}% more`} than the original schedule.`);
  if (k === rule) out.push(`Landing first cuts expensive circling by ${n0(-air)}%. Departing aircraft wait longer, so total delay ${d > 1 ? `rises by ${n0(d)}%` : 'barely changes'}, but no flight is cancelled.`);
  else {
    out.push(`Additional delay ${d < 0 ? `falls by ${n0(-d)}%` : `rises by ${n0(d)}%`}${can >= 1 ? `, and it cancels about ${n0(can)} flights each time` : ', and no flight is cancelled'}.`);
    const z = pct(v.cost_min.mean, r.cost_min.mean); out.push(Math.abs(z) < 1 ? 'It costs about the same as the simple landing rule.' : `It costs ${n0(Math.abs(z))}% ${z < 0 ? 'less' : 'more'} than the simple landing rule.`);
    if (can >= 1 && z < 0) out.push('Cost can fall while cancellations rise, because each cancellation frees runway time that shortens the wait for many other flights.');
  }
  if (k.includes('oracle')) out.push('It uses knowledge of the future, so no airline or airport could do this.');
  return out;
}
