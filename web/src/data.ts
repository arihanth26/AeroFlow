import { useEffect, useState } from 'react';

export type Flight = { id: string; o: string; d: string; s: number; b: number; p: number };
export type Kpis = Record<string, number>;
export type Solve = { now: number; flights: number; binaries: number; variables: number; constraints: number; seconds: number; objective: number; bound: number | null; gap: number; incumbent: boolean };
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
  no_disruption: { name: 'No disruption', short: 'Undisrupted', color: '#8a9bb8', what: 'The same flights with full runway capacity.' },
  original_fcfs: { name: 'Original schedule', short: 'Original', color: '#e76624', what: 'Every flight pushes back when ready and queues, first come, first served.' },
  ration_by_schedule: { name: 'Ration by schedule', short: 'Ration', color: '#338ced', what: 'Flights are held at the gate and given runway slots in schedule order.' },
  milp_historical: { name: 'Optimized plan', short: 'Optimized', color: '#00a888', what: 'An integer program holds or cancels flights, replanning every two hours.' },
  arrivals_first: { name: 'Arrivals first', short: 'Arrivals first', color: '#8a9bb8', what: 'Landings always go before takeoffs.' },
  greedy_downstream: { name: 'Greedy by later legs', short: 'Greedy', color: '#8a9bb8', what: 'Aircraft with the most flights left today go first.' },
  milp_once: { name: 'Optimized once', short: 'One plan', color: '#8a9bb8', what: 'The integer program, solved once and never revised.' },
  milp_no_forecast: { name: 'Optimized, no forecast', short: 'No forecast', color: '#8a9bb8', what: 'Assumes capacity returns at once.' },
  milp_persistence: { name: 'Optimized, persistence', short: 'Persistence', color: '#8a9bb8', what: 'Assumes the cut never ends.' },
  milp_stochastic: { name: 'Optimized over scenarios', short: 'Stochastic', color: '#8a9bb8', what: 'Plans against many possible end times.' },
  milp_cvar: { name: 'Optimized, risk averse', short: 'CVaR', color: '#8a9bb8', what: 'Plans against the worst tenth of end times.' },
  milp_oracle: { name: 'Perfect information', short: 'Oracle', color: '#8a9bb8', what: 'Knows the true end time. A benchmark, not a usable policy.' },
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
export const hm = (min: number) => { const h = Math.floor(min / 60), m = Math.round(min % 60); return h ? `${h} h ${m} min` : `${m} min`; };
export const clock = (sc: Scenario, t: number) => new Date(Date.parse(sc.start_utc + 'Z') + t * 6e4).toISOString().slice(11, 16) + ' UTC';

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
