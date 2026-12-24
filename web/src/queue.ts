/** Queueing formulas and a small simulator. Checked against the Python package in tests/queue.test.ts. */
export function mmc(lam: number, mu: number, c: number) {
  const rho = lam / (c * mu);
  if (rho >= 1) return { rho, stable: false as const, wq: null, lq: null, pWait: null };
  const a = lam / mu;
  let b = 1;
  for (let k = 1; k <= c; k++) b = (a * b) / (k + a * b);
  const pWait = b / (1 - rho * (1 - b)), wq = pWait / (c * mu - lam);
  return { rho, stable: true as const, wq, lq: lam * wq, pWait };
}
export function rng(seed: number) {
  return () => { seed |= 0; seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
}
export type Job = { t: number; work: number; kind: 'arr' | 'dep'; start: number; end: number };
export type QP = { lam: number; mu: number; c: number; closeAt: number; closeFor: number; peak: number; order: 'fcfs' | 'arrivals' | 'shortest'; horizon: number; seed: number };
/** Poisson arrivals with an optional peak, exponential service, c runways, optional closure. Minutes. */
export function runQueue(p: QP): Job[] {
  const u = rng(p.seed), ex = () => -Math.log(1 - u());
  const max = (p.lam * p.peak) / 60, jobs: Job[] = [];
  let t = 0;
  while (true) {
    t += ex() / max;
    if (t > p.horizon) break;
    const inPeak = t > p.horizon * .3 && t < p.horizon * .5;
    const keep = u(), work = ex(), kind = u() < .5 ? 'arr' as const : 'dep' as const;
    if (keep < (inPeak ? 1 : 1 / p.peak)) jobs.push({ t, work: (work * 60) / p.mu, kind, start: 0, end: 0 });
  }
  const free = Array(p.c).fill(0), wait: Job[] = [];
  const open = (x: number) => (p.closeFor > 0 && x >= p.closeAt && x < p.closeAt + p.closeFor ? p.closeAt + p.closeFor : x);
  let n = 0;
  const key = (j: Job) => (p.order === 'fcfs' ? j.t : p.order === 'shortest' ? j.work : (j.kind === 'arr' ? 0 : 1e6) + j.t);
  while (n < jobs.length || wait.length) {
    const k = free.indexOf(Math.min(...free));
    let now = free[k];
    if (!wait.length && jobs[n].t > now) now = jobs[n].t;
    now = open(now);
    while (n < jobs.length && jobs[n].t <= now) wait.push(jobs[n++]);
    let b = 0;
    for (let i = 1; i < wait.length; i++) if (key(wait[i]) < key(wait[b])) b = i;
    const j = wait.splice(b, 1)[0];
    j.start = now; j.end = now + j.work; free[k] = j.end;
  }
  return jobs;
}
