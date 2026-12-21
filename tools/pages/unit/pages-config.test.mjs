import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtempSync, writeFileSync, readFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import config, { PAGES_BASES, CSP, loadEnginePaths, pagesHtml } from '../../../frontend/vite.pages.config.js';

const valid = {
  py: 'engine/py-314.0.8-000000000000/',
  core: 'engine/fmea-core-000000000000.json',
  assets: 'engine/fmea-assets-000000000000.json',
  packages: ['pydantic', 'pillow', 'charset-normalizer', 'openpyxl', 'et-xmlfile', 'reportlab'],
};
const BAD_PATHS = 'FMEA_ENGINE_PATHS must name an engine-paths.json written by build_core_bundle.py';
const BAD_BASE = 'FMEA_PAGES_BASE must be /FMEA-Genco/ or /FMEA-Genco/try/';
const BAD_MODE = 'vite.pages.config.js builds only with --mode pages';

function restoreEnv(t) {
  const before = { base: process.env.FMEA_PAGES_BASE, paths: process.env.FMEA_ENGINE_PATHS };
  t.after(() => {
    for (const [key, v] of [['FMEA_PAGES_BASE', before.base], ['FMEA_ENGINE_PATHS', before.paths]]) {
      if (v === undefined) delete process.env[key];
      else process.env[key] = v;
    }
  });
}

function writePaths(value) {
  const dir = mkdtempSync(join(tmpdir(), 'fmea-pages-'));
  const file = join(dir, 'engine-paths.json');
  writeFileSync(file, typeof value === 'string' ? value : JSON.stringify(value));
  return file;
}

test('only the two bases are accepted', (t) => {
  restoreEnv(t);
  process.env.FMEA_ENGINE_PATHS = writePaths(valid);
  for (const base of PAGES_BASES) {
    process.env.FMEA_PAGES_BASE = base;
    const c = config({ mode: 'pages', command: 'build' });
    assert.equal(c.base, base);
    assert.deepEqual(c.build, { outDir: 'dist-pages', emptyOutDir: true, sourcemap: false, assetsInlineLimit: 0 });
    assert.deepEqual(c.worker, { format: 'es' });
    assert.equal(c.define.__FMEA_ENGINE__, JSON.stringify(valid));
    assert.ok(c.plugins.flat(Infinity).some((p) => p && p.name === 'fmea-pages-html'));
  }
  for (const bad of ['/', '/FMEA-Genco', '/FMEA-Genco/try', '/other/', undefined]) {
    if (bad === undefined) delete process.env.FMEA_PAGES_BASE;
    else process.env.FMEA_PAGES_BASE = bad;
    assert.throws(() => config({ mode: 'pages', command: 'build' }), { message: BAD_BASE });
  }
});

test('a mode other than pages throws', (t) => {
  restoreEnv(t);
  process.env.FMEA_ENGINE_PATHS = writePaths(valid);
  process.env.FMEA_PAGES_BASE = '/FMEA-Genco/';
  for (const mode of ['production', 'development', 'mock']) {
    assert.throws(() => config({ mode, command: 'build' }), { message: BAD_MODE });
  }
});

test('engine paths: unset, missing and malformed throw; a valid file parses', (t) => {
  restoreEnv(t);
  const dir = mkdtempSync(join(tmpdir(), 'fmea-pages-'));
  const variants = [
    undefined,
    '',
    join(dir, 'missing.json'),
    writePaths('{'),
    writePaths({ ...valid, py: 'engine/py-314.0.7-000000000000/' }),
    writePaths({ ...valid, py: 'engine/py-314.0.8-000000000000' }),
    writePaths({ ...valid, core: 'engine/fmea-core-00000000000g.json' }),
    writePaths({ ...valid, assets: 'engine/fmea-assets-0.json' }),
    writePaths({ ...valid, packages: 'pydantic' }),
    writePaths({ ...valid, packages: [1] }),
    writePaths({ ...valid, extra: 1 }),
  ];
  for (const file of variants) {
    if (file === undefined) delete process.env.FMEA_ENGINE_PATHS;
    else process.env.FMEA_ENGINE_PATHS = file;
    assert.throws(() => loadEnginePaths(process.env.FMEA_ENGINE_PATHS), { message: BAD_PATHS });
  }
  assert.deepEqual(loadEnginePaths(writePaths(valid)), valid);
});

test('the html plugin inserts CSP, referrer and robots right after meta charset', () => {
  const html = readFileSync(new URL('../../../frontend/index.html', import.meta.url), 'utf8');
  const out = pagesHtml().transformIndexHtml(html);
  const m = out.match(/<meta charset="UTF-8" \/>\s*<meta http-equiv="Content-Security-Policy" content="([^"]*)">\s*<meta name="referrer" content="same-origin">\s*<meta name="robots" content="noindex">/);
  assert.ok(m);
  assert.equal(m[1], CSP);
  for (const tag of ['http-equiv="Content-Security-Policy"', 'name="referrer"', 'name="robots"']) {
    assert.equal(out.split(tag).length - 1, 1);
  }
  assert.throws(() => pagesHtml().transformIndexHtml('<html><head></head></html>'));
});

test('the CSP is exactly the spec 4.6 policy', () => {
  const spec = readFileSync(new URL('../../../docs/superpowers/specs/2026-12-15-browser-edition-design.md', import.meta.url), 'utf8').replace(/\r\n/g, '\n').split('\n');
  const at = spec.findIndex((l) => l.startsWith('**Content-Security-Policy** (meta)'));
  assert.ok(at >= 0);
  const open = spec.findIndex((l, i) => i > at && l.startsWith('```'));
  const close = spec.findIndex((l, i) => i > open && l.startsWith('```'));
  assert.equal(spec.slice(open + 1, close).join(' '), CSP);
  assert.ok(!CSP.includes("'unsafe-eval'") && !CSP.includes("'unsafe-inline'"));
});
