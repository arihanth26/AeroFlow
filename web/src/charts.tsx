import { useId, useRef, useState, useLayoutEffect, type ReactNode } from 'react';
import { scaleLinear } from 'd3-scale';
import { fmt } from './data';
import type { Term } from './glossary';
import { Info } from './ui';

export function useWidth(): [React.RefObject<HTMLDivElement | null>, number] {
  const r = useRef<HTMLDivElement>(null), [w, set] = useState(600);
  useLayoutEffect(() => { const el = r.current!; const o = new ResizeObserver(() => set(Math.max(260, el.clientWidth))); o.observe(el); set(Math.max(260, el.clientWidth)); return () => o.disconnect(); }, []);
  return [r, w];
}
export type Series = { name: string; color: string; y: (number | null)[]; dash?: string };
type LP = { x: number[]; series: Series[]; h?: number; fx?: (v: number) => string; fy?: (v: number) => string; label: string; yName: string; cursor?: number; onCursor?: (x: number) => void; bands?: { from: number; to: number; text: string }[]; step?: boolean; zero?: boolean; ticks?: number[]; children?: ReactNode };
export function Lines({ x, series, h = 220, fx = v => fmt(v), fy = v => fmt(v), label, yName, cursor, onCursor, bands = [], step, ticks }: LP) {
  const [ref, w] = useWidth(), [hov, setHov] = useState<number | null>(null), L = 46, R = 12, T = 12, B = 26;
  const X = scaleLinear([x[0], x[x.length - 1]], [L, w - R]);
  const top = Math.max(1e-9, ...series.flatMap(s => s.y.map(v => v ?? 0)));
  const Y = scaleLinear([0, top], [h - B, T]).nice(4);
  const path = (y: (number | null)[]) => { let d = '', pen = false; y.forEach((v, i) => { if (v === null) { pen = false; return; } d += pen ? (step ? `H${X(x[i]).toFixed(1)}V${Y(v).toFixed(1)}` : `L${X(x[i]).toFixed(1)},${Y(v).toFixed(1)}`) : `M${X(x[i]).toFixed(1)},${Y(v).toFixed(1)}`; pen = true; }); return d; };
  const at = (e: React.PointerEvent<SVGSVGElement>) => { const v = X.invert(e.clientX - e.currentTarget.getBoundingClientRect().left); let b = 0; for (let i = 1; i < x.length; i++) if (Math.abs(x[i] - v) < Math.abs(x[b] - v)) b = i; return b; };
  const i = hov;
  return <figure className="chart" ref={ref}>
    {series.length > 1 && <Legend items={series} />}
    <div className="plot">
      <svg width={w} height={h} role="img" aria-label={label} onPointerMove={e => { const k = at(e); setHov(k); if (e.buttons && onCursor) onCursor(x[k]); }} onPointerDown={e => onCursor?.(x[at(e)])} onPointerLeave={() => setHov(null)} style={{ cursor: onCursor ? 'col-resize' : 'crosshair', touchAction: 'pan-y' }}>
        {bands.map(b => <g key={b.text}><rect x={X(b.from)} width={X(b.to) - X(b.from)} y={T} height={h - B - T} className="band" /><text x={X(b.from) + 5} y={T + 12} className="tick">{b.text}</text></g>)}
        {Y.ticks(4).map(v => <g key={v}><line x1={L} x2={w - R} y1={Y(v)} y2={Y(v)} className="grid" /><text x={L - 7} y={Y(v) + 4} textAnchor="end" className="tick">{fy(v)}</text></g>)}
        {(ticks ?? X.ticks(Math.min(7, w / 90))).map(v => <text key={v} x={X(v)} y={h - 7} textAnchor="middle" className="tick">{fx(v)}</text>)}
        {series.map(s => <path key={s.name} d={path(s.y)} fill="none" stroke={s.color} strokeWidth={2} strokeDasharray={s.dash} strokeLinejoin="round" />)}
        {cursor !== undefined && <line x1={X(cursor)} x2={X(cursor)} y1={T} y2={h - B} className="cursor" />}
        {i !== null && <g><line x1={X(x[i])} x2={X(x[i])} y1={T} y2={h - B} className="hair" />{series.map(s => s.y[i] !== null && <circle key={s.name} cx={X(x[i])} cy={Y(s.y[i]!)} r={4} fill={s.color} className="ring" />)}</g>}
      </svg>
      {i !== null && <div className="tip" style={{ left: Math.min(w - 190, Math.max(0, X(x[i]) + 12)), top: 6 }}><b>{fx(x[i])}</b>{series.map(s => <span key={s.name}><i style={{ background: s.color }} />{s.name}<em>{s.y[i] === null ? 'none' : fy(s.y[i]!)}</em></span>)}</div>}
    </div>
    <figcaption>{yName}</figcaption>
  </figure>;
}
export const Legend = ({ items }: { items: { name: string; color: string; dash?: string }[] }) => <div className="legend">{items.map(s => <span key={s.name}><i style={{ background: s.color }} />{s.name}</span>)}</div>;

