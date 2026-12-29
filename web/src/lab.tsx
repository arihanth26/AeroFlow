import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { city, clock, fmt, hm, phase, POLICY, useData, type PolicyRun, type Scenario } from './data';
import { Bars, Lines, Scatter } from './charts';
import { ReplayMap } from './map';
import { go, useQuery } from './route';
import { Controls, Info, Means, Unit, usePlayer, type Mark } from './ui';
import { changed, comparePlans } from './means';
import type { Term } from './glossary';
import { peakAt, recoveredAt, stage } from './story';

export const SCEN = [['atl', 'Atlanta, 60% cut'], ['ord', "Chicago O'Hare, 60% cut"], ['dfw', 'Dallas Fort Worth, 40% cut'], ['den', 'Denver, 90 min closure']];
const VIEWS = [['network', 'Network'], ['airport', 'Airport'], ['queues', 'Queues'], ['optimization', 'Decisions'], ['recovery', 'Results']];
const COMPARE = ['no_disruption', 'original_fcfs', 'ration_by_schedule', 'milp_historical'];
const END = 1140;
const THE: Record<string, string> = { no_disruption: 'the undisrupted day', original_fcfs: 'the original schedule', ration_by_schedule: 'slots in scheduled order', milp_historical: 'the optimized plan' };
const GUIDE: [number, string, string][] = [
  [150, 'network', 'A normal afternoon. Every aircraft is a scheduled flight from the real timetable, moved by the simulator.'],
  [200, 'queues', 'Runway capacity has just dropped. Watch both queues: the original schedule keeps sending aircraft to a runway that cannot serve them.'],
  [330, 'airport', 'Two and a half hours in. On the left, aircraft burn fuel while they line up and circle. On the right, many wait at the gate instead.'],
  [420, 'network', 'Capacity is back, but delay has already travelled. Rings mark airports where late aircraft are now waiting.'],
  [600, 'recovery', 'Now compare the totals, including the flights the optimized plan cancels to get there.'],
];

function hubState(sc: Scenario, run: PolicyRun, t: number) {
  const cx = new Set(run.cancelled), dep: number[] = [], arr: number[] = [], held: number[] = [], appr: number[] = [], gone: number[] = [], canc: number[] = [];
  sc.flights.forEach((f, i) => {
    const ho = f.o === sc.hub, hd = f.d === sc.hub; if (!ho && !hd) return;
    const p = phase(sc, run, i, t, cx);
    if (p === 'dep_queue' && ho) dep.push(i); else if (p === 'arr_queue' && hd) arr.push(i); else if (p === 'held' && ho) held.push(i);
    else if (p === 'airborne') { if (hd && run.asked_arr[i]! - t < 25) appr.push(i); if (ho && t - run.dep[i]! < 6) gone.push(i); }
    else if (p === 'cancelled' && t - f.s < 60) canc.push(i);
  });
  dep.sort((a, b) => run.asked_dep[a]! - run.asked_dep[b]!); arr.sort((a, b) => run.asked_arr[a]! - run.asked_arr[b]!); held.sort((a, b) => sc.flights[a].s - sc.flights[b].s);
  return { dep, arr, held, appr, gone, canc };
}
type V = { sc: Scenario; run: PolicyRun; t: number; sel: number; pick: (i: number) => void };

const Plane = ({ x, y, r = 0, c, on, click, name }: { x: number; y: number; r?: number; c: string; on?: boolean; click: () => void; name: string }) =>
  <g transform={`translate(${x},${y})`} onClick={click} style={{ cursor: 'pointer' }}><title>{name}</title><circle r={9} fill={on ? 'rgba(255,255,255,.2)' : 'transparent'} stroke={on ? '#fff' : 'none'} /><path transform={`rotate(${r})`} fill={c} d="M8 0L2 1.500-1.500 7h-2L-2 1.300-6 1l-1.500 2.500H-9L-8 0l-1-3.500h1.500L-6-1l4-.3L-3.500-7h2L2-1.500z" /></g>;

