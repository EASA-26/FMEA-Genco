import { readFileSync } from 'node:fs';
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Browser edition build (GitHub Pages). Run only with --mode pages; the default
// build and vite.config.js are untouched.
export const PAGES_BASES = ['/FMEA-Genco/', '/FMEA-Genco/try/'];

export const CSP = "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src blob:; connect-src 'self'; style-src 'self'; font-src 'self'; img-src 'self'; frame-src blob:; object-src 'self' blob:; base-uri 'none'; form-action 'none'";

const BAD_PATHS = 'FMEA_ENGINE_PATHS must name an engine-paths.json written by build_core_bundle.py';

export function loadEnginePaths(file) {
  if (!file) throw new Error(BAD_PATHS);
  let data;
  try {
    data = JSON.parse(readFileSync(file, 'utf8'));
  } catch {
    throw new Error(BAD_PATHS);
  }
  const ok = data !== null && typeof data === 'object' && !Array.isArray(data)
    && Object.keys(data).sort().join() === 'assets,core,packages,py'
    && typeof data.py === 'string' && /^engine\/py-314\.0\.8-[0-9a-f]{12}\/$/.test(data.py)
    && typeof data.core === 'string' && /^engine\/fmea-core-[0-9a-f]{12}\.json$/.test(data.core)
    && typeof data.assets === 'string' && /^engine\/fmea-assets-[0-9a-f]{12}\.json$/.test(data.assets)
    && Array.isArray(data.packages) && data.packages.every((p) => typeof p === 'string');
  if (!ok) throw new Error(BAD_PATHS);
  return data;
}

export function pagesHtml() {
  const charset = '<meta charset="UTF-8" />';
  return {
    name: 'fmea-pages-html',
    transformIndexHtml(html) {
      if (!html.includes(charset)) throw new Error(`index.html has no ${charset}`);
      const tags = [
        `<meta http-equiv="Content-Security-Policy" content="${CSP}">`,
        '<meta name="referrer" content="same-origin">',
        '<meta name="robots" content="noindex">',
      ];
      return html.replace(charset, () => `${charset}\n    ${tags.join('\n    ')}`);
    },
  };
}

export default defineConfig(({ mode }) => {
  if (mode !== 'pages') throw new Error('vite.pages.config.js builds only with --mode pages');
  const base = process.env.FMEA_PAGES_BASE;
  if (!PAGES_BASES.includes(base)) throw new Error('FMEA_PAGES_BASE must be /FMEA-Genco/ or /FMEA-Genco/try/');
  const paths = loadEnginePaths(process.env.FMEA_ENGINE_PATHS);
  return {
    base,
    plugins: [react(), pagesHtml()],
    define: { __FMEA_ENGINE__: JSON.stringify(paths) },
    build: { outDir: 'dist-pages', emptyOutDir: true, sourcemap: false, assetsInlineLimit: 0 },
    worker: { format: 'es' },
  };
});
