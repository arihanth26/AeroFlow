import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { clock, fmt, hm, phase, POLICY, useData, type PolicyRun, type Scenario } from './data';
import { Bars, Lines, Scatter } from './charts';
import { ReplayMap } from './map';
import { go, useQuery } from './route';

export const SCEN = [['atl', 'Atlanta, 60% cut'], ['ord', "Chicago O'Hare, 60% cut"], ['dfw', 'Dallas Fort Worth, 40% cut'], ['den', 'Denver, 90 min closure']];
const VIEWS = [['network', 'Network'], ['airport', 'Airport'], ['queues', 'Queues'], ['optimization', 'Optimization'], ['recovery', 'Recovery']];
const COMPARE = ['no_disruption', 'original_fcfs', 'ration_by_schedule', 'milp_historical'];
const END = 1140;
const THE: Record<string, string> = { no_disruption: 'the undisrupted day', original_fcfs: 'the original schedule', ration_by_schedule: 'ration by schedule', milp_historical: 'the optimized plan' };
const GUIDE: [number, string, string][] = [
  [150, 'network', 'A normal afternoon. Every aircraft is a scheduled flight from the real timetable, moved by the simulator.'],
  [200, 'queues', 'Runway capacity has just dropped. Watch both queues: the original schedule keeps sending aircraft to a runway that cannot serve them.'],
  [330, 'airport', 'Two and a half hours in. On the left, aircraft burn fuel in line and in the air. On the right, many wait at the gate instead.'],
  [420, 'network', 'Capacity is back, but delay has already travelled. Rings mark airports where late aircraft are now waiting.'],
  [600, 'recovery', 'Now compare the totals, including what the optimized plan gives up to get there.'],
];

export function usePlayer(t0: number, speed0 = 8) {
  const [t, setT] = useState(t0), [on, setOn] = useState(false), [speed, setSpeed] = useState(speed0), last = useRef(0);
  useEffect(() => { if (!on) return; let id = 0; last.current = 0;
    const f = (n: number) => { if (last.current) { const d = Math.min(100, n - last.current); setT(v => { const x = v + (d / 1000) * speed; if (x >= END) { setOn(false); return END; } return x; }); } last.current = n; id = requestAnimationFrame(f); };
    id = requestAnimationFrame(f); return () => cancelAnimationFrame(id); }, [on, speed]);
  return { t, setT, on, setOn, speed, setSpeed };
}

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
  const cap = sc.capacity[Math.min(95, Math.floor(t / 15))] * (run === sc.policies.no_disruption ? 0 : 1) || (run === sc.policies.no_disruption ? sc.nominal : 0);
  const col = (w: number) => (w >= 60 ? '#ff6b61' : w >= 20 ? '#f0b23c' : '#9fdbe6');
  const row = (l: number[], x: number, y: number, dx: number, cols: number, dy: number, from: (i: number) => number, rot: number) => l.slice(0, cols * 4).map((i, k) => <Plane key={i} x={x + dx * (k % cols)} y={y + dy * Math.floor(k / cols)} r={rot} c={col(t - from(i))} on={sel === i} click={() => pick(i)} name={n(i)} />);
  const more = (l: number[], m: number, x: number, y: number) => l.length > m && <text x={x} y={y} className="dl">{`and ${l.length - m} more`}</text>;
  return <svg viewBox="0 0 640 400" className="twin" role="group" aria-label={`${sc.hub} at ${clock(sc, t)}: ${s.arr.length} waiting to land, ${s.dep.length} waiting to depart, ${s.held.length} held at gates`}>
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
  </svg>;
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