function AirportView({ sc, run, t, sel, pick }: V) {
  const s = hubState(sc, run, t), n = (i: number) => sc.flights[i].id + ' ' + sc.flights[i].o + ' to ' + sc.flights[i].d;
  const due = sc.flights.filter(f => (f.o === sc.hub && f.s > t - 60 && f.s <= t) || (f.d === sc.hub && f.s + f.b > t - 60 && f.s + f.b <= t)).length, done = sc.flights.filter((f, i) => (f.o === sc.hub && run.dep[i] !== null && run.dep[i]! > t - 60 && run.dep[i]! <= t) || (f.d === sc.hub && run.arr[i] !== null && run.arr[i]! > t - 60 && run.arr[i]! <= t)).length, gone = sc.flights.filter((f, i) => run.cancelled.includes(i) && (f.o === sc.hub || f.d === sc.hub) && f.s <= t).length;
  const cap = sc.capacity[Math.min(95, Math.floor(t / 15))] * (run === sc.policies.no_disruption ? 0 : 1) || (run === sc.policies.no_disruption ? sc.nominal : 0);
  const col = (w: number) => (w >= 60 ? '#ff6b61' : w >= 20 ? '#f0b23c' : '#9fdbe6');
  const row = (l: number[], x: number, y: number, dx: number, cols: number, dy: number, from: (i: number) => number, rot: number) => l.slice(0, cols * 4).map((i, k) => <Plane key={i} x={x + dx * (k % cols)} y={y + dy * Math.floor(k / cols)} r={rot} c={col(t - from(i))} on={sel === i} click={() => pick(i)} name={n(i)} />);
  const more = (l: number[], m: number, x: number, y: number) => l.length > m && <text x={x} y={y} className="dl">{`and ${l.length - m} more`}</text>;
  return <><svg viewBox="0 0 640 400" className="twin" role="group" aria-label={`${sc.hub} at ${clock(sc, t)}: ${s.arr.length} waiting to land, ${s.dep.length} waiting to depart, ${s.held.length} held at gates`}>
    <text x={16} y={22} className="zone">On approach</text><text x={16} y={92} className="zone">{`Holding to land: ${s.arr.length}`}</text>
    <line x1={16} x2={624} y1={62} y2={62} stroke="#33486b" strokeDasharray="2 6" />
    {s.appr.slice(0, 40).map(i => <Plane key={i} x={600 - ((run.asked_arr[i]! - t) / 25) * 580} y={48 + ((i * 7) % 5) * 5 - 8} c="#9fdbe6" on={sel === i} click={() => pick(i)} name={n(i)} />)}
    {row(s.arr, 26, 112, 23, 26, 21, i => run.asked_arr[i]!, 0)}{more(s.arr, 104, 480, 92)}
    <rect x={16} y={206} width={608} height={34} rx={3} fill="#24344f" /><line x1={60} x2={580} y1={223} y2={223} stroke="#c9d6ea" strokeWidth={2} strokeDasharray="22 16" />
    <rect x={16} y={206} width={608 * Math.min(1, cap / sc.nominal)} height={3} fill="#3fd0e4" />{cap < sc.nominal - .01 && <rect x={16 + 608 * (cap / sc.nominal)} y={206} width={608 * (1 - cap / sc.nominal)} height={34} rx={3} fill="url(#hz)" />}
    <defs><pattern id="hz" width="10" height="10" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="10" height="10" fill="rgba(255,107,97,.12)" /><rect width="4" height="10" fill="rgba(255,107,97,.5)" /></pattern></defs>
    {s.gone.map(i => <Plane key={i} x={90 + ((t - run.dep[i]!) / 6) * 500} y={223} c="#fff" on={sel === i} click={() => pick(i)} name={n(i)} />)}
    <text x={16} y={258} className="zone">{`Runway: ${fmt(cap)} of ${fmt(sc.nominal)} movements an hour`}</text>
    <text x={16} y={284} className="zone">{`Lined up to depart: ${s.dep.length}`}</text>{row(s.dep, 26, 300, 23, 26, 18, i => run.asked_dep[i]!, 0)}{more(s.dep, 104, 480, 284)}
    <text x={16} y={372} className="zone">{`Past schedule, still at the gate: ${s.held.length}`}</text>{s.held.slice(0, 40).map((i, k) => <rect key={i} x={20 + k * 15} y={380} width={11} height={12} rx={1} fill={col(t - sc.flights[i].s)} stroke={sel === i ? '#fff' : 'none'} onClick={() => pick(i)} style={{ cursor: 'pointer' }}><title>{n(i)}</title></rect>)}{s.held.length > 40 && <text x={622} y={372} textAnchor="end" className="dl">{`and ${s.held.length - 40} more`}</text>}
  </svg><p className="why"><b>{fmt(due)}</b> movements were due in the last hour. The runway handled <b>{fmt(done)}</b>.{due > done + 2 ? ' More are due than it can handle, so aircraft wait.' : done > due + 2 ? ' It is handling more than are due, so the backlog shrinks.' : ' Demand and service are about equal.'}{gone > 0 && <> <b>{gone}</b> flights here have been cancelled so far.</>}</p></>;
}

function Strips({ sc, run, t, sel, pick }: V) {
  const s = hubState(sc, run, t);
  const col = (title: string, l: number[], since: (i: number) => number, cls: string) => <div className="bay"><h4>{title}<b>{l.length}</b></h4><ol>
    {l.slice(0, 9).map((i, k) => { const f = sc.flights[i], w = Math.round(t - since(i)); return <li key={i}><button className={`strip ${cls}${sel === i ? ' on' : ''}`} onClick={() => pick(i)}><span className="sq">{k + 1}</span><span className="sf">{f.id}</span><span className="sr">{f.o} {f.d}</span><span className={`sw${w >= 60 ? ' bad' : ''}`}>{w} min</span></button></li>; })}
    {l.length > 9 && <li className="more">{l.length - 9} more behind them</li>}{!l.length && <li className="more">Nobody waiting</li>}</ol></div>;
  return <div className="bays">{col('Waiting to land', s.arr, i => run.asked_arr[i]!, 'arr')}{col('Lined up to depart', s.dep, i => run.asked_dep[i]!, 'dep')}{col('Late at the gate', s.held, i => sc.flights[i].s, 'gate')}</div>;
}

