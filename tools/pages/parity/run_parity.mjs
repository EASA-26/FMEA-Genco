// Pyodide side of the parity harness (spec 10.3): the same calls as native_outputs.py,
// on the same SYNTHETIC bytes, through the real engine start-up under Node (spec 4.2).
//
//   node tools/pages/parity/run_parity.mjs --site DIR --engine-paths FILE --out DIR
//
// Writes <out>/pyodide/*. compare.py gives the verdict.

import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { performance } from 'node:perf_hooks';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { parseArgs } from 'node:util';

const USAGE = 'Usage: node tools/pages/parity/run_parity.mjs --site DIR --engine-paths FILE --out DIR';
const CASES = ['sample', 'edge', 'clean', 'large'];
const FIXTURES = ['normal', 'stress', 'adversarial'];
const DISPATCH_STEPS = ['pdf-blocked', 'accept-all', 'pdf-allowed', 'undo-one', 'pdf-blocked-again'];
const CASE_LIMIT_MS = 300000;
const MAX_UPLOAD_MB = 20;

let args;
try {
  ({ values: args } = parseArgs({
    options: {
      site: { type: 'string' },
      'engine-paths': { type: 'string' },
      out: { type: 'string' },
    },
    strict: true,
  }));
} catch {
  args = {};
}
if (!args.site || !args['engine-paths'] || !args.out) {
  console.error(USAGE);
  process.exit(2);
}

function git(cwd, ...rest) {
  return spawnSync('git', ['-C', cwd, ...rest], { encoding: 'utf8' });
}

// Spec 7.2: the output check comes before any input is read (same rule as check_data_guard.output_dir).
const out = path.resolve(args.out);
{
  let ancestor = out;
  while (!fs.existsSync(ancestor) && path.dirname(ancestor) !== ancestor) ancestor = path.dirname(ancestor);
  if (fs.existsSync(ancestor) && !fs.statSync(ancestor).isDirectory()) ancestor = path.dirname(ancestor);
  const top = git(ancestor, 'rev-parse', '--show-toplevel');
  if (top.status === 0) {
    const root = top.stdout.trim();
    const rel = path.relative(root, out).replaceAll('\\', '/');
    const target = rel === '' ? './' : rel + '/';
    if (git(root, 'check-ignore', '-q', '--', target).status !== 0) {
      console.error(`Refusing to write inside the work tree: ${out} is not ignored by git`);
      process.exit(2);
    }
  }
}

const fwd = (p) => path.resolve(p).replaceAll('\\', '/');
const here = path.dirname(fileURLToPath(import.meta.url));
const { loadOptions, checkNamedDigest, parseBundle, installCore } = await import(
  pathToFileURL(path.resolve(here, '../../../frontend/src/engine/installCore.js')).href
);

const site = fwd(args.site);
const paths = JSON.parse(fs.readFileSync(args['engine-paths'], 'utf8'));
const outDir = fwd(out) + '/';
const pyOut = outDir + 'pyodide/';
fs.mkdirSync(pyOut, { recursive: true });

const indexURL = site + '/' + paths.py;
const options = (index) =>
  loadOptions({
    indexURL: index,
    lockFileURL: index + 'fmea-lock.json',
    packageBaseUrl: index,
    stdLibURL: index + 'python_stdlib.zip',
    packages: paths.packages,
  });
const { loadPyodide } = await import(pathToFileURL(indexURL + 'pyodide.mjs').href);

const writeJson = (name, value) => fs.writeFileSync(pyOut + name, JSON.stringify(value, null, 2), 'utf8');
const plain = (proxy) => {
  const value = proxy.toJs({ dict_converter: Object.fromEntries });
  proxy.destroy();
  return value;
};

// Start-up, timed.
const startedAt = performance.now();
const pyodide = await loadPyodide(options(indexURL));
const bundles = [];
const coreName = path.basename(paths.core);
const coreBytes = fs.readFileSync(site + '/' + paths.core);
for (const rel of [paths.core, paths.assets]) {
  const bytes = fs.readFileSync(site + '/' + rel);
  await checkNamedDigest(path.basename(rel), bytes);
  bundles.push(parseBundle(bytes));
}
const engine = await installCore(pyodide, bundles, { maxUploadMb: MAX_UPLOAD_MB });
const engineReadyMs = Math.round(performance.now() - startedAt);
console.log(`Engine ready in ${engineReadyMs} ms`);

const load = pyodide.runPython('lambda engine, name, data: engine.load_workbook(name, data.to_bytes())');
const workbook = (c) => new Uint8Array(fs.readFileSync(outDir + `workbooks/${c}.xlsx`));

