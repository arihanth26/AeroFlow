import { useEffect, useState } from 'react';

export type Flight = { id: string; o: string; d: string; s: number; b: number; p: number };
export type Kpis = Record<string, number>;
export type Solve = { now: number; flights: number; binaries: number; variables: number; constraints: number; seconds: number; objective: number; bound: number | null; gap: number | null; solver_gap: number | null; incumbent: boolean };
export type PolicyRun = {
  asked_dep: (number | null)[]; dep: (number | null)[]; asked_arr: (number | null)[]; arr: (number | null)[];
  cancelled: number[]; queue5: number[]; kpis: Kpis; solves: Solve[];
};
export type Scenario = {
  id: string; title: string; hub: string; start_utc: string; disruption: [number, number]; factor: number; nominal: number;
  capacity: number[]; network_flights: number; flights: Flight[]; policies: Record<string, PolicyRun>; places: Record<string, [number, number]>;
};
export type Airport = {
  code: string; name: string; lat: number; lon: number; community: number; departures: number; mean_delay: number; cancel_rate: number; capacity: number;
  centrality: Record<string, number>; removal: { efficiency_loss: number; flight_share_lost: number };
};
export type Network = { airports: Record<string, Airport>; routes: [string, string, number][]; communities: string[][]; od: number[][]; codes: string[]; efficiency: number; edges: number; ranking: Record<string, string[]> };
export type Eda = any; export type Results = any; export type Cases = Record<string, any>;

export const POLICY: Record<string, { name: string; short: string; color: string; what: string }> = {
  no_disruption: { name: 'No disruption', short: 'Normal day', color: '#8a9bb8', what: 'The same flights with full runway capacity.' },
  original_fcfs: { name: 'Original schedule', short: 'Original', color: '#e76624', what: 'Every flight leaves the gate when ready and waits its turn. Nobody intervenes.' },
  ration_by_schedule: { name: 'Allocate slots by scheduled order', short: 'Scheduled order', color: '#338ced', what: 'Flights wait at the gate and get runway slots in timetable order.' },
  milp_historical: { name: 'Optimized plan', short: 'Optimized', color: '#00a888', what: 'Optimization using the expected disruption duration. It holds or cancels flights and replans every two hours.' },
  arrivals_first: { name: 'Landings before takeoffs', short: 'Landings first', color: '#8a9bb8', what: 'A simple rule at every airport. No planning.' },
  greedy_downstream: { name: 'Busiest aircraft first', short: 'Busiest first', color: '#8a9bb8', what: 'Aircraft with the most flights left today go first.' },
  milp_once: { name: 'Optimization, planned once', short: 'One plan', color: '#8a9bb8', what: 'Solved once at the start and never revised.' },
  milp_no_forecast: { name: 'Optimization, no forecast', short: 'No forecast', color: '#8a9bb8', what: 'Assumes capacity returns at once.' },
  milp_persistence: { name: 'Optimization, current conditions continue', short: 'Conditions continue', color: '#8a9bb8', what: 'Assumes the capacity cut never ends.' },
  milp_stochastic: { name: 'Optimization over many possible durations', short: 'Many durations', color: '#8a9bb8', what: 'Plans against many possible end times at once.' },
  milp_cvar: { name: 'Risk-averse optimization', short: 'Risk averse', color: '#8a9bb8', what: 'Plans against the worst tenth of possible end times.' },
  milp_oracle: { name: 'Perfect-information benchmark', short: 'Perfect information', color: '#8a9bb8', what: 'Knows the true end time. A benchmark, not a usable policy.' },
};

const cache = new Map<string, Promise<any>>();
export function load<T>(file: string): Promise<T> {
  if (!cache.has(file)) cache.set(file, fetch(`data/${file}.json`).then(r => {
    if (!r.ok) throw new Error(`Could not load ${file} (${r.status}). Reload the page to try again.`);
    return r.json();
  }).catch(e => { cache.delete(file); throw e; }));
  return cache.get(file)!;
}
export function useData<T>(file: string): { data?: T; error?: string } {
  const [s, set] = useState<{ file: string; data?: T; error?: string }>({ file });
  useEffect(() => { let on = true; load<T>(file).then(data => on && set({ file, data }), e => on && set({ file, error: e.message })); return () => { on = false; }; }, [file]);
  return s.file === file ? s : {};
}
export const fmt = (n: number, d = 0) => n.toLocaleString('en-US', { maximumFractionDigits: d, minimumFractionDigits: d });
/** Dollars in millions, with the sign in front. */
export const usd = (n: number, unit = 'M') => (n < 0 ? '-$' : '$') + fmt(Math.abs(n) / 1e6, 2) + unit;
export const hm = (min: number) => { const v = Math.round(min), h = Math.floor(v / 60), m = v % 60; return h && m ? `${h} h ${m} min` : h ? `${h} h` : `${m} min`; };
const ZONE: Record<string, [string, string]> = { atl: ['America/New_York', 'Atlanta'], ord: ['America/Chicago', 'Chicago'], dfw: ['America/Chicago', 'Dallas'], den: ['America/Denver', 'Denver'] };
export const city = (sc: Scenario) => ZONE[sc.id]?.[1] ?? sc.hub;
const local = (sc: Scenario, t: number, o: Intl.DateTimeFormatOptions) => new Intl.DateTimeFormat('en-GB', { timeZone: ZONE[sc.id]?.[0] ?? 'UTC', ...o }).format(Date.parse(sc.start_utc + 'Z') + t * 6e4);
/** Local time at the disrupted airport. Minutes after midnight are marked as the next day. */
export const clock = (sc: Scenario, t: number) => local(sc, t, { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }) + (local(sc, t, { day: 'numeric' }) !== local(sc, 0, { day: 'numeric' }) ? ' next day' : '');

export type Phase = 'cancelled' | 'scheduled' | 'held' | 'dep_queue' | 'airborne' | 'arr_queue' | 'landed';
/** State of flight i at minute t, read only from recorded simulation times. */
export function phase(sc: Scenario, p: PolicyRun, i: number, t: number, cx: Set<number>): Phase {
  const f = sc.flights[i];
  if (cx.has(i)) return t < f.s ? 'scheduled' : 'cancelled';
  const { asked_dep: ad, dep, asked_arr: aa, arr } = p;
  if (arr[i] !== null && t >= arr[i]!) return 'landed';
  if (aa[i] !== null && t >= aa[i]!) return 'arr_queue';
  if (dep[i] !== null && t >= dep[i]!) return 'airborne';
  if (ad[i] !== null && t >= ad[i]!) return 'dep_queue';
  return t >= f.s ? 'held' : 'scheduled';
}