const chain = (sc: Scenario, i: number) => { let a = i; while (sc.flights[a].p >= 0) a = sc.flights[a].p; const out = [a]; for (;;) { const n = sc.flights.findIndex(f => f.p === out[out.length - 1]); if (n < 0) return out; out.push(n); } };
export function decisions(sc: Scenario, A: PolicyRun, B: PolicyRun) {
  const cx = new Set(B.cancelled), out: { i: number; kind: 'cancel' | 'hold' | 'earlier'; size: number }[] = [];
  sc.flights.forEach((f, i) => {
    if (cx.has(i)) { out.push({ i, kind: 'cancel', size: 1e4 - f.s }); return; }
    if (A.asked_dep[i] === null || B.asked_dep[i] === null || A.arr[i] === null || B.arr[i] === null) return;
    const hold = B.asked_dep[i]! - A.asked_dep[i]!, gain = A.arr[i]! - B.arr[i]!;
    if (hold > 15 && (f.o === sc.hub || f.d === sc.hub)) out.push({ i, kind: 'hold', size: hold }); else if (gain > 30) out.push({ i, kind: 'earlier', size: gain });
  });
  return out.sort((a, b) => b.size - a.size);
}
export function explain(sc: Scenario, A: PolicyRun, B: PolicyRun, i: number, an: string, bn: string): string {
  const f = sc.flights[i], later = chain(sc, i); const down = later.length - later.indexOf(i) - 1, cx = new Set(B.cancelled);
  const legs = down ? ` The aircraft has ${down} later ${down === 1 ? 'leg' : 'legs'} in this window.` : '';
  if (cx.has(i)) { const up = f.p >= 0 && cx.has(f.p); return up ? `Cancelled because the aircraft's previous flight was cancelled and the model has no spare aircraft.` : `Cancelled by ${bn}. Under ${an} it would have arrived ${A.arr[i] === null ? 'never' : hm(Math.max(0, A.arr[i]! - f.s - f.b)) + ' late'}. The plan priced a cancellation at 240 minutes of delay, and judged the runway slots worth more to other flights.${legs}`; }
  if (B.asked_dep[i] === null || A.asked_dep[i] === null) return 'This flight never requested a runway in one of the runs.';
  const wa = (A.dep[i]! - A.asked_dep[i]!) + (A.arr[i]! - A.asked_arr[i]!), wb = (B.dep[i]! - B.asked_dep[i]!) + (B.arr[i]! - B.asked_arr[i]!), hold = B.asked_dep[i]! - A.asked_dep[i]!;
  const end = Math.abs(A.arr[i]! - B.arr[i]!) < 1 ? `It arrives at about the same time as under ${an}.` : `It arrives ${hm(Math.abs(A.arr[i]! - B.arr[i]!))} ${B.arr[i]! <= A.arr[i]! ? 'earlier' : 'later'} than under ${an}.`;
  if (hold > 5) return `Asked for the runway ${hm(hold)} later than under ${an}, and its time in runway queues went from ${hm(wa)} to ${hm(wb)}. ${end}${legs}`;
  return `Queue time went from ${hm(wa)} to ${hm(wb)}. ${end}${legs}`;
}

function Gantt({ sc, A, B, i, t, an, bn }: { sc: Scenario; A: PolicyRun; B: PolicyRun; i: number; t: number; an: string; bn: string }) {
  const c = chain(sc, i), ends = c.flatMap(k => [A.arr[k] ?? 0, B.arr[k] ?? 0, sc.flights[k].s + sc.flights[k].b]), x0 = sc.flights[c[0]].s - 20, x1 = Math.max(...ends) + 20, X = (m: number) => 86 + ((m - x0) / (x1 - x0)) * 700;
  const row = (y: number, name: string, r?: PolicyRun, color = '#8a9bb8') => <g key={name}><text x={0} y={y + 15} className="dl">{name}</text>{c.map(k => { const f = sc.flights[k];
    if (r && r.cancelled.includes(k)) return <g key={k}><rect x={X(f.s)} y={y} width={X(f.s + f.b) - X(f.s)} height={22} fill="none" stroke="#ff6b61" strokeDasharray="4 3" /><text x={X(f.s) + 4} y={y + 15} className="tick">cancelled</text></g>;
    const q = r ? r.asked_dep[k]! : f.s, a = r ? r.dep[k]! : f.s, b = r ? r.asked_arr[k]! : f.s + f.b, e = r ? r.arr[k]! : f.s + f.b;
    return <g key={k}><title>{`${f.id} ${f.o} to ${f.d}`}</title>{r && q - f.s > 1 && <line x1={X(f.s)} x2={X(q)} y1={y + 11} y2={y + 11} stroke={color} strokeDasharray="2 3" />}<rect x={X(q)} width={Math.max(0, X(a) - X(q))} y={y + 5} height={12} fill="#f0b23c" /><rect x={X(a)} width={X(b) - X(a)} y={y} height={22} rx={2} fill={color} /><rect x={X(b)} width={Math.max(0, X(e) - X(b))} y={y + 5} height={12} fill="#ff6b61" />{X(b) - X(a) > 58 && <text x={X(a) + 5} y={y + 15} className="gl">{`${f.o} ${f.d}`}</text>}</g>; })}</g>;
  return <div className="scrollx"><svg viewBox="0 0 800 130" className="gantt" role="img" aria-label="Schedule of this aircraft under each plan">{row(8, 'Timetable')}{row(44, an, A, '#e76624')}{row(80, bn, B, '#00a888')}{t > x0 && t < x1 && <line x1={X(t)} x2={X(t)} y1={0} y2={108} className="cursor" />}<text x={86} y={124} className="tick">{clock(sc, x0)}</text><text x={786} y={124} textAnchor="end" className="tick">{clock(sc, x1)}</text></svg><p className="note">Dashed: held at the gate. Amber: waiting for a departure slot. Coral: circling before landing.</p></div>;
}