// Cases.
const metrics = { engine_ready_ms: engineReadyMs, cases: {}, heap_bytes_large: 0 };
for (const c of CASES) {
  let t = performance.now();
  const reply = plain(load(engine, `${c}.xlsx`, workbook(c)));
  const readMs = Math.round(performance.now() - t);
  if (reply.status !== 200) {
    console.error(`Pyodide load failed: ${c} (${reply.status})`);
    process.exit(1);
  }
  fs.writeFileSync(pyOut + `${c}.json`, reply.json, 'utf8');
  t = performance.now();
  const pdf = plain(engine.get_pdf(null));
  const pdfMs = Math.round(performance.now() - t);
  if (pdf.status === 200) fs.writeFileSync(pyOut + `${c}.pdf`, pdf.pdf);
  metrics.cases[c] = { read_ms: readMs, pdf_ms: pdfMs };
  if (c === 'large') metrics.heap_bytes_large = pyodide._module.HEAP8.length;
  console.log(`${c}: read ${readMs} ms, pdf ${pdfMs} ms`);
  if (readMs + pdfMs > CASE_LIMIT_MS) {
    console.error(`Case over 300 s: ${c}`);
    process.exit(1);
  }
}

// Dispatch (T23 steps, same acceptance bodies).
const acceptAllBody = (text) => {
  const report = JSON.parse(text);
  const ids = report.issues.filter((i) => i.acceptable && !i.accepted).map((i) => i.id);
  return JSON.stringify({ report_id: report.report_id, ids, accepted: true });
};
const undoOneBody = (text) => {
  const report = JSON.parse(text);
  const first = report.issues.find((i) => i.severity === 'error' && i.acceptable).id;
  return JSON.stringify({ report_id: report.report_id, ids: [first], accepted: false });
};
const entry = (step, reply) => ({
  step,
  status: reply.status ?? null,
  detail: reply.detail ?? null,
  error_count: reply.error_count ?? null,
  json: reply.json ?? null,
});
{
  const loaded = plain(load(engine, 'edge.xlsx', workbook('edge')));
  if (loaded.status !== 200) {
    console.error(`Pyodide load failed: edge (${loaded.status})`);
    process.exit(1);
  }
  const entries = [entry(DISPATCH_STEPS[0], plain(engine.get_pdf(null)))];
  const accepted = plain(engine.set_acceptance(acceptAllBody(loaded.json)));
  entries.push(entry(DISPATCH_STEPS[1], accepted));
  entries.push(entry(DISPATCH_STEPS[2], plain(engine.get_pdf(null))));
  const undone = plain(engine.set_acceptance(undoOneBody(accepted.json)));
  entries.push(entry(DISPATCH_STEPS[3], undone));
  entries.push(entry(DISPATCH_STEPS[4], plain(engine.get_pdf(null))));
  writeJson('dispatch-edge.json', entries);
  console.log('dispatch-edge: ' + entries.map((e) => e.status).join(' '));
}

// Fixtures: the pinned call.
const pinned = [
  'from backend.api.services import ReportServices',
  'from backend.report.models import Report',
  'ReportServices().render_pdf(Report.model_validate_json(text))',
].join('\n');
for (const f of FIXTURES) {
  const text = fs.readFileSync(outDir + `fixtures/${f}.json`, 'utf8');
  const globals = pyodide.toPy({ text });
  const proxy = pyodide.runPython(pinned, { globals });
  const bytes = proxy.toJs();
  proxy.destroy();
  globals.destroy();
  fs.writeFileSync(pyOut + `fixture-${f}.pdf`, bytes);
  console.log(`fixture-${f}: ${bytes.length} bytes`);
}

// Integrity: a core file under a wrong name must fail checkNamedDigest. The wheel
// fingerprint is not tested here: Pyodide under Node reads wheels without the check
// (Ruling W1); the browser end-to-end test 12 proves it.
const integrity = { core_name_mismatch_failed: false };
{
  fs.mkdirSync(outDir + 'tamper', { recursive: true });
  const hex = /-([0-9a-f]{12})\.json$/.exec(coreName)[1];
  const wrong = coreName.replace(hex, (hex[0] === '0' ? '1' : '0') + hex.slice(1));
  fs.writeFileSync(outDir + 'tamper/' + wrong, coreBytes);
  try {
    await checkNamedDigest(wrong, new Uint8Array(fs.readFileSync(outDir + 'tamper/' + wrong)));
  } catch {
    integrity.core_name_mismatch_failed = true;
  }
}
writeJson('integrity.json', integrity);
writeJson('metrics.json', metrics);
console.log(`Pyodide outputs written to ${outDir}pyodide`);
process.exit(0);
