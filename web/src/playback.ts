/** Playback as a small state machine, kept free of React so it can be tested. Time is in simulated minutes. */
export type Play = { t: number; end: number; mode: 'ready' | 'playing' | 'paused' | 'done' };
export type Act = { do: 'toggle' } | { do: 'pause' } | { do: 'start' } | { do: 'seek'; t: number } | { do: 'step'; by: number } | { do: 'tick'; by: number } | { do: 'load'; t: number; end: number };
const at = (s: Play, t: number): Play => { const x = Math.min(s.end, Math.max(0, t)); return { ...s, t: x, mode: x >= s.end ? 'done' : s.mode === 'playing' ? 'playing' : x === 0 ? 'ready' : 'paused' }; };
export function reduce(s: Play, a: Act): Play {
  switch (a.do) {
    case 'toggle': return s.mode === 'playing' ? { ...s, mode: 'paused' } : { ...s, t: s.mode === 'done' ? 0 : s.t, mode: 'playing' };
    case 'start': return s.mode === 'done' ? s : { ...s, mode: 'playing' };
    case 'pause': return s.mode === 'playing' ? { ...s, mode: 'paused' } : s;
    case 'seek': return at(s, a.t);
    case 'step': return at(s, s.t + a.by);
    case 'tick': return s.mode === 'playing' ? at(s, s.t + a.by) : s;
    case 'load': return at({ t: 0, end: a.end, mode: 'paused' }, a.t);
  }
}
export const buttonFor = (m: Play['mode']) => (m === 'playing' ? 'Pause simulation' : m === 'done' ? 'Replay simulation' : 'Play simulation');
/** Left offset of a label of width w centered on x, kept inside a track of width W. */
export const clampLabel = (x: number, w: number, W: number) => Math.min(Math.max(0, W - w), Math.max(0, x - w / 2));