/** Why the gap can look large although every solve met its target. */
export const solverNote = (S: { objective: number; bound: number | null; gap: number | null; solver_gap: number | null }[]) => {
  const raw = S.map(s => s.solver_gap).filter((x): x is number => x !== null), top = S.filter(s => s.gap !== null && s.bound !== null).sort((a, b) => b.gap! - a.gap!)[0];
  return `${raw.length === S.length && Math.max(...raw) <= .01 ? 'Every solve met the 1% stopping target' : 'The stopping target is 1%'}, but the solver tests that on its own internal score, which leaves out the fixed cost of cancelling every flight. The gap here divides by the plan cost instead.${top ? ` It looks largest when little cost is left: ${fmt(top.gap! * 100, 1)}% is ${fmt(top.objective - top.bound!)} delay minutes.` : ''}`;
};

function Optim({ sc, A, B, an, bn, sel, pick, t, info }: { sc: Scenario; A: PolicyRun; B: PolicyRun; an: string; bn: string; sel: number; pick: (i: number) => void; t: number; info: ReactNode }) {
  const d = useMemo(() => decisions(sc, A, B), [sc, A, B]), [kind, setKind] = useState<'cancel' | 'hold' | 'earlier'>('hold'), l = d.filter(x => x.kind === kind), S = B.solves.filter(s => s.incumbent);
  return <div className="cols"><div><h3>What the plan changed</h3><p>The optimizer decides which flights wait, move or are cancelled. This list compares two finished plans, flight by flight.</p>
    <div className="seg" role="group" aria-label="Type of change">{([['hold', 'Held longer'], ['cancel', 'Cancelled'], ['earlier', 'Arrive sooner']] as const).map(([k, n]) => <button key={k} aria-pressed={kind === k} onClick={() => setKind(k)}>{n} ({d.filter(x => x.kind === k).length})</button>)}</div>
    <ul className="declist">{l.slice(0, 12).map(x => <li key={x.i}><button className={sel === x.i ? 'on' : ''} onClick={() => pick(x.i)}><b>{sc.flights[x.i].id}</b> {sc.flights[x.i].o} to {sc.flights[x.i].d}<em>{kind === 'cancel' ? clock(sc, sc.flights[x.i].s) : hm(x.size)}</em></button></li>)}{!l.length && <li className="more">No flights in this group for this pair of plans.</li>}</ul></div>
    <div>{S.length ? <><h3>What the solver reported</h3><p>The plan is rebuilt every two hours. Each row is one of those times. The gap shows how far the plan cost could be above the best possible one for the same forecast.</p><div className="scrollx"><table><thead><tr><th>Planned at<Unit>local time</Unit></th><th>Flights<Unit>number</Unit></th><th>Yes/no choices<Unit>number</Unit></th><th>Rules to satisfy<Unit>number</Unit></th><th>Plan cost<Unit>delay minutes</Unit></th><th>Best possible<Unit>delay minutes</Unit></th><th>Gap<Info k="gap" /><Unit>percent</Unit></th><th>Solver time<Info k="runtime" /><Unit>seconds</Unit></th></tr></thead><tbody>{S.map(s => <tr key={s.now}><td>{clock(sc, s.now)}</td><td>{fmt(s.flights)}</td><td>{fmt(s.binaries)}</td><td>{fmt(s.constraints)}</td><td>{fmt(s.objective)}</td><td>{s.bound === null ? 'none' : fmt(s.bound)}</td><td>{s.gap === null ? 'not available' : `${fmt(s.gap * 100, 1)}%`}</td><td>{fmt(s.seconds, 2)}</td></tr>)}</tbody></table></div><p className="note">{solverNote(S)}</p></> : <><h3>No solver here</h3><p>{bn} follows a rule rather than an optimization. Choose “Optimized plan” on the right to see solver output.</p></>}
      {sel >= 0 && <><h3>Follow this aircraft through the day</h3><Gantt {...{ sc, A, B, an, bn, t }} i={sel} />{info}</>}</div></div>;
}