function Optim({ sc, A, B, an, bn, sel, pick, t, info }: { sc: Scenario; A: PolicyRun; B: PolicyRun; an: string; bn: string; sel: number; pick: (i: number) => void; t: number; info: ReactNode }) {
  const d = useMemo(() => decisions(sc, A, B), [sc, A, B]), [kind, setKind] = useState<'cancel' | 'hold' | 'earlier'>('hold'), l = d.filter(x => x.kind === kind), S = B.solves.filter(s => s.incumbent);
  return <div className="cols"><div><h3>Inside the optimizer</h3><p>This compares two finished plans. It explains what changed, not the order in which the solver searched.</p>
    <div className="seg" role="group" aria-label="Type of change">{([['hold', 'Held longer'], ['cancel', 'Cancelled'], ['earlier', 'Arrive sooner']] as const).map(([k, n]) => <button key={k} aria-pressed={kind === k} onClick={() => setKind(k)}>{n} ({d.filter(x => x.kind === k).length})</button>)}</div>
    <ul className="declist">{l.slice(0, 12).map(x => <li key={x.i}><button className={sel === x.i ? 'on' : ''} onClick={() => pick(x.i)}><b>{sc.flights[x.i].id}</b> {sc.flights[x.i].o} to {sc.flights[x.i].d}<em>{kind === 'cancel' ? clock(sc, sc.flights[x.i].s) : hm(x.size)}</em></button></li>)}{!l.length && <li className="more">No flights in this group for this pair of plans.</li>}</ul></div>
    <div>{S.length ? <><h3>What the solver reported</h3><p>Each row is one replan of {bn}. The bound proves how far the plan could be from the best possible one, given the forecast.</p><div className="scrollx"><table><thead><tr><th>Replan at</th><th>Flights</th><th>Yes/no choices</th><th>Constraints</th><th>Cost</th><th>Bound</th><th>Gap</th><th>Seconds</th></tr></thead><tbody>{S.map(s => <tr key={s.now}><td>{clock(sc, s.now)}</td><td>{fmt(s.flights)}</td><td>{fmt(s.binaries)}</td><td>{fmt(s.constraints)}</td><td>{fmt(s.objective)}</td><td>{s.bound === null ? 'none' : fmt(s.bound)}</td><td>{fmt(s.gap * 100, 2)}%</td><td>{fmt(s.seconds, 2)}</td></tr>)}</tbody></table></div></> : <><h3>No solver here</h3><p>{bn} follows a rule rather than an optimization. Choose “Optimized plan” on the right to see solver output.</p></>}
      {sel >= 0 && <><h3>Follow this aircraft</h3><Gantt {...{ sc, A, B, an, bn, t }} i={sel} />{info}</>}</div></div>;
}

const KP: [string, string, (n: number) => string][] = [['excess_delay_min', 'Extra delay from the disruption', n => `${fmt(n / 60)} h`], ['cancelled', 'Flights cancelled', n => fmt(n)], ['airborne_wait_min', 'Time circling before landing', n => `${fmt(n / 60)} h`], ['peak_queue', 'Longest hub queue', n => `${fmt(n)} aircraft`], ['recovery_min', 'Hub queue back to normal', hm], ['p95_delay', 'Delay of the worst 5% of flights, at least', n => hm(n)], ['cost_min', 'Total cost, in delay minutes', n => fmt(n)]];
function Recovery({ sc, a, b, t }: { sc: Scenario; a: string; b: string; t: number }) {
  const show = COMPARE.filter(k => sc.policies[k]), base = sc.policies.no_disruption.kpis.cost_min;
  const best = show.filter(k => k !== 'no_disruption').sort((x, y) => sc.policies[x].kpis.cost_min - sc.policies[y].kpis.cost_min)[0];
  const cum = useMemo(() => Object.fromEntries([a, b].map(k => { const r = sc.policies[k], g = Array(229).fill(0); sc.flights.forEach((f, i) => { if (r.arr[i] !== null) { const d = Math.max(0, r.arr[i]! - f.s - f.b); g[Math.min(228, Math.ceil(r.arr[i]! / 5))] += d / 60; } }); let c = 0; return [k, g.map(v => (c += v))]; })), [sc, a, b]);
  return <div><p className="lead">{best === 'milp_historical' ? `In this scenario the optimized plan has the lowest total cost. It gets there partly by cancelling ${sc.policies.milp_historical.kpis.cancelled} flights.` : `In this scenario the optimized plan does not win: “${POLICY[best].name}” costs less. The optimizer planned for a cut of about four hours, capacity came back after ${hm(sc.disruption[1] - sc.disruption[0])}, and its ${sc.policies.milp_historical.kpis.cancelled} cancellations could not be undone.`}</p>
    <div className="scrollx"><table className="kp"><thead><tr><th>One simulated day, same random draws</th>{show.map(k => <th key={k} className={k === a || k === b ? 'hl' : ''}><i style={{ background: POLICY[k].color }} />{POLICY[k].name}</th>)}</tr></thead><tbody>{KP.map(([k, n, f]) => { const v = show.map(p => sc.policies[p].kpis[k]), m = Math.min(...v.slice(1)); return <tr key={k}><th>{n}</th>{v.map((x, i) => <td key={i} className={i && x === m ? 'best' : ''}>{f(x)}</td>)}</tr>; })}</tbody></table></div>
    <div className="cols"><div><h3>Where the extra cost comes from</h3><p>Cost above the undisrupted day. Cancellations count as 240 minutes and circling counts double. Both prices are assumptions.</p>{show.slice(1).map(p => { const k = sc.policies[p].kpis, z = sc.policies.no_disruption.kpis, tot = k.cost_min - base; return <div key={p} className="water"><b>{POLICY[p].name}<em>{fmt(tot)} min</em></b><Bars label={POLICY[p].name} max={90000} data={[{ name: 'Late arrivals', v: Math.max(0, k.delay_min - z.delay_min) }, { name: 'Circling', v: Math.max(0, k.airborne_wait_min - z.airborne_wait_min) }, { name: 'Cancellations', v: k.cancelled * 240 }].map(d => ({ ...d, color: POLICY[p].color }))} /></div>; })}</div>
      <div><h3>Delay piling up</h3><p>Late arrivals added up over the day, for hub flights and the later legs of those aircraft.</p><Lines label="Cumulative arrival delay" yName="Hours of arrival delay so far" x={cum[a].map((_: number, i: number) => i * 5)} fx={m => clock(sc, m).slice(0, 5)} cursor={t} ticks={[180, 360, 540, 720, 900, 1080]} series={[...new Set([a, b])].map(k => ({ name: POLICY[k].name, color: POLICY[k].color, y: cum[k] }))} /></div></div></div>;
}

