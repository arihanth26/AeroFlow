import { useEffect, useState } from 'react';
/** Every formula on the site lives here, once, so the tests can typeset them all. say is the spoken form and the fallback. */
export const EQ = {
  rho: ['\\rho = \\frac{\\lambda}{c\\,\\mu}', 'utilization equals arrivals divided by runways times service rate'],
  little: ['L_q = \\lambda\\, W_q', 'aircraft waiting equals arrival rate times average wait'],
  wq: ['W_q = \\frac{P_{\\text{wait}}}{c\\,\\mu-\\lambda}, \\qquad \\rho<1', 'average wait equals the chance of waiting divided by spare capacity, when utilization is below one'],
  erlang: ['P_{\\text{wait}} = \\frac{\\dfrac{a^{c}}{c!}\\,\\dfrac{1}{1-\\rho}}{\\displaystyle\\sum_{k=0}^{c-1}\\frac{a^{k}}{k!}+\\frac{a^{c}}{c!}\\,\\frac{1}{1-\\rho}}, \\qquad a=\\frac{\\lambda}{\\mu}', 'the Erlang C formula for the chance that an arriving aircraft has to wait'],
  pk: ['W_q = \\frac{\\rho}{1-\\rho}\\cdot\\frac{1+c_s^{2}}{2}\\cdot\\frac{1}{\\mu}', 'the Pollaczek Khinchine formula for the average wait at one runway'],
  mae: ['\\operatorname{MAE}=\\frac{1}{n}\\sum_{i=1}^{n}\\left|\\,y_i-\\hat{y}_i\\,\\right|', 'mean absolute error: the average size of actual minus predicted'],
  rmse: ['\\operatorname{RMSE}=\\sqrt{\\frac{1}{n}\\sum_{i=1}^{n}\\left(y_i-\\hat{y}_i\\right)^{2}}', 'root mean squared error'],
  brier: ['\\operatorname{BS}=\\frac{1}{n}\\sum_{i=1}^{n}\\left(\\hat{p}_i-y_i\\right)^{2}', 'Brier score: the average squared gap between predicted chance and outcome'],
  loss: ['\\mathcal{L}=\\frac{1}{n}\\sum_{i=1}^{n}\\Big(\\left|\\,y_i-\\hat{y}_i\\,\\right|-z_i\\log\\hat{p}_i-(1-z_i)\\log(1-\\hat{p}_i)\\Big)', 'training loss: absolute delay error plus the log loss of the congestion probability'],
  gnn: ['h_j^{(\\ell+1)}=\\operatorname{LN}\\!\\Big(h_j^{(\\ell)}+\\operatorname{ReLU}\\big(W_0h_j^{(\\ell)}+b+W_{\\text{in}}\\sum_{i}a^{\\text{in}}_{ij}h_i^{(\\ell)}+W_{\\text{out}}\\sum_{k}a^{\\text{out}}_{jk}h_k^{(\\ell)}\\big)\\Big)', 'each airport updates its state from itself, the airports that feed it and the airports it feeds'],
  graph: ['G=(V,E), \\qquad |V|=50, \\qquad a^{\\text{in}}_{ij}=\\frac{n_{ij}}{\\sum_{k}n_{kj}}', 'a directed graph of 50 airports, with each incoming route weighted by its share of flights'],
  eff: ['\\mathcal{E}(G)=\\frac{1}{N(N-1)}\\sum_{i\\neq j}\\frac{1}{d_{ij}}', 'network efficiency: the average of one over the number of flights between each pair'],
  between: ['C_B(v)=\\frac{1}{(N-1)(N-2)}\\sum_{s\\neq v\\neq t}\\frac{\\sigma_{st}(v)}{\\sigma_{st}}', 'bridging score: the share of shortest paths between other airports that pass through this one'],
  objective: ['\\min_{x,\\,q}\\;\\; \\sum_{f\\in F} w_f\\Big[\\sum_{t} D(d_{ft})\\,x_{ft} + C\\Big(1-\\sum_t x_{ft}\\Big)\\Big] \\;+\\; c_q\\sum_{s} p_s\\sum_{a,\\,t} q_{sat}', 'minimize weighted delay plus cancellations plus queueing'],
  delay: ['D(d)=d+\\frac{d^{2}}{480}', 'delay cost: delay plus delay squared over 480'],
  once: ['\\sum_{t} x_{ft}\\le 1 \\qquad \\forall f', 'each flight gets at most one slot'],
  turn: ['\\sum_{u\\le t} x_{gu}\\;\\le\\;\\sum_{u\\le t-\\ell_f} x_{fu} \\qquad \\forall\\, f\\to g,\\;t', 'the next leg cannot leave before the aircraft has flown the last one and turned around'],
  queue: ['q_{sat}\\;\\ge\\; q_{sa,t-1}+m_{at}(x)-k_{sat}, \\qquad q_{sat}\\ge 0', 'the queue is at least the last queue plus movements minus capacity'],
  binary: ['x_{ft}\\in\\{0,1\\}', 'each decision is yes or no'],
  cvar: ['\\operatorname{CVaR}_{\\alpha}(Q)=\\min_{\\eta}\\;\\eta+\\frac{1}{1-\\alpha}\\sum_{s}p_s\\,(Q_s-\\eta)^{+}', 'conditional value at risk: the average cost in the worst share of scenarios'],
  cost: ['J=\\sum_{f\\,\\text{flown}} w_f\\left(\\text{late}_f+\\text{circling}_f\\right)+240\\sum_{f\\,\\text{cancelled}} w_f', 'cost equals lateness plus circling for flown flights, plus 240 for each cancelled flight, each weighted'],
  start: ['s_k=\\max\\left(r_k,\\;s_{k-1}+\\tau_{k-1}\\right)', 'a movement starts when it is ready and the runway is free'],
  paired: ['\\bar{\\Delta}=\\frac{1}{n}\\sum_{e=1}^{n}\\left(J_e^{A}-J_e^{B}\\right)', 'average cost difference between two plans over the same events'],
  ci: ['\\big[\\hat{q}_{0.025}(\\bar{\\Delta}^{*}),\\;\\hat{q}_{0.975}(\\bar{\\Delta}^{*})\\big]', 'the middle 95 percent of resampled average differences'],
  econ_delta: ['\\Delta H_p = H_b-H_o, \\qquad \\Delta N_c = N_o-N_b', 'delay hours avoided, and extra cancelled passengers'],
  econ_gross: ['B_{\\mathrm{gross}} = V_t\\,\\Delta H_p', 'gross benefit equals value of time times delay hours avoided'],
  econ_cancel: ['C_{\\mathrm{cancel}} = V_t\\,T_c\\,\\Delta N_c', 'cancellation burden equals value of time times assumed hours times extra cancelled passengers'],
  econ_net: ['B_{\\mathrm{net}} = V_t\\left(\\Delta H_p-T_c\\,\\Delta N_c\\right)', 'net benefit equals value of time times delay hours avoided minus cancellation hours'],
  econ_even: ['T_{\\text{break-even}} = \\frac{\\Delta H_p}{\\Delta N_c}', 'break-even hours equal delay hours avoided divided by extra cancelled passengers'],
} as const;
export type Eq = keyof typeof EQ;
const done = new Map<string, string | null>();
let lib: Promise<typeof import('./typeset')> | undefined;
function Tex({ t, say, block }: { t: string; say: string; block: boolean }) {
  const key = (block ? 'd' : 'i') + t, [, tick] = useState(0), html = done.get(key);
  useEffect(() => { if (done.has(key)) return; let on = true; (lib ??= import('./typeset')).then(m => { done.set(key, m.typeset(t, block)); if (on) tick(n => n + 1); }, () => { lib = undefined; }); return () => { on = false; }; }, [key]);
  return html ? <span className={block ? 'eqn' : 'eqi'} data-eq dangerouslySetInnerHTML={{ __html: html }} /> : <span className={block ? 'eqn' : 'eqi'}>{say}</span>;
}
const get = (x: Eq | [string, string]) => (typeof x === 'string' ? EQ[x] : x);
/** Inline symbol or short formula. Pass a named equation, or [LaTeX, spoken form]. */
export const InlineMath = ({ x }: { x: Eq | [string, string] }) => <Tex t={get(x)[0]} say={get(x)[1]} block={false} />;
export const DisplayMath = ({ x }: { x: Eq | [string, string] }) => <div className="eqbox" tabIndex={0} role="group" aria-label={get(x)[1]}><Tex t={get(x)[0]} say={get(x)[1]} block /></div>;
/** "Where" list under an equation: symbol, then plain words. */
export const Where = ({ v }: { v: [string, string][] }) => <dl className="where">{v.map(([s, d]) => <div key={s}><dt><InlineMath x={[s, d]} /></dt><dd>{d}</dd></div>)}</dl>;
