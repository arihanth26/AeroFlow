import { Component, lazy, StrictMode, Suspense, useEffect, useState, type ReactNode } from 'react';
import { createRoot } from 'react-dom/client';
import '@fontsource/ibm-plex-sans/latin-400.css'; import '@fontsource/ibm-plex-sans/latin-600.css'; import '@fontsource/ibm-plex-sans-condensed/latin-500.css'; import '@fontsource/ibm-plex-sans-condensed/latin-600.css'; import '@fontsource/ibm-plex-mono/latin-500.css';
import './style.css';
import { usePage, useQuery } from './route';
const Lab = lazy(() => import('./lab').then(m => ({ default: m.Lab }))), pg = (k: string) => lazy(() => import('./pages').then((m: any) => ({ default: m[k] })));
const P: Record<string, any> = { overview: pg('Overview'), lab: Lab, queueing: pg('QueueLab'), network: pg('NetworkPage'), forecasting: pg('Forecasting'), optimization: pg('Optimization'), cases: pg('CasesPage'), research: pg('Research'), ask: pg('Ask') };
const NAV = [['lab', 'Disruption Lab'], ['queueing', 'Queueing'], ['network', 'Network'], ['forecasting', 'Forecasting'], ['optimization', 'Optimization'], ['cases', 'Case studies'], ['research', 'Research'], ['ask', 'Ask']];
class Guard extends Component<{ children: ReactNode }, { e?: Error }> { state: { e?: Error } = {}; static getDerivedStateFromError(e: Error) { return { e }; } render() { return this.state.e ? <p className="err">This page stopped working: {this.state.e.message}. Reload to try again.</p> : this.props.children; } }
function App() {
  const p = usePage(), q = useQuery(), C = P[p], [open, set] = useState(false);
  useEffect(() => { set(false); scrollTo(0, 0); document.title = p === 'overview' ? 'AeroFlow: aviation network disruption recovery' : `${NAV.find(n => n[0] === p)?.[1] ?? 'Page not found'}, AeroFlow`; }, [p]);
  return <><a className="skip" href="#main" onClick={e => { e.preventDefault(); document.getElementById('main')?.focus(); }}>Skip to content</a><header><a className="brand" href="#/"><svg viewBox="0 0 32 32" aria-hidden="true"><path d="M16 4l2 7 9 5v2.500l-9-2.500-.6 5 2.600 2v1.500l-4-1-4 1V23l2.600-2-.6-5-9 2.500V16l9-5z" fill="#3fd0e4" /></svg>AeroFlow</a><button className="menu" aria-expanded={open} onClick={() => set(!open)}>Menu</button><nav className={open ? 'open' : ''} aria-label="Main">{NAV.map(([k, n]) => <a key={k} href={`#/${k}`} aria-current={p === k ? 'page' : undefined}>{n}</a>)}</nav></header>
    <main id="main" tabIndex={-1}><Guard key={p}><Suspense fallback={<p className="wait">Loading…</p>}>{C ? <C c={q.c} /> : <section><h1>Page not found</h1><p>That address does not match a page here. <a href="#/">Go to the overview</a>.</p></section>}</Suspense></Guard></main>
    <footer><p>Simulated operations on real 2023 and 2024 timetables. Not live air traffic, and not for operational use.</p><p><a href="https://github.com/arihanth26/AeroFlow">Source code</a><a href="report.pdf">Report</a><a href="#/research">Data and methods</a></p></footer></>;
}
createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>);