export type Bar = { name: string; v: number; color?: string; note?: string; lo?: number; hi?: number; info?: Term };
export function Bars({ data, f = v => fmt(v), label, max }: { data: Bar[]; f?: (v: number) => string; label: string; max?: number }) {
  const top = max ?? Math.max(...data.map(d => Math.max(d.v, d.hi ?? 0)), 1e-9);
  return <div className="bars" role="img" aria-label={`${label}: ${data.map(d => `${d.name} ${f(d.v)}`).join(', ')}`}>
    {data.map(d => <div key={d.name} title={d.note}><span className="bn">{d.name}{d.info && <Info k={d.info} />}</span><span className="bt"><i style={{ width: `${Math.max(0, d.v / top) * 100}%`, background: d.color ?? 'var(--s2)' }} /></span><span className="bv">{f(d.v)}</span></div>)}
  </div>;
}
export type Dot = { x: number; y: number; name: string; color?: string; r?: number; lab?: boolean; text?: string; tip?: string; hollow?: boolean };
export function Scatter({ data, xName, yName, h = 320, fx = v => fmt(v), fy = v => fmt(v), pick, picked }: { data: Dot[]; xName: string; yName: string; h?: number; fx?: (v: number) => string; fy?: (v: number) => string; pick?: (n: string) => void; picked?: string }) {
  const [ref, w] = useWidth(), [hov, set] = useState<Dot | null>(null), id = useId(), L = 58, R = 18, T = 14, B = 42;
  const ext = (k: 'x' | 'y') => { const v = data.map(d => d[k]), a = Math.min(...v), b = Math.max(...v), p = (b - a) * .06 || 1; return [Math.max(a >= 0 ? 0 : -Infinity, a - p), b + p]; };
  const X = scaleLinear(ext('x'), [L, w - R]).nice(), Y = scaleLinear(ext('y'), [h - B, T]).nice();
  return <figure className="chart" ref={ref}><div className="plot"><svg width={w} height={h} role="group" aria-labelledby={id}>
    <title id={id}>{`${yName} against ${xName}`}</title>
    {Y.ticks(5).map(v => <g key={v}><line x1={L} x2={w - R} y1={Y(v)} y2={Y(v)} className="grid" /><text x={L - 7} y={Y(v) + 4} textAnchor="end" className="tick">{fy(v)}</text></g>)}
    {X.ticks(Math.min(6, w / 90)).map(v => <text key={v} x={X(v)} y={h - B + 17} textAnchor="middle" className="tick">{fx(v)}</text>)}
    <text x={(L + w - R) / 2} y={h - 5} textAnchor="middle" className="axis">{xName}</text>
    {data.map(d => <g key={d.name} onPointerEnter={() => set(d)} onPointerLeave={() => set(null)} onClick={() => pick?.(d.name)} tabIndex={pick ? 0 : undefined} role={pick ? 'button' : undefined} aria-label={pick ? d.tip ?? d.name : undefined} onKeyDown={e => e.key === 'Enter' && pick?.(d.name)} style={{ cursor: pick ? 'pointer' : 'default' }}>
      <circle cx={X(d.x)} cy={Y(d.y)} r={14} fill="transparent" /><circle cx={X(d.x)} cy={Y(d.y)} r={picked === d.name ? 8 : d.r ?? 5} fill={d.hollow ? 'var(--bg1)' : d.color ?? 'var(--s2)'} stroke={d.hollow ? d.color ?? 'var(--s2)' : 'var(--bg1)'} strokeWidth={2} />
      {(d.lab || picked === d.name) && <text x={X(d.x) + (X(d.x) > w - 80 ? -10 : 10)} textAnchor={X(d.x) > w - 80 ? 'end' : 'start'} y={Y(d.y) + 4} className="dl">{d.text ?? d.name}</text>}</g>)}
  </svg>{hov && <div className="tip" style={{ left: Math.min(w - 200, X(hov.x) + 14), top: Math.max(0, Y(hov.y) - 34) }}><b>{hov.name}</b><span>{hov.tip ?? `${fx(hov.x)}, ${fy(hov.y)}`}</span></div>}</div>
    <figcaption>{yName}</figcaption></figure>;
}
const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
export function Calendar({ v, unit }: { v: (number | null)[]; unit: string }) {
  const [h, set] = useState<number | null>(null), top = 40;
  return <div className="cal"><div className="calgrid" role="img" aria-label="Mean delay by weekday and local hour" onPointerLeave={() => set(null)}>
    {DAYS.map((d, i) => [<span key={d} className="cl">{d}</span>, ...Array.from({ length: 24 }, (_, k) => { const x = v[i * 24 + k]; return <i key={d + k} onPointerEnter={() => set(i * 24 + k)} style={{ background: x === null ? 'transparent' : `color-mix(in oklab, #f0b23c ${Math.min(100, (x / top) * 100)}%, #16233b)` }} />; })])}
    <span />{Array.from({ length: 24 }, (_, k) => <span key={k} className="ch">{k % 3 ? '' : k}</span>)}</div>
    <p className="note">{h === null ? `Darker is less delay, brighter is more, up to ${top} minutes. Empty cells have under 50 flights.` : `${DAYS[Math.floor(h / 24)]} ${h % 24}:00 local: ${v[h] === null ? 'too few flights' : `${v[h]} ${unit}`}`}</p></div>;
}