const KP: [string, string, (n: number) => string, Term][] = [['excess_delay_min', 'Additional flight delay', n => `${fmt(n / 60)} h`, 'additional_delay'], ['cancelled', 'Flights cancelled', n => `${fmt(n)} ${n === 1 ? 'flight' : 'flights'}`, 'cancelled'], ['airborne_wait_min', 'Time spent waiting to land', n => `${fmt(n / 60)} h`, 'airborne'], ['peak_queue', 'Maximum aircraft waiting', n => `${fmt(n)} aircraft`, 'max_waiting'], ['recovery_min', 'Time for the airport queue to return to normal', hm, 'hub_queue_recovery'], ['p95_delay', 'Delay of the worst 5% of flights, at least', n => hm(n), 'p95_delay'], ['cost_min', 'Combined disruption cost', n => `${fmt(n)} delay min`, 'cost']];
/** Which plan is best depends on the question, so each question gets its own answer. */
function Winners({ sc, show }: { sc: Scenario; show: string[] }) {
  const Q: [string, string, (n: number) => string][] = [['cost_min', 'Lowest combined cost', n => `${fmt(n)} delay min`], ['recovery_min', 'Fastest queue recovery', hm], ['cancelled', 'Fewest cancellations', n => `${fmt(n)} flights`], ['excess_delay_min', 'Least additional delay', n => `${fmt(n / 60)} h`]];
  return <dl className="winners">{Q.map(([k, n, f]) => { const v = show.map(p => sc.policies[p].kpis[k]), m = Math.min(...v), w = show.filter((_, i) => v[i] === m); return <div key={k}><dt>{n}</dt><dd>{w.map(p => <span key={p}><i style={{ background: POLICY[p].color }} />{POLICY[p].short}</span>)}<em>{f(m)}</em></dd></div>; })}</dl>;
}
function Recovery({ sc, a, b, t }: { sc: Scenario; a: string; b: string; t: number }) {
  const show = COMPARE.filter(k => sc.policies[k]), base = sc.policies.no_disruption.kpis.cost_min;
  const best = show.filter(k => k !== 'no_disruption').sort((x, y) => sc.policies[x].kpis.cost_min - sc.policies[y].kpis.cost_min)[0];
  const cum = useMemo(() => Object.fromEntries([a, b].map(k => { const r = sc.policies[k], g = Array(229).fill(0); sc.flights.forEach((f, i) => { if (r.arr[i] !== null) { const d = Math.max(0, r.arr[i]! - f.s - f.b); g[Math.min(228, Math.ceil(r.arr[i]! / 5))] += d / 60; } }); let c = 0; return [k, g.map(v => (c += v))]; })), [sc, a, b]);
  return <div><Winners sc={sc} show={show.slice(1)} /><p className="lead">{best === 'milp_historical' ? `In this scenario the optimized plan has the lowest combined cost. It cuts additional delay by ${fmt(100 * (1 - sc.policies.milp_historical.kpis.excess_delay_min / sc.policies.original_fcfs.kpis.excess_delay_min))}%, but it cancels ${sc.policies.milp_historical.kpis.cancelled} flights to do it.` : `In this scenario the optimized plan is not the cheapest. “${POLICY[best].name}” costs less. The optimizer planned for a cut of about four hours, capacity came back after ${hm(sc.disruption[1] - sc.disruption[0])}, and its ${sc.policies.milp_historical.kpis.cancelled} cancellations could not be undone.`}</p>
    <div className="scrollx"><table className="kp"><thead><tr><th>One simulated day, same random draws</th>{show.map(k => <th key={k} className={k === a || k === b ? 'hl' : ''}><i style={{ background: POLICY[k].color }} />{POLICY[k].name}</th>)}</tr></thead><tbody><tr><th>Flights completed</th>{show.map(p => { const x = sc.policies[p].kpis; return <td key={p}>{fmt(x.completed)} flights<small>{fmt((100 * x.completed) / x.flights, 1)}% of the timetable</small></td>; })}</tr>{KP.map(([k, n, f, g]) => { const v = show.map(p => sc.policies[p].kpis[k]), m = Math.min(...v.slice(1)), o = v[show.indexOf('original_fcfs')]; return <tr key={k}><th>{n}<Info k={g} /></th>{v.map((x, i) => <td key={i} className={i && x === m ? 'best' : ''}>{f(x)}{i > 1 && o > 0 && x !== o && <small>{x < o ? 'down' : 'up'} {fmt(Math.abs(100 * (x / o - 1)))}% from original</small>}</td>)}</tr>; })}</tbody></table></div>
    <div className="means"><h4>Queue recovery is not service recovery</h4><p>The queue is back to normal when few aircraft are waiting at {city(sc)}.<Info k="hub_queue_recovery" /> Service is back to normal when the flights that were due have been flown.<Info k="service_recovery" /> Cancelling flights shortens the queue, but a cancelled flight never counts as flown. The table above shows queue recovery.</p></div>
    <div className="cols"><div><h3>Where the extra cost comes from</h3><p>Cost above a normal day, in delay minutes. One cancellation counts as 240 minutes, and circling counts double. Both are assumptions, not money.</p>{show.slice(1).map(p => { const k = sc.policies[p].kpis, z = sc.policies.no_disruption.kpis, tot = k.cost_min - base; return <div key={p} className="water"><b>{POLICY[p].name}<em>{fmt(tot)} min</em></b><Bars label={POLICY[p].name} max={90000} data={[{ name: 'Late arrivals', v: Math.max(0, k.delay_min - z.delay_min) }, { name: 'Circling', v: Math.max(0, k.airborne_wait_min - z.airborne_wait_min) }, { name: 'Cancellations', v: k.cancelled * 240 }].map(d => ({ ...d, color: POLICY[p].color }))} /></div>; })}</div>
      <div><h3>Delay piling up</h3><p>Late arrivals added up over the day, for hub flights and the later legs of those aircraft.</p><Lines label="Cumulative arrival delay" yName="Hours of arrival delay so far" x={cum[a].map((_: number, i: number) => i * 5)} fx={m => clock(sc, m).slice(0, 5)} cursor={t} ticks={[180, 360, 540, 720, 900, 1080]} series={[...new Set([a, b])].map(k => ({ name: POLICY[k].name, color: POLICY[k].color, y: cum[k] }))} /></div></div></div>;
}

function Details({ sc, A, B, a, b, i, t, close, inline }: { inline?: boolean; sc: Scenario; A: PolicyRun; B: PolicyRun; a: string; b: string; i: number; t: number; close: () => void }) {
  const f = sc.flights[i], names: Record<string, string> = { cancelled: 'Cancelled', scheduled: 'Not due yet', held: 'Late at the gate', dep_queue: 'Lined up to depart', airborne: 'In the air', arr_queue: 'Waiting to land', landed: 'Landed' };
  const c = (r: PolicyRun, k: string) => { const x = r.cancelled.includes(i); return <tr><th><i style={{ background: POLICY[k].color }} />{POLICY[k].short}</th><td>{names[phase(sc, r, i, t, new Set(r.cancelled))]}</td><td>{x || r.dep[i] === null ? 'none' : clock(sc, r.dep[i]!).slice(0, 5)}</td><td>{x || r.arr[i] === null ? 'none' : clock(sc, r.arr[i]!).slice(0, 5)}</td><td>{x || r.arr[i] === null ? 'none' : hm(Math.max(0, r.arr[i]! - f.s - f.b))}</td></tr>; };
  return <aside className={inline ? "detail inline" : "detail"} aria-live="polite"><button className="x" onClick={close} aria-label="Close flight details">Close</button><h3>{f.id}, {f.o} to {f.d}</h3><p>Timetable: leaves {clock(sc, f.s)}, arrives {clock(sc, f.s + f.b)}.</p><div className="scrollx"><table><thead><tr><th>Plan</th><th>Now</th><th>Leaves<Unit>local time</Unit></th><th>Lands<Unit>local time</Unit></th><th>Late by</th></tr></thead><tbody>{c(A, a)}{b !== a && c(B, b)}</tbody></table></div>{a !== b && a !== 'no_disruption' && <p>{explain(sc, A, B, i, THE[a], THE[b])}</p>}</aside>;
}