function Details({ sc, A, B, a, b, i, t, close, inline }: { inline?: boolean; sc: Scenario; A: PolicyRun; B: PolicyRun; a: string; b: string; i: number; t: number; close: () => void }) {
  const f = sc.flights[i], names: Record<string, string> = { cancelled: 'Cancelled', scheduled: 'Not due yet', held: 'Late at the gate', dep_queue: 'Lined up to depart', airborne: 'In the air', arr_queue: 'Waiting to land', landed: 'Landed' };
  const c = (r: PolicyRun, k: string) => { const x = r.cancelled.includes(i); return <tr><th><i style={{ background: POLICY[k].color }} />{POLICY[k].short}</th><td>{names[phase(sc, r, i, t, new Set(r.cancelled))]}</td><td>{x || r.dep[i] === null ? 'none' : clock(sc, r.dep[i]!).slice(0, 5)}</td><td>{x || r.arr[i] === null ? 'none' : clock(sc, r.arr[i]!).slice(0, 5)}</td><td>{x || r.arr[i] === null ? 'none' : hm(Math.max(0, r.arr[i]! - f.s - f.b))}</td></tr>; };
  return <aside className={inline ? "detail inline" : "detail"} aria-live="polite"><button className="x" onClick={close} aria-label="Close flight details">Close</button><h3>{f.id}, {f.o} to {f.d}</h3><p>Timetable: leaves {clock(sc, f.s)}, arrives {clock(sc, f.s + f.b)}.</p><div className="scrollx"><table><thead><tr><th>Plan</th><th>Now</th><th>Leaves</th><th>Lands</th><th>Late by</th></tr></thead><tbody>{c(A, a)}{b !== a && c(B, b)}</tbody></table></div>{a !== b && a !== 'no_disruption' && <p>{explain(sc, A, B, i, THE[a], THE[b])}</p>}</aside>;
}

