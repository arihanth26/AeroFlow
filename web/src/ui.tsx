import { useEffect, useId, useLayoutEffect, useReducer, useRef, useState, type KeyboardEvent, type ReactNode } from 'react';
import { Info as InfoIcon, Pause, Play, RotateCcw, RotateCw } from 'lucide-react';
import { TERMS, type Term } from './glossary';
import { InlineMath, type Eq } from './math';
import { buttonFor, clampLabel, reduce } from './playback';

/** A small "i" beside a term. `text` replaces the glossary wording when it must quote current results. Opens on hover, focus, click or touch. Closes on Escape or a click elsewhere. */
export function Info({ k, text: own }: { k: Term; text?: string }) {
  const [open, set] = useState(false), [pin, setPin] = useState(false), id = useId(), box = useRef<HTMLSpanElement>(null), tip = useRef<HTMLSpanElement>(null), [name, text, eq] = TERMS[k] as unknown as [string, string, Eq?];
  const [pos, setPos] = useState({ left: 0, top: 0 });
  useLayoutEffect(() => { if (!open) return; const place = () => { const b = box.current!.getBoundingClientRect(), t = tip.current!.getBoundingClientRect(), W = document.documentElement.clientWidth; setPos({ left: Math.max(8, Math.min(W - t.width - 8, b.left + b.width / 2 - t.width / 2)), top: b.top - t.height - 8 < 60 ? b.bottom + 8 : b.top - t.height - 8 }); };
    place(); addEventListener('scroll', place, true); addEventListener('resize', place); return () => { removeEventListener('scroll', place, true); removeEventListener('resize', place); }; }, [open]);
  useEffect(() => { if (!open) return; const out = (e: Event) => { if (!box.current?.contains(e.target as Node)) { set(false); setPin(false); } }, esc = (e: globalThis.KeyboardEvent) => { if (e.key === 'Escape') { set(false); setPin(false); } };
    addEventListener('pointerdown', out); addEventListener('keydown', esc); return () => { removeEventListener('pointerdown', out); removeEventListener('keydown', esc); }; }, [open]);
  return <span className="info" ref={box} onPointerEnter={e => e.pointerType === 'mouse' && set(true)} onPointerLeave={e => e.pointerType === 'mouse' && !pin && set(false)}>
    <button type="button" aria-label={`What does “${name}” mean?`} aria-describedby={open ? id : undefined} aria-expanded={open} onFocus={e => e.currentTarget.matches(':focus-visible') && set(true)} onBlur={() => { set(false); setPin(false); }} onClick={e => { e.preventDefault(); e.stopPropagation(); setPin(!pin); set(!pin); }}><InfoIcon size={15} aria-hidden /></button>
    {open && <span role="tooltip" id={id} ref={tip} className="infotip" style={pos}><b>{name}</b>{own ?? text}{eq && <span className="tipeq"><InlineMath x={eq} /></span>}</span>}</span>;
}

/** One animation loop per player. The loop exists only while the state is "playing". */
export function usePlayer(t0: number, end: number, speed0 = 8) {
  const [s, act] = useReducer(reduce, { t: t0, end, mode: t0 >= end ? 'done' : t0 > 0 ? 'paused' : 'ready' }), [speed, setSpeed] = useState(speed0);
  useEffect(() => { if (s.mode !== 'playing') return; let id = 0, last = 0;
    const f = (n: number) => { if (last) act({ do: 'tick', by: (Math.min(100, n - last) / 1000) * speed }); last = n; id = requestAnimationFrame(f); };
    id = requestAnimationFrame(f); return () => cancelAnimationFrame(id); }, [s.mode, speed]);
  return { ...s, act, speed, setSpeed };
}
export type Player = ReturnType<typeof usePlayer>;

export function PlayButton({ p, noun }: { p: Pick<Player, 'mode' | 'act'>; noun?: string }) {
  const n = buttonFor(p.mode, noun), I = p.mode === 'playing' ? Pause : p.mode === 'done' ? RotateCcw : Play;
  return <button type="button" className="ib play" data-mode={p.mode} data-tip={n} aria-label={n} onClick={() => p.act({ do: 'toggle' })}><I size={22} fill={p.mode === 'done' ? 'none' : 'currentColor'} strokeWidth={p.mode === 'done' ? 2.25 : 1} aria-hidden /></button>;
}
const Skip = ({ by, p }: { by: number; p: Player }) => { const n = by < 0 ? `Back ${-by} simulated minutes` : `Forward ${by} simulated minutes`, I = by < 0 ? RotateCcw : RotateCw;
  return <button type="button" className="ib skip15" data-tip={n} aria-label={n} onClick={() => p.act({ do: 'step', by })}><I size={30} strokeWidth={1.6} aria-hidden /><span aria-hidden>{Math.abs(by)}</span></button>; };

