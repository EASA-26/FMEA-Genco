import { test, mock } from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { FakePyodide, fakeLoadPyodide, fakePdfBytes } from './fakes.mjs';

const workerUrl = new URL('../../../frontend/src/engine/engine.worker.js', import.meta.url);
const { createEngineWorker } = await import(workerUrl);

const BASE = 'http://127.0.0.1:8000/FMEA-Genco/try/engine/';
const enc = (obj) => new TextEncoder().encode(JSON.stringify(obj));
const named = (prefix, bytes, forceHex) =>
  `${prefix}-${forceHex ?? createHash('sha256').update(bytes).digest('hex').slice(0, 12)}.json`;

const coreObj = { v: 1, files: { 'backend/__init__.py': '' }, binary: {} };
const assetsObj = { v: 1, files: {}, binary: {} };

function setup({ replies = {}, coreHex, importFails = false } = {}) {
  const log = [];
  const fake = new FakePyodide({ replies, log });
  const coreBytes = enc(coreObj);
  const assetsBytes = enc(assetsObj);
  const coreURL = BASE + named('fmea-core', coreBytes, coreHex);
  const assetsURL = BASE + named('fmea-assets', assetsBytes);
  const served = new Map([[coreURL, coreBytes], [assetsURL, assetsBytes]]);
  const fetched = [];
  const fetchImpl = async (url) => {
    fetched.push(url);
    return served.has(url) ? new Response(served.get(url)) : new Response('', { status: 404 });
  };
  const imported = [];
  const importModule = async (url) => {
    imported.push(url);
    if (importFails) throw new Error('no module');
    return { loadPyodide: fakeLoadPyodide(fake) };
  };
  const posted = [];
  const post = (message, transfer = []) => {
    posted.push({ message, transfer });
    if (message.type === 'reply') log.push('reply ' + message.id);
  };
  const config = {
    indexURL: BASE + 'py-314.0.8-abcdef123456/',
    lockFileURL: BASE + 'py-314.0.8-abcdef123456/fmea-lock.json',
    packageBaseUrl: BASE + 'py-314.0.8-abcdef123456/',
    stdLibURL: BASE + 'py-314.0.8-abcdef123456/python_stdlib.zip',
    coreURL,
    assetsURL,
    packages: ['pydantic'],
    maxUploadMb: 20,
  };
  const worker = createEngineWorker({ post, importModule, fetchImpl });
  const init = () => worker.onMessage({ data: { type: 'init', config } });
  const call = (id, op, args = {}) => worker.onMessage({ data: { type: 'call', id, op, args } });
  return { log, fake, fetched, imported, posted, config, worker, init, call };
}

test('init posts ready after installing the core', async () => {
  const t = setup();
  await t.init();
  assert.deepEqual(t.imported, [t.config.indexURL + 'pyodide.mjs']);
  for (const k of ['indexURL', 'lockFileURL', 'packageBaseUrl', 'stdLibURL']) {
    assert.equal(t.fake.loadOptions[k], t.config[k]);
  }
  assert.deepEqual(t.fake.loadOptions.packages, t.config.packages);
  assert.deepEqual(t.fetched, [t.config.coreURL, t.config.assetsURL]);
  assert.ok(t.fake.files.has('/fmea/backend/__init__.py'));
  assert.deepEqual(t.posted.map((p) => p.message), [{ type: 'ready' }]);
});

test('a failed pyodide import posts failed', async () => {
  const t = setup({ importFails: true });
  await t.init();
  assert.deepEqual(t.posted.map((p) => p.message), [{ type: 'failed' }]);
  assert.deepEqual(t.fetched, []);
});

test('a core JSON whose sha256 does not match its name posts failed', async () => {
  const t = setup({ coreHex: '000000000000' });
  await t.init();
  assert.deepEqual(t.posted.map((p) => p.message), [{ type: 'failed' }]);
  assert.equal(t.fake.files.size, 0);
});