export function Lab() {
  const q = useQuery(), s = SCEN.some(x => x[0] === q.s) ? q.s! : 'atl', { data: sc, error } = useData<Scenario>(`scenarios/${s}`);
  const a = COMPARE.includes(q.a ?? '') ? q.a! : 'original_fcfs', b = COMPARE.includes(q.b ?? '') ? q.b! : 'milp_historical', view = VIEWS.some(v => v[0] === q.v) ? q.v! : 'network';
  const pl = usePlayer(Math.min(END, Math.max(0, Number(q.t) || 240))), [sel, setSel] = useState(-1), [step, setStep] = useState(-1), [copied, setCopied] = useState(false);
  const set = (o: Record<string, string>) => go('lab', { s, a, b, v: view, t: String(Math.round(pl.t)), ...o }, true);
  useEffect(() => { setSel(-1); }, [s]);
  useEffect(() => { const v = Number(q.t); if (q.t && v >= 0 && Math.round(pl.t) !== v) pl.setT(Math.min(END, v)); }, [q.t]);
  const guide = (k: number) => { if (k >= GUIDE.length) { setStep(-1); return; } setStep(k); pl.setOn(false); pl.setT(GUIDE[k][0]); go('lab', { s, a: 'original_fcfs', b: 'milp_historical', v: GUIDE[k][1], t: String(GUIDE[k][0]) }, true); };
  if (error) return <p className="err">{error}</p>; if (!sc) return <p className="wait">Loading the simulated day…</p>;
  const A = sc.policies[a], B = sc.policies[b], t = pl.t, pick = (i: number) => setSel(i), x5 = A.queue5.slice(0, 229).map((_, i) => i * 5), two = a === b ? [[a, A] as const] : [[a, A] as const, [b, B] as const];
  const mark = [{ from: sc.disruption[0], to: sc.disruption[1], text: 'Capacity cut' }];
  const info = sel >= 0 && sc.flights[sel] ? <Details {...{ sc, A, B, a, b, t }} i={sel} close={() => setSel(-1)} inline={view === 'optimization'} /> : null;
  const head = (k: string, r: PolicyRun) => <h3 className="ph"><i style={{ background: POLICY[k].color }} />{POLICY[k].name}<em>hub queue {r.queue5[Math.min(287, Math.floor(t / 5))]}</em></h3>;
  return <section className="lab">
    <div className="labhead"><div><h1>Disruption Lab</h1><p>{sc.title}, starting {clock(sc, sc.disruption[0])} on 14 June 2024. Real timetable, simulated operations. The cut itself is an assumed test, not a historical event.</p></div>
      <div className="acts"><button className="pri" onClick={() => guide(0)}>Guide me</button><button onClick={() => { set({}); navigator.clipboard?.writeText(location.href).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1800); }, () => {}); }}>{copied ? 'Link copied' : 'Copy link'}</button></div></div>
    {step >= 0 && <div className="guide" role="status"><p><b>Step {step + 1} of {GUIDE.length}.</b> {GUIDE[step][2]}</p><button className="pri" onClick={() => guide(step + 1)}>{step + 1 === GUIDE.length ? 'Finish' : 'Next'}</button><button onClick={() => setStep(-1)}>Explore freely</button></div>}
    <div className="controls"><label>Disruption<select value={s} onChange={e => set({ s: e.target.value })}>{SCEN.map(([k, n]) => <option key={k} value={k}>{n}</option>)}</select></label>
      <label>Compare<select value={a} onChange={e => set({ a: e.target.value })}>{COMPARE.map(k => <option key={k} value={k}>{POLICY[k].name}</option>)}</select></label><label>with<select value={b} onChange={e => set({ b: e.target.value })}>{COMPARE.map(k => <option key={k} value={k}>{POLICY[k].name}</option>)}</select></label>
      <div className="seg views" role="tablist" aria-label="View">{VIEWS.map(([k, n]) => <button key={k} role="tab" aria-selected={view === k} aria-pressed={view === k} onClick={() => set({ v: k })}>{n}</button>)}</div></div>
    <div className="player"><button className="play" onClick={() => { if (t >= END) pl.setT(0); pl.setOn(!pl.on); }} aria-label={pl.on ? 'Pause' : 'Play'}>{pl.on ? 'Pause' : 'Play'}</button><button onClick={() => pl.setT(v => Math.max(0, v - 15))} aria-label="Back 15 minutes">−15</button><button onClick={() => pl.setT(v => Math.min(END, v + 15))} aria-label="Forward 15 minutes">+15</button><button onClick={() => { pl.setOn(false); pl.setT(0); }}>Restart</button>
      <div className="track"><div className="cutband" style={{ left: `${(sc.disruption[0] / END) * 100}%`, width: `${((sc.disruption[1] - sc.disruption[0]) / END) * 100}%` }} /><input type="range" min={0} max={END} step={1} value={t} onChange={e => pl.setT(Number(e.target.value))} aria-label="Time of day" aria-valuetext={clock(sc, t)} /></div>
      <output>{clock(sc, t)}</output><label className="spd">Speed<select value={pl.speed} onChange={e => pl.setSpeed(Number(e.target.value))}>{[2, 8, 20, 60].map(v => <option key={v} value={v}>{v} min/s</option>)}</select></label></div>
    {view === 'network' && <><div className={two.length > 1 ? 'pair' : ''}>{two.map(([k, r]) => <div key={k}>{head(k, r)}<ReplayMap sc={sc} run={r} t={t} sel={sel} pick={pick} label={`${POLICY[k].name} at ${clock(sc, t)}`} /></div>)}</div><p className="note keyline"><span><i style={{ background: '#9fdbe6' }} />On time or under 15 min late</span><span><i style={{ background: '#f0b23c' }} />15 to 60 min late</span><span><i style={{ background: '#ff6b61' }} />Over an hour late</span><span>Rings count aircraft waiting. Select an aircraft for details. Shown: {fmt(sc.flights.length)} hub flights and later legs, out of {fmt(sc.network_flights)} simulated.</span></p></>}
    {view === 'airport' && <><div className={two.length > 1 ? 'pair' : ''}>{two.map(([k, r]) => <div key={k}>{head(k, r)}<AirportView sc={sc} run={r} t={t} sel={sel} pick={pick} /></div>)}</div><p className="note">Operational schematic. It shows modeled queues at {sc.hub} and does not depict the airport's real runway layout.</p></>}
    {view === 'queues' && <><Lines label="Hub queue by plan" yName={`Aircraft waiting for a runway at ${sc.hub}`} x={x5} fx={m => clock(sc, m).slice(0, 5)} cursor={t} onCursor={m => pl.setT(m)} ticks={[180, 360, 540, 720, 900, 1080]} bands={mark} series={[...new Set(['no_disruption', a, b])].map(k => ({ name: POLICY[k].name, color: POLICY[k].color, y: sc.policies[k].queue5.slice(0, 229), dash: k === 'no_disruption' ? '4 4' : undefined }))} /><div className={two.length > 1 ? 'pair' : ''}>{two.map(([k, r]) => <div key={k}>{head(k, r)}<Strips sc={sc} run={r} t={t} sel={sel} pick={pick} /></div>)}</div></>}
    {view === 'optimization' && <Optim {...{ sc, A, B, sel, pick, t }} an={POLICY[a].name} bn={POLICY[b].name} info={info} />}
    {view === 'recovery' && <Recovery {...{ sc, a, b, t }} />}
    {view !== 'optimization' && info}
  </section>;
}

