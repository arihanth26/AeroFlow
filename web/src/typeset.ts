/** KaTeX and its fonts, loaded only when a page shows an equation. Nothing is fetched from another site. */
import katex from 'katex';
import 'katex/dist/katex.min.css';
/** Typeset HTML plus MathML for screen readers. The LaTeX source is removed. null when the source is invalid. */
export function typeset(t: string, block: boolean): string | null {
  try { return katex.renderToString(t, { displayMode: block, throwOnError: true, strict: 'error', trust: false, maxExpand: 200, output: 'htmlAndMathml' }).replace(/<annotation[\s\S]*?<\/annotation>/g, ''); } catch { return null; }
}
