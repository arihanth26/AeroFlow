import { useEffect, useMemo, useRef } from 'react';
import { geoAlbersUsa, geoInterpolate, geoPath } from 'd3-geo';
import { feature, mesh } from 'topojson-client';
import us from 'us-atlas/states-10m.json';
import { phase, type Airport, type PolicyRun, type Scenario } from './data';
import { useWidth } from './charts';

const topo = us as any, land = feature(topo, topo.objects.nation) as any, borders = mesh(topo, topo.objects.states, (a: any, b: any) => a !== b);
const useProj = (w: number, h: number) => useMemo(() => geoAlbersUsa().fitExtent([[8, 8], [w - 8, h - 8]], land), [w, h]);
function base(c: CanvasRenderingContext2D, proj: any) {
  const p = geoPath(proj, c);
  c.beginPath(); p(land); c.fillStyle = '#111d33'; c.fill(); c.strokeStyle = '#33486b'; c.lineWidth = 1; c.stroke();
  c.beginPath(); p(borders); c.strokeStyle = '#1f3050'; c.lineWidth = .7; c.stroke();
}
function setup(cv: HTMLCanvasElement, w: number, h: number) {
  const r = Math.min(2, devicePixelRatio || 1);
  if (cv.width !== Math.round(w * r) || cv.height !== Math.round(h * r)) { cv.width = Math.round(w * r); cv.height = Math.round(h * r); }
  const c = cv.getContext('2d')!; c.setTransform(r, 0, 0, r, 0, 0); return c;
}
export const lateColor = (m: number) => (m >= 60 ? '#ff6b61' : m >= 15 ? '#f0b23c' : '#9fdbe6');

/** Replay map. Every aircraft position comes from recorded simulated departure and arrival times. */
export function ReplayMap({ sc, run, t, h: hh, pick, sel, label }: { sc: Scenario; run: PolicyRun; t: number; h?: number; pick?: (i: number) => void; sel?: number; label: string }) {
  const [ref, w] = useWidth(), h = hh ?? Math.round(w * .6), cv = useRef<HTMLCanvasElement>(null), bg = useRef<HTMLCanvasElement | null>(null), hits = useRef<[number, number, number][]>([]);
  const proj = useProj(w, h), cx = useMemo(() => new Set(run.cancelled), [run]);
  const geo = useMemo(() => sc.flights.map(f => { const a = sc.places[f.o], b = sc.places[f.d]; return geoInterpolate([a[1], a[0]], [b[1], b[0]]); }), [sc]);
  useEffect(() => { const b = document.createElement('canvas'); base(setup(b, w, h), proj); bg.current = b; }, [w, h, proj]);
  useEffect(() => {
    if (!cv.current || !bg.current) return;
    const c = setup(cv.current, w, h); c.clearRect(0, 0, w, h); c.drawImage(bg.current, 0, 0, w, h);
    const wait: Record<string, number> = {}; hits.current = [];
    const S = Math.max(.7, Math.min(1.15, w / 900));
    sc.flights.forEach((f, i) => {
      const ph = phase(sc, run, i, t, cx);
      if (ph === 'held' || ph === 'dep_queue') wait[f.o] = (wait[f.o] ?? 0) + 1;
      if (ph === 'arr_queue') wait[f.d] = (wait[f.d] ?? 0) + 1;
      if (ph !== 'airborne') return;
      const u = Math.min(.985, (t - run.dep[i]!) / f.b), p = proj(geo[i](u)), q = proj(geo[i](Math.min(1, u + .015)));
      if (!p || !q) return;
      const hub = f.o === sc.hub || f.d === sc.hub, late = run.dep[i]! - f.s;
      if (i === sel) { c.beginPath(); for (let k = 0; k <= 30; k++) { const z = proj(geo[i](k / 30)); if (z) k ? c.lineTo(z[0], z[1]) : c.moveTo(z[0], z[1]); } c.strokeStyle = '#eaf1fb'; c.lineWidth = 1.2; c.stroke(); }
      c.save(); c.translate(p[0], p[1]); c.rotate(Math.atan2(q[1] - p[1], q[0] - p[0])); c.scale(S * (i === sel ? 1.8 : 1), S * (i === sel ? 1.8 : 1));
      c.globalAlpha = hub || late >= 15 ? 1 : .5; c.fillStyle = lateColor(late);
      c.beginPath(); c.moveTo(6, 0); c.lineTo(1, 1); c.lineTo(-1.500, 5); c.lineTo(-2.800, 5); c.lineTo(-1.500, .9); c.lineTo(-4.500, .7); c.lineTo(-5.500, 2.200); c.lineTo(-6, 2.200); c.lineTo(-5.500, 0);
      c.lineTo(-6, -2.200); c.lineTo(-5.500, -2.200); c.lineTo(-4.500, -.7); c.lineTo(-1.500, -.9); c.lineTo(-2.800, -5); c.lineTo(-1.500, -5); c.lineTo(1, -1); c.closePath(); c.fill(); c.restore();
      hits.current.push([p[0], p[1], i]);
    });
    c.font = '600 12px "IBM Plex Sans Condensed"'; c.textBaseline = 'middle';
    for (const [code, [la, lo]] of Object.entries(sc.places)) {
      const p = proj([lo, la]); if (!p) continue; const n = wait[code] ?? 0, hub = code === sc.hub;
      if (n > 1) { c.beginPath(); c.arc(p[0], p[1], 2 + Math.sqrt(n) * 2.600 * S, 0, 7); c.fillStyle = hub ? 'rgba(255,107,97,.28)' : 'rgba(240,178,60,.25)'; c.fill(); c.strokeStyle = hub ? '#ff6b61' : '#f0b23c'; c.lineWidth = 1.2; c.stroke(); }
      c.beginPath(); c.arc(p[0], p[1], hub ? 3.500 : 1.600, 0, 7); c.fillStyle = hub ? '#fff' : '#7f93b5'; c.fill();
      if (hub || n >= 9) { c.fillStyle = '#eaf1fb'; c.fillText(n > 1 ? `${code} ${n}` : code, p[0] + 7 + Math.sqrt(n) * 2.600 * S, p[1]); }
    }
  }, [sc, run, t, w, h, proj, geo, cx, sel]);
  return <div ref={ref} className="map"><canvas ref={cv} style={{ width: w, height: h, cursor: pick ? 'pointer' : 'default' }} role="img" aria-label={label}
    onClick={e => { if (!pick) return; const r = e.currentTarget.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top; let b = -1, d = 196; for (const [a, z, i] of hits.current) { const q = (a - x) ** 2 + (z - y) ** 2; if (q < d) { d = q; b = i; } } if (b >= 0) pick(b); }} /></div>;
}