export function Pareto() {
  const { data } = useData<any>('pareto'), [k, set] = useState(10); if (!data) return null;
  const P = data.points as any[], p = P[k], nm = (x: any) => `${x.cancel_price}/${x.queue_price}`;
  return <div className="cols"><div><Scatter xName="Flights cancelled" yName="Extra delay from the disruption, hours" fy={v => fmt(v)} data={P.map(x => ({ x: x.cancelled, y: x.excess_delay_min / 60, name: nm(x), color: 'var(--s3)', hollow: !x.efficient, tip: `${x.cancelled} cancelled, ${fmt(x.excess_delay_min / 60)} h extra delay` }))} picked={nm(p)} pick={n => set(P.findIndex(x => nm(x) === n))} /><p className="note">Filled points are efficient: no other plan is at least as good on delay, cancellations and circling together. Every point is a real solve, checked in the simulator. Nothing is interpolated.</p></div>
    <div><h3>Set what matters</h3><label className="rng">A cancellation costs as much as <b>{p.cancel_price} minutes</b> of delay<input type="range" min={0} max={6} value={Math.floor(k / 3)} onChange={e => set(Number(e.target.value) * 3 + (k % 3))} /></label><label className="rng">Each minute in a runway queue costs <b>{p.queue_price} minutes</b><input type="range" min={0} max={2} value={k % 3} onChange={e => set(Math.floor(k / 3) * 3 + Number(e.target.value))} /></label>
      <table><tbody><tr><th>Extra delay</th><td>{fmt(p.excess_delay_min / 60)} h</td></tr><tr><th>Cancelled</th><td>{fmt(p.cancelled)}</td></tr><tr><th>Circling</th><td>{fmt(p.airborne_wait_min / 60)} h</td></tr><tr><th>Longest queue</th><td>{fmt(p.peak_queue)} aircraft</td></tr><tr><th>Hub back to normal</th><td>{hm(p.recovery_min)}</td></tr><tr><th>Efficient</th><td>{p.efficient ? 'Yes' : 'No, another plan beats it'}</td></tr></tbody></table><p>Making cancellations dearer keeps more flights alive, but they all compete for the same slots, so everyone waits longer.</p></div></div>;
}