test('calls run one at a time in arrival order', async () => {
  const t = setup();
  await t.init();
  t.log.length = 0; // drop 'call warm_up' made during start-up
  const data = new Uint8Array([1, 2, 3]).buffer;
  const a = t.call(1, 'load', { filename: 'SYNTHETIC.xlsx', data });
  const b = t.call(2, 'report');
  await Promise.all([a, b]);
  assert.deepEqual(t.log, ['call load_workbook', 'reply 1', 'call get_report', 'reply 2']);
  const [, name, bytes] = t.fake.engine.calls.find((c) => c[0] === 'load_workbook');
  assert.equal(name, 'SYNTHETIC.xlsx');
  assert.deepEqual([...bytes], [1, 2, 3]);
});

test('a pdf reply transfers its buffer', async () => {
  const t = setup({ replies: { get_pdf: { status: 200, pdf: fakePdfBytes(), pdf_version: 1 } } });
  await t.init();
  await t.call(1, 'pdf', {});
  const { message, transfer } = t.posted.at(-1);
  assert.ok(message.pdf instanceof ArrayBuffer);
  assert.deepEqual([...new Uint8Array(message.pdf)], [...fakePdfBytes()]);
  assert.equal(transfer.length, 1);
  assert.equal(transfer[0], message.pdf);
  assert.equal(message.pdfVersion, 1);
});

test('reply keys become errorCount and pdfVersion', async () => {
  const t = setup({
    replies: {
      get_report: { status: 409, detail: 'SYNTHETIC', error_count: 3 },
      get_pdf: { status: 200, pdf_version: 2 },
      email: { status: 200, restart: true },
    },
  });
  await t.init();
  await t.call(1, 'report');
  assert.deepEqual(t.posted.at(-1).message, { type: 'reply', id: 1, status: 409, detail: 'SYNTHETIC', errorCount: 3 });
  await t.call(2, 'pdf', { haveVersion: 2 });
  assert.deepEqual(t.posted.at(-1).message, { type: 'reply', id: 2, status: 200, pdfVersion: 2 });
  assert.deepEqual(t.fake.engine.calls.find((c) => c[0] === 'get_pdf'), ['get_pdf', 2]);
  await t.call(3, 'pdf', {});
  assert.deepEqual(t.fake.engine.calls.filter((c) => c[0] === 'get_pdf').at(-1), ['get_pdf', null]);
  await t.call(4, 'email', { body: '{}' });
  assert.deepEqual(t.posted.at(-1).message, { type: 'reply', id: 4, status: 200, restart: true });
});

test('an exception in the glue posts fatal', async () => {
  const t = setup({ replies: { get_report: () => { throw new Error('boom'); } } });
  await t.init();
  await t.call(1, 'report');
  assert.deepEqual(t.posted.slice(1).map((p) => p.message), [{ type: 'fatal' }]);
});

test('a call that fails after its reply posts fatal and later calls still run', async () => {
  // Final review D8: a throw while releasing the Python results must not block the call queue.
  const t = setup();
  await t.init();
  const original = t.fake.engine.get_report;
  let first = true;
  t.fake.engine.get_report = (...args) => {
    const result = original(...args);
    if (first) {
      first = false;
      result.destroy = () => { throw new Error('SYNTHETIC destroy failure'); };
    }
    return result;
  };
  const settle = (p) => p.then(() => 'resolved', () => 'rejected');
  const a = settle(t.call(1, 'report'));
  const b = settle(t.call(2, 'report'));
  assert.equal(await a, 'resolved');
  assert.equal(await b, 'resolved');
  assert.deepEqual(t.posted.slice(1).map((p) => p.message), [
    { type: 'reply', id: 1, status: 200 },
    { type: 'fatal' },
    { type: 'reply', id: 2, status: 200 },
  ]);
});

test('importing the module outside a worker posts nothing', async () => {
  const postMessage = mock.fn();
  const addEventListener = mock.fn();
  globalThis.self = { postMessage, addEventListener };
  try {
    await import(workerUrl.href + '?outside');
    assert.equal(postMessage.mock.callCount(), 0);
    assert.equal(addEventListener.mock.callCount(), 0);
  } finally {
    delete globalThis.self;
  }
});