export type Mark = { t: number; name: string; tip: string; color: string };
/** The time slider. A label with the current time rides above the thumb and never leaves the track. */
export function Timeline({ p, label, ticks = [], marks = [], band }: { p: Player; label: (t: number) => string; ticks?: { t: number; name: string }[]; marks?: Mark[]; band?: [number, number] }) {
  const box = useRef<HTMLDivElement>(null), tag = useRef<HTMLSpanElement>(null), [W, setW] = useState(0), [w, setw] = useState(0), T = 16;
  useLayoutEffect(() => { const o = new ResizeObserver(() => { setW(box.current?.clientWidth ?? 0); setw(tag.current?.offsetWidth ?? 0); }); o.observe(box.current!); o.observe(tag.current!); return () => o.disconnect(); }, []);
  const X = (t: number) => T / 2 + (t / p.end) * (W - T), x = X(p.t), left = clampLabel(x, w, W), pc = (t: number) => ({ left: X(t) });
  // Markers closer than their own width are set side by side, in time order.
  const placed = [...marks].sort((a, b) => a.t - b.t).reduce<(Mark & { x: number })[]>((l, m) => [...l, { ...m, x: Math.max(X(m.t), l.length ? l[l.length - 1].x + 12 : 0) }], []);
  return <div className="timeline" ref={box}>
    <span className="stamp" ref={tag} style={{ transform: `translateX(${left}px)`, ['--p' as string]: `${Math.min(w - 8, Math.max(8, x - left))}px` }} aria-hidden>{label(p.t)}</span>
    <div className="rail"><i style={{ width: x }} />{band && <b className="cut" style={{ left: X(band[0]), width: X(band[1]) - X(band[0]) }} />}</div>
    <input type="range" min={0} max={p.end} step={1} value={p.t} onChange={e => p.act({ do: 'seek', t: Number(e.target.value) })} aria-label="Simulation time" aria-valuetext={label(p.t)} />
    <div className="marks">{placed.map(m => <button key={m.name} type="button" className="mk" style={{ left: m.x, ['--c' as string]: m.color }} data-tip={m.tip} aria-label={`Go to ${m.name}. ${m.tip}`} onClick={() => p.act({ do: 'seek', t: m.t })} />)}</div>
    <div className="tks" aria-hidden>{ticks.map(k => <span key={k.t} style={pc(k.t)}>{k.name}</span>)}</div></div>;
}

export function Controls({ p, skip = 15, children, ...line }: { p: Player; skip?: number; children?: ReactNode } & Omit<Parameters<typeof Timeline>[0], 'p'>) {
  const key = (e: KeyboardEvent) => { const el = e.target as HTMLElement; if (e.ctrlKey || e.metaKey || e.altKey || el.tagName === 'SELECT') return;
    if ((e.key === ' ' || e.key === 'k') && el.tagName !== 'BUTTON') { e.preventDefault(); p.act({ do: 'toggle' }); } else if (e.key === 'j') p.act({ do: 'step', by: -skip }); else if (e.key === 'l') p.act({ do: 'step', by: skip }); };
  return <div className="player" role="group" aria-label="Playback" onKeyDown={key}><PlayButton p={p} /><Skip by={-skip} p={p} /><Skip by={skip} p={p} /><Timeline p={p} {...line} />{children}</div>;
}

/** Reads the current result back in plain words. Every sentence is computed from the data on screen. */
export const Means = ({ title = 'What this means', lines, children }: { title?: string; lines?: string[]; children?: ReactNode }) => <div className="means" aria-live="polite"><h4>{title}</h4>{lines && <p>{lines.join(' ')}</p>}{children}</div>;
/** Unit of a table column, under its heading. */
export const Unit = ({ children }: { children: ReactNode }) => <small className="unit">{children}</small>;
/** Which experiment a result comes from. */
export const Phase = ({ n }: { n: 1 | 2 }) => <p className={`phase p${n}`}>{n === 1 ? 'Phase 1: simulated disruptions' : 'Phase 2: historical replays'}<Info k={n === 1 ? 'phase1' : 'phase2'} /></p>;
