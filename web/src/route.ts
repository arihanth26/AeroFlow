import { useSyncExternalStore } from 'react';
const sub = (f: () => void) => { addEventListener('hashchange', f); return () => removeEventListener('hashchange', f); };
export const useHash = () => useSyncExternalStore(sub, () => location.hash);
export const usePage = () => useHash().replace(/^#\/?/, '').split('?')[0].replace(/\/$/, '') || 'overview';
export const useQuery = (): Record<string, string | undefined> => Object.fromEntries(new URLSearchParams(useHash().split('?')[1] ?? ''));
export const go = (page: string, q: Record<string, string> = {}, replace = false) => { const h = `#/${page}${Object.keys(q).length ? '?' + new URLSearchParams(q) : ''}`; if (replace) { history.replaceState(null, '', h); dispatchEvent(new HashChangeEvent('hashchange')); } else location.hash = h; };