/** Observed network: routes from flight counts, nodes from observed or computed airport measures. */
export function NetMap({ airports, routes, value, color, removed, sel, pick, h: hh }: { airports: Airport[]; routes: [string, string, number][]; value: (a: Airport) => number; color: (a: Airport) => string; removed: Set<string>; sel?: string; pick: (c: string) => void; h?: number }) {
  const [ref, w] = useWidth(), h = hh ?? Math.round(w * .6), proj = useProj(w, h), path = useMemo(() => geoPath(proj), [proj]);
  const by = useMemo(() => Object.fromEntries(airports.map(a => [a.code, a])), [airports]), top = Math.max(...airports.map(value), 1e-9), mr = Math.max(...routes.map(r => r[2]), 1);
  return <div ref={ref} className="map"><svg width={w} height={h} role="group" aria-label="US airport network">
    <path d={path(land) ?? ''} fill="#111d33" stroke="#33486b" /><path d={path(borders as any) ?? ''} fill="none" stroke="#1f3050" strokeWidth={.7} />
    {routes.map(([a, b, n]) => { if (removed.has(a) || removed.has(b) || (sel && a !== sel && b !== sel)) return null; const d = path({ type: 'LineString', coordinates: [[by[a].lon, by[a].lat], [by[b].lon, by[b].lat]] } as any); return d && <path key={a + b} d={d} fill="none" stroke="#6f8bb8" strokeWidth={.5 + (n / mr) * 3} opacity={sel ? .75 : .32} />; })}
    {airports.map(a => { const p = proj([a.lon, a.lat]); if (!p) return null; const off = removed.has(a.code), r = 3 + Math.sqrt(value(a) / top) * 11; return <g key={a.code} transform={`translate(${p[0]},${p[1]})`} onClick={() => pick(a.code)} onKeyDown={e => e.key === 'Enter' && pick(a.code)} tabIndex={0} role="button" aria-pressed={sel === a.code} aria-label={a.name} style={{ cursor: 'pointer' }}>
      <title>{a.name}</title><circle r={Math.max(12, r)} fill="transparent" /><circle r={r} fill={off ? 'none' : color(a)} stroke={sel === a.code ? '#fff' : off ? '#ff6b61' : '#0d1628'} strokeWidth={sel === a.code || off ? 2 : 1.500} strokeDasharray={off ? '3 2' : undefined} />{(value(a) / top > .42 || sel === a.code) && <text x={r + 3} y={4} className="dl">{a.code}</text>}</g>; })}
  </svg></div>;
}