export function Lab() {
  const q = useQuery(), s = SCEN.some(x => x[0] === q.s) ? q.s! : 'atl', { data: sc, error } = useData<Scenario>(`scenarios/${s}`);
  const a = COMPARE.includes(q.a ?? '') ? q.a! : 'original_fcfs', b = COMPARE.includes(q.b ?? '') ? q.b! : 'milp_historical', view = VIEWS.some(v => v[0] === q.v) ? q.v! : 'network';
  const pl = usePlayer(Math.min(END, Math.max(0, Number(q.t) || 150)), END), [sel, setSel] = useState(-1), [step, setStep] = useState(-1), [copied, setCopied] = useState(false);
  const set = (o: Record<string, string>) => go('lab', { s, a, b, v: view, t: String(Math.round(pl.t)), ...o }, true);
  const pickScenario = (x: string) => { pl.act({ do: 'load', t: 150, end: END }); setSel(-1); setStep(-1); go('lab', { s: x, a, b, v: view, t: '150' }, true); };
  useEffect(() => { setSel(-1); }, [s]);
  useEffect(() => { const v = Number(q.t); if (q.t && v >= 0 && Math.round(pl.t) !== v) pl.act({ do: 'seek', t: v }); }, [q.t]);
  useEffect(() => { if (sc && q.guide) guide(0); }, [!!sc]);
  const guide = (k: number) => { if (k >= GUIDE.length) { setStep(-1); return; } setStep(k); pl.act({ do: 'pause' }); pl.act({ do: 'seek', t: GUIDE[k][0] }); go('lab', { s, a: 'original_fcfs', b: 'milp_historical', v: GUIDE[k][1], t: String(GUIDE[k][0]) }, true); };
  if (error) return <p className="err">{error}</p>; if (!sc) return <p className="wait">Loading the simulated day…</p>;
  const A = sc.policies[a], B = sc.policies[b], t = pl.t, pick = (i: number) => setSel(i), x5 = A.queue5.slice(0, 229).map((_, i) => i * 5), two = a === b ? [[a, A] as const] : [[a, A] as const, [b, B] as const];
  const mark = [{ from: sc.disruption[0], to: sc.disruption[1], text: 'Capacity cut' }], [d0, d1] = sc.disruption, loss = sc.factor ? `operating at ${fmt(sc.factor * 100)}% of its normal runway capacity` : 'closed to all takeoffs and landings';
  const pk = peakAt(A, END), marks: Mark[] = [{ t: d0, name: 'disruption start', tip: `Capacity drops at ${clock(sc, d0)}`, color: '#ff6b61' }, { t: d1, name: 'capacity restored', tip: `Capacity is back at ${clock(sc, d1)}`, color: '#3ecf8e' }, ...(a !== 'no_disruption' ? [{ t: pk.t, name: 'longest queue', tip: `${POLICY[a].short}: longest queue, ${pk.n} aircraft`, color: '#f0b23c' }] : []), ...two.flatMap(([k, r]) => { const z = recoveredAt(sc, r, END); return k === 'no_disruption' || z.t === null || z.never ? [] : [{ t: z.t, name: `queue recovery, ${POLICY[k].short}`, tip: `${POLICY[k].short}: queue back to normal at ${clock(sc, z.t)}`, color: POLICY[k].color }]; })];
  const hours = Array.from({ length: 7 }, (_, i) => i * 180).map(m => ({ t: m, name: clock(sc, m).slice(0, 5) }));
  const info = sel >= 0 && sc.flights[sel] ? <Details {...{ sc, A, B, a, b, t }} i={sel} close={() => setSel(-1)} inline={view === 'optimization'} /> : null;
  const TERM: Record<string, Term> = { original_fcfs: 'original', ration_by_schedule: 'scheduled_order', milp_historical: 'rolling' };
  const head = (k: string, r: PolicyRun) => <h3 className="ph"><i style={{ background: POLICY[k].color }} />{POLICY[k].name}{TERM[k] && <Info k={TERM[k]} />}<em>{r.queue5[Math.min(287, Math.floor(t / 5))]} waiting</em></h3>;
  return <section className="lab">
    <div className="labhead"><div><h1>Disruption Lab</h1><p className="summary"><b>{city(sc)} is {loss} for {hm(d1 - d0)}, from {clock(sc, d0)} to {clock(sc, d1)}.</b> Watch how aircraft queues build up, and compare two ways to recover.</p><p className="note">Real timetable of 14 June 2024, simulated operations. The capacity cut is a test, not a historical event. All times are {city(sc)} local time.</p></div>
      <div className="acts"><button className="pri" onClick={() => guide(0)}>Guide me</button><button onClick={() => { set({}); navigator.clipboard?.writeText(location.href).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1800); }, () => {}); }}>{copied ? 'Link copied' : 'Copy link'}</button></div></div>
    {step >= 0 && <div className="guide" role="status"><p><b>Step {step + 1} of {GUIDE.length}.</b> {GUIDE[step][2]}</p><button className="pri" onClick={() => guide(step + 1)}>{step + 1 === GUIDE.length ? 'Finish' : 'Next'}</button><button onClick={() => setStep(-1)}>Explore freely</button></div>}
    <div className="controls"><label>Disruption<select value={s} onChange={e => pickScenario(e.target.value)}>{SCEN.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select></label>
      <label>Compare<select value={a} onChange={e => set({ a: e.target.value })}>{COMPARE.map(k => <option key={k} value={k}>{POLICY[k].name}</option>)}</select></label><label>with<select value={b} onChange={e => set({ b: e.target.value })}>{COMPARE.map(k => <option key={k} value={k}>{POLICY[k].name}</option>)}</select></label>
      <div className="seg views" role="tablist" aria-label="View">{VIEWS.map(([k, n]) => <button key={k} role="tab" aria-selected={view === k} aria-pressed={view === k} onClick={() => set({ v: k })}>{n}</button>)}</div></div>
    <Controls p={pl} label={m => clock(sc, m)} ticks={hours} marks={marks} band={[d0, d1]}><label className="spd">Speed<select value={pl.speed} onChange={e => pl.setSpeed(Number(e.target.value))}>{[2, 8, 20, 60].map(v => <option key={v} value={v}>{v} min/s</option>)}</select></label></Controls>
    <p className="tkey"><span><i className="sw" />Capacity reduced</span><span><i style={{ background: '#ff6b61' }} />Drops</span><span><i style={{ background: '#3ecf8e' }} />Restored</span>{a !== 'no_disruption' && <span><i style={{ background: '#f0b23c' }} />Longest queue</span>}{two.filter(([k]) => k !== 'no_disruption').map(([k, r]) => recoveredAt(sc, r, END).t !== null && <span key={k}><i style={{ background: POLICY[k].color }} />Queue normal, {POLICY[k].short.toLowerCase()}</span>)}</p>
    <div className={two.length > 1 ? 'pair story' : 'story'}>{two.map(([k, r]) => { const z = stage(sc, r, t, END); return <p key={k} data-stage={z.stage} style={{ borderColor: POLICY[k].color }}><b>{POLICY[k].short}.</b> {z.text}</p>; })}</div>
    {view === 'network' && <><div className={two.length > 1 ? 'pair' : ''}>{two.map(([k, r]) => <div key={k}>{head(k, r)}<ReplayMap sc={sc} run={r} t={t} sel={sel} pick={pick} label={`${POLICY[k].name} at ${clock(sc, t)}`} /></div>)}</div><p className="note keyline"><span><i style={{ background: '#9fdbe6' }} />On time or under 15 min late</span><span><i style={{ background: '#f0b23c' }} />15 to 60 min late</span><span><i style={{ background: '#ff6b61' }} />Over an hour late</span><span>Rings show how many aircraft are waiting at an airport. Select an aircraft for details. The map shows {fmt(sc.flights.length)} of {fmt(sc.network_flights)} simulated flights: those using {city(sc)} and the later flights of the same aircraft.</span></p></>}
    {view === 'airport' && <><div className={two.length > 1 ? 'pair' : ''}>{two.map(([k, r]) => <div key={k}>{head(k, r)}<AirportView sc={sc} run={r} t={t} sel={sel} pick={pick} /></div>)}</div><p className="note keyline"><span><i style={{ background: '#9fdbe6' }} />Waiting under 20 min, or in flight</span><span><i style={{ background: '#f0b23c' }} />Waiting 20 to 60 min</span><span><i style={{ background: '#ff6b61' }} />Waiting over an hour</span><span><i style={{ background: '#fff' }} />Taking off now</span><span>Squares are aircraft held at the gate. Landed and cancelled flights leave the picture. This is a simulation schematic, not {sc.hub}'s real runway layout. Select an aircraft for its details.</span></p><p className="note keyline"><span>Arrival queue<Info k="arrival_queue" /></span><span>Departure queue<Info k="departure_queue" /></span><span>Ground holding<Info k="hold" /></span><span>Airport capacity<Info k="airport_capacity" /></span></p></>}
    {view === 'queues' && <><Lines label="Hub queue by plan" yName={`Aircraft waiting for a runway at ${city(sc)}`} x={x5} fx={m => clock(sc, m).slice(0, 5)} cursor={t} onCursor={m => pl.act({ do: 'seek', t: m })} ticks={[180, 360, 540, 720, 900, 1080]} bands={mark} series={[...new Set(['no_disruption', a, b])].map(k => ({ name: POLICY[k].name, color: POLICY[k].color, y: sc.policies[k].queue5.slice(0, 229), dash: k === 'no_disruption' ? '4 4' : undefined }))} /><div className={two.length > 1 ? 'pair' : ''}>{two.map(([k, r]) => <div key={k}>{head(k, r)}<Strips sc={sc} run={r} t={t} sel={sel} pick={pick} /></div>)}</div></>}
    {view === 'optimization' && <Optim {...{ sc, A, B, sel, pick, t }} an={POLICY[a].name} bn={POLICY[b].name} info={info} />}
    {view === 'recovery' && <Recovery {...{ sc, a, b, t }} />}
    {a !== b && <Means title={`What this means: ${POLICY[b].name.toLowerCase()}`} lines={b === 'no_disruption' ? ['This is the same day with full runway capacity. It shows how much of the waiting comes from the disruption.'] : a === 'no_disruption' ? [`The gap between the two is the effect of the disruption when ${POLICY[b].name.toLowerCase()} is used.`, `It adds ${fmt((B.kpis.excess_delay_min) / 60)} hours of delay and cancels ${fmt(B.kpis.cancelled)} flights.`] : comparePlans(THE[b], B.kpis, THE[a], A.kpis)}><p className="note">Totals for the whole simulated day, not only the moment on screen.</p></Means>}
    {view !== 'optimization' && info}
  </section>;
}

const DEF = 10;
export function Pareto() {
  const { data } = useData<any>('pareto'), { data: sc } = useData<Scenario>('scenarios/atl'), [k, set0] = useState(DEF), [was, setWas] = useState(DEF), set = (n: number) => { if (n !== k) { setWas(k); set0(n); } }; if (!data || !sc) return null;
  const P = data.points as any[], p = P[k], N = sc.policies.original_fcfs.kpis.flights, nm = (x: any) => `${x.cancelled} cancelled, ${fmt(x.excess_delay_min / 60)} hours of delay`, id = (x: any) => String(P.indexOf(x));
  const low = P.reduce((m, x) => (x.cancelled < m.cancelled || (x.cancelled === m.cancelled && x.excess_delay_min < m.excess_delay_min) ? x : m)), dc = p.cancelled - low.cancelled, dd = (low.excess_delay_min - p.excess_delay_min) / 60;
  const say = !p.efficient ? 'Another plan here is at least as good on every goal and better on one.' : dc <= 0 ? 'This plan preserves the most scheduled flights, although overall waiting times may increase.' : `Compared with the plan that protects the most flights, this one cancels ${dc} more and saves ${fmt(dd)} hours of delay. That averages about ${fmt((dd * 60) / dc)} minutes per extra cancellation. It compares two whole plans, and does not mean that cancelling any one flight saves that much.`;
  return <div className="cols"><div><h3>How many flights should we protect?</h3><p>Each point is a different recovery plan. Moving left means fewer cancellations. Moving down means less additional delay. Select a point to see what that plan does.</p><Scatter xName="Flights cancelled" yName="Additional flight delay, hours" fy={v => fmt(v)} data={P.map(x => ({ x: x.cancelled, y: x.excess_delay_min / 60, name: id(x), color: 'var(--s3)', hollow: !x.efficient, tip: nm(x), text: 'Selected plan' }))} picked={id(p)} pick={n => set(Number(n))} />
    <p className="note keyline"><span><i style={{ background: 'var(--s3)', borderRadius: '50%' }} />Efficient plan<Info k="efficient" /></span><span><i style={{ border: '2px solid var(--s3)', borderRadius: '50%' }} />Another plan is better</span><span>Every point is a real solution checked in the simulator.</span></p></div>
    <div><h3>Set your priorities</h3>
      <label className="rng"><span>How strongly should the optimizer avoid cancellations?<Info k="cancel_penalty" /></span><input type="range" min={0} max={6} value={Math.floor(k / 3)} aria-valuetext={`One cancellation counts as ${p.cancel_price} minutes of delay`} onChange={e => set(Number(e.target.value) * 3 + (k % 3))} /><span className="ends"><em>Lower priority</em><small>1 cancellation = {p.cancel_price} delay minutes</small><em>Higher priority</em></span></label><p className="hint">A higher penalty keeps more flights operating, even if that increases delays.</p>
      <label className="rng"><span>How strongly should the optimizer avoid aircraft waiting for a runway?<Info k="queue_penalty" /></span><input type="range" min={0} max={2} value={k % 3} aria-valuetext={`One minute waiting counts as ${p.queue_price} minutes`} onChange={e => set(Math.floor(k / 3) * 3 + Number(e.target.value))} /><span className="ends"><em>Lower priority</em><small>1 waiting minute = {p.queue_price} delay minutes</small><em>Higher priority</em></span></label><p className="hint">Aircraft in line, on the ground or in the air, burn fuel. A higher priority keeps more of them at the gate instead.</p>
      <h3>The selected plan</h3><p>{say}</p>{was !== k && <Means title="What changed?" lines={changed(p, P[was], p.airborne_wait_min, P[was].airborne_wait_min)} />}<table><tbody><tr><th>Flights cancelled</th><td>{fmt(p.cancelled)} flights</td></tr><tr><th>Flights completed</th><td>{fmt(N - p.cancelled)} of {fmt(N)} flights</td></tr><tr><th>Additional flight delay<Info k="additional_delay" /></th><td>{fmt(p.excess_delay_min / 60)} h</td></tr><tr><th>Time spent waiting to land<Info k="airborne" /></th><td>{fmt(p.airborne_wait_min / 60)} h</td></tr><tr><th>Maximum aircraft waiting<Info k="max_waiting" /></th><td>{fmt(p.peak_queue)} aircraft</td></tr><tr><th>Airport queue back to normal<Info k="hub_queue_recovery" /></th><td>{hm(p.recovery_min)}</td></tr><tr><th>Combined disruption cost<Info k="cost" /></th><td>{fmt(p.delay_min + p.airborne_wait_min + 240 * p.cancelled)} delay minutes</td></tr></tbody></table><button onClick={() => set(DEF)} disabled={k === DEF}>Reset to default</button><p className="note">The combined cost always uses the standard prices (240 minutes per cancellation, circling counted twice), so plans stay comparable.</p></div></div>;
}
