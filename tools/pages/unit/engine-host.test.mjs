import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  createEngineHost, EngineStartError, ENGINE_START_TIMEOUT_MS,
} from '../../../frontend/src/engine/engineHost.js';
import {
  MSG_UPLOAD_SUPERSEDED, MSG_NO_REPORT, MSG_PDF_FAILED, MSG_SERVER_ERROR,
} from '../../../frontend/src/engine/serverMessages.js';
import { FakeWorker, autoEngine, makeClock } from './fakes.mjs';

const workerUrl = 'https://site.invalid/assets/engine.worker-0.js';
const indexURL = 'https://site.invalid/engine/py-314.0.8-000000000000/';
const engine = {
  indexURL,
  coreURL: 'https://site.invalid/engine/fmea-core-000000000000.json',
  assetsURL: 'https://site.invalid/engine/fmea-assets-000000000000.json',
  packages: ['pydantic'],
};
const flush = () => new Promise((r) => setImmediate(r));

function setup(t, WorkerImpl = FakeWorker, extra = {}) {
  t.mock.timers.reset();
  t.mock.timers.enable({ apis: ['setTimeout'] });
  FakeWorker.instances.length = 0;
  const blobs = [];
  const revoked = [];
  let n = 0;
  t.mock.method(URL, 'createObjectURL', (blob) => { blobs.push(blob); return 'blob:test/' + n++; });
  t.mock.method(URL, 'revokeObjectURL', (url) => { revoked.push(url); });
  const logs = [];
  const state = { resets: 0 };
  const clock = makeClock(0);
  const host = createEngineHost({
    workerUrl, engine, WorkerImpl, now: clock.now, maxUploadMb: 20,
    onReset: () => { state.resets += 1; },
    log: (line) => logs.push(line),
    ...extra,
  });
  const tick = (ms) => t.mock.timers.tick(ms);
  return { host, blobs, revoked, logs, state, tick };
}

const held = () => {
  const waiting = [];
  const handler = () => new Promise((resolve) => { waiting.push(resolve); });
  return { handler, waiting };
};

test('bootstrap imports the worker URL and names the worker fmea-engine', async (t) => {
  const { host, blobs } = setup(t);
  host.ensureStarted();
  assert.equal(blobs.length, 1);
  assert.equal(blobs[0].type, 'text/javascript');
  assert.equal(
    await blobs[0].text(),
    'import(' + JSON.stringify(workerUrl) + ').catch(() => postMessage({type: "failed"}));',
  );
  const w = FakeWorker.instances[0];
  assert.equal(w.url, 'blob:test/0');
  assert.deepEqual(w.options, { type: 'module', name: 'fmea-engine' });
  host.discardNow();
});

test('init is posted only after loaded, with the full config', async (t) => {
  const { host } = setup(t);
  host.ensureStarted();
  const w = FakeWorker.instances[0];
  assert.equal(w.posted.length, 0);
  w.emit({ type: 'loaded' });
  assert.deepEqual(w.posted[0].message, {
    type: 'init',
    config: {
      indexURL,
      lockFileURL: indexURL + 'fmea-lock.json',
      packageBaseUrl: indexURL,
      stdLibURL: indexURL + 'python_stdlib.zip',
      coreURL: engine.coreURL,
      assetsURL: engine.assetsURL,
      packages: ['pydantic'],
      maxUploadMb: 20,
    },
  });
  host.discardNow();
});

test('the blob URL is revoked at loaded, failed and error', async (t) => {
  for (const how of ['loaded', 'failed', 'error']) {
    const { host, revoked } = setup(t);
    host.ensureStarted();
    const w = FakeWorker.instances[0];
    assert.deepEqual(revoked, []);
    if (how === 'error') w.fail(new Error('x'));
    else w.emit({ type: how });
    assert.deepEqual(revoked, ['blob:test/0'], how);
    host.discardNow();
  }
});

test('no ready within 180 s fails the start; waiting calls get EngineStartError; the next call starts a new worker', async (t) => {
  const { host, tick } = setup(t);
  assert.equal(ENGINE_START_TIMEOUT_MS, 180000);
  const p = host.call('report');
  const settled = p.then(() => null, (e) => e);
  tick(179999);
  assert.equal(host.state, 'starting');
  tick(1);
  const err = await settled;
  assert.ok(err instanceof EngineStartError);
  assert.equal(err.name, 'EngineStartError');
  assert.equal(host.state, 'failed');
  assert.equal(FakeWorker.instances[0].terminated, true);
  const next = host.call('report').catch(() => null);
  assert.equal(FakeWorker.instances.length, 2);
  host.discardNow();
  await next;
});

test('whenReady on a stopped or failed host starts a new worker and waits for it', async (t) => {
  const { host } = setup(t, autoEngine(() => ({ status: 200 })));
  assert.equal(host.state, 'stopped');
  await host.whenReady();
  assert.equal(FakeWorker.instances.length, 1);
  assert.equal(host.state, 'ready');
  assert.equal(host.epoch, 1);
  host.discardNow();

  const second = setup(t);
  second.host.ensureStarted();
  FakeWorker.instances[0].emit({ type: 'failed' });
  assert.equal(second.host.state, 'failed');
  const p = second.host.whenReady().catch((e) => e);
  assert.equal(FakeWorker.instances.length, 2);
  second.host.discardNow();
  assert.ok((await p) instanceof EngineStartError);
});

test('a failed message or an error event before ready fails the start', async (t) => {
  for (const how of ['failed', 'error']) {
    const { host } = setup(t);
    const p = host.whenReady().catch((e) => e);
    const w = FakeWorker.instances[0];
    if (how === 'failed') w.emit({ type: 'failed' });
    else w.fail(new Error('x'));
    assert.ok((await p) instanceof EngineStartError, how);
    assert.equal(w.terminated, true);
    assert.equal(host.state, 'failed');
    host.discardNow();
  }
});

test('a worker the browser refuses to create fails the start at once; waiting calls get EngineStartError; Try again starts anew', async (t) => {
  // Final review B1: new Worker can throw (for example a SecurityError under a stricter policy).
  let refuse = true;
  class Refused extends FakeWorker {
    constructor(url, options) {
      if (refuse) throw new DOMException('SYNTHETIC refusal', 'SecurityError');
      super(url, options);
    }
  }
  const { host, blobs, revoked, tick } = setup(t, Refused);

  assert.doesNotThrow(() => host.ensureStarted());
  assert.equal(host.state, 'failed');
  assert.deepEqual(revoked, ['blob:test/0']);

  const waited = await host.whenReady().then(() => null, (e) => e);
  assert.ok(waited instanceof EngineStartError);
  assert.equal(host.state, 'failed');
  const called = await host.call('report').then(() => null, (e) => e);
  assert.ok(called instanceof EngineStartError);

  // The restart after a reset runs from a timer: it must end in failed too, answering its waiters.
  host.reset({ restart: true });
  const queued = host.whenReady().then(() => null, (e) => e);
  assert.doesNotThrow(() => tick(0));
  assert.ok((await queued) instanceof EngineStartError);
  assert.equal(host.state, 'failed');
  tick(ENGINE_START_TIMEOUT_MS);
  assert.equal(host.state, 'failed');
  assert.equal(FakeWorker.instances.length, 0);
  assert.deepEqual(revoked, blobs.map((_, i) => 'blob:test/' + i));

  // Try again once the browser allows the worker.
  refuse = false;
  const ready = host.whenReady();
  assert.equal(host.state, 'starting');
  FakeWorker.instances[0].emit({ type: 'loaded' });
  FakeWorker.instances[0].emit({ type: 'ready' });
  await ready;
  assert.equal(host.state, 'ready');
  host.discardNow();
});

test('generation moves on upload start and on reset; a stale reply is dropped', async (t) => {
  const h = held();
  const { host } = setup(t, autoEngine(h.handler));
  const g = host.generation;
  assert.equal(host.beginUpload(), g + 1);
  const p = host.call('report');
  await flush();
  assert.equal(host.busy, true);
  host.reset({ restart: true });
  assert.equal(host.generation, g + 2);
  assert.deepEqual(await p, { status: 404, detail: MSG_NO_REPORT });
  h.waiting[0]({ status: 200, json: '{}' });
  await flush();
  assert.equal(host.busy, false);
  assert.equal(host.state, 'starting');
  host.discardNow();
});

test('reset answers: aborted upload AbortError, other upload 409 MSG_UPLOAD_SUPERSEDED, other calls 404 MSG_NO_REPORT', async (t) => {
  const h = held();
  const { host } = setup(t, autoEngine(h.handler));
  const ctl = new AbortController();
  const a = host.call('load', { filename: 'a.xlsx', data: new ArrayBuffer(1) }, {
    signal: ctl.signal, onPosted: () => ctl.abort(),
  }).then(() => null, (e) => e);
  const b = host.call('load', { filename: 'b.xlsx', data: new ArrayBuffer(1) });
  const c = host.call('report');
  await flush();
  host.reset({ restart: true });
  const err = await a;
  assert.equal(err.name, 'AbortError');
  assert.deepEqual(await b, { status: 409, detail: MSG_UPLOAD_SUPERSEDED });
  assert.deepEqual(await c, { status: 404, detail: MSG_NO_REPORT });
  host.discardNow();
});

test('reset clears dirty and crashed, terminates, calls onReset; restart true is starting at once and an early call waits for the new worker', async (t) => {
  const h = held();
  const { host, state, tick } = setup(t, autoEngine(h.handler));
  const p = host.call('load', { filename: 'a.xlsx', data: new ArrayBuffer(1) });
  await flush();
  assert.equal(host.dirty, true);
  host.reset({ restart: true });
  await p;
  assert.equal(host.dirty, false);
  assert.equal(FakeWorker.instances[0].terminated, true);
  assert.equal(state.resets, 1);
  assert.equal(host.state, 'starting');
  const early = host.call('report');
  assert.equal(FakeWorker.instances.length, 1);
  tick(0);
  assert.equal(FakeWorker.instances.length, 2);
  await flush();
  assert.equal(FakeWorker.instances[1].posted.at(-1).message.op, 'report');
  h.waiting.at(-1)({ status: 200 });
  assert.equal((await early).status, 200);

  // a crash with nothing pending, then reset({restart:false}) clears crashed
  FakeWorker.instances[1].fail(new Error('x'));
  assert.equal(host.crashed, true);
  host.reset({ restart: false });
  assert.equal(host.crashed, false);
  assert.equal(host.state, 'stopped');
  host.discardNow();
});

test('every worker start clears dirty', async (t) => {
  const h = held();
  const { host, tick } = setup(t, autoEngine(h.handler));
  const p = host.call('load', { filename: 'a.xlsx', data: new ArrayBuffer(1) });
  await flush();
  assert.equal(host.dirty, true);
  FakeWorker.instances[0].fail(new Error('x'));
  await p;
  tick(0);
  await flush();
  assert.equal(host.dirty, false);
  assert.equal(host.epoch, 2);
  host.discardNow();
});

for (const how of ['error', 'fatal']) {
  test(`a crash (${how}) with calls pending answers 500 (pdf MSG_PDF_FAILED, others MSG_SERVER_ERROR) and restarts`, async (t) => {
    const h = held();
    const { host, tick } = setup(t, autoEngine(h.handler));
    const pdf = host.call('pdf');
    const report = host.call('report');
    await flush();
    const w = FakeWorker.instances[0];
    if (how === 'error') w.fail(new Error('x'));
    else w.emit({ type: 'fatal' });
    assert.deepEqual(await pdf, { status: 500, detail: MSG_PDF_FAILED });
    assert.deepEqual(await report, { status: 500, detail: MSG_SERVER_ERROR });
    assert.equal(host.crashed, false);
    tick(0);
    assert.equal(FakeWorker.instances.length, 2);
    host.discardNow();
  });
}

test('a crash with nothing pending sets crashed; takeCrashed returns true once', async (t) => {
  const { host } = setup(t, autoEngine(() => ({ status: 200 })));
  await host.whenReady();
  FakeWorker.instances[0].fail(new Error('x'));
  assert.equal(host.crashed, true);
  assert.equal(host.takeCrashed(), true);
  assert.equal(host.takeCrashed(), false);
  FakeWorker.instances[0].emit({ type: 'fatal' }); // old worker: ignored
  assert.equal(host.crashed, false);
  host.discardNow();
  await host.whenReady().then(() => null, () => null);
});

test('clearCrashed clears the flag after another crash', async (t) => {
  const { host, tick } = setup(t, autoEngine(() => ({ status: 200 })));
  await host.whenReady();
  FakeWorker.instances[0].fail(new Error('x'));
  tick(0);
  await flush();
  FakeWorker.instances[1].emit({ type: 'fatal' });
  assert.equal(host.crashed, true);
  host.clearCrashed();
  assert.equal(host.crashed, false);
  host.discardNow();
});

test('a reply with restart answers its own call and restarts the worker', async (t) => {
  const { host, tick } = setup(t, autoEngine(() => (
    { status: 500, detail: MSG_SERVER_ERROR, restart: true })));
  const reply = await host.call('load', { filename: 'a.xlsx', data: new ArrayBuffer(1) });
  assert.deepEqual(reply, { status: 500, detail: MSG_SERVER_ERROR });
  assert.equal('restart' in reply, false);
  assert.equal(FakeWorker.instances[0].terminated, true);
  assert.equal(host.crashed, false);
  tick(0);
  assert.equal(FakeWorker.instances.length, 2);
  host.discardNow();
});

test('discardNow cancels a queued restart, stops a starting worker, answers waiting calls and leaves stopped', async (t) => {
  const a = setup(t, autoEngine(() => ({ status: 200 })));
  await a.host.whenReady();
  a.host.reset({ restart: true });
  a.host.discardNow();
  a.tick(0);
  assert.equal(FakeWorker.instances.length, 1);
  assert.equal(a.host.state, 'stopped');

  const { host, tick } = setup(t);
  const call = host.call('report');
  const bare = host.whenReady().catch((e) => e);
  host.discardNow();
  assert.equal(FakeWorker.instances[0].terminated, true);
  assert.deepEqual(await call, { status: 404, detail: MSG_NO_REPORT });
  assert.ok((await bare) instanceof EngineStartError);
  tick(180000);
  assert.equal(host.state, 'stopped');
  const next = host.call('report');
  assert.equal(FakeWorker.instances.length, 2);
  host.discardNow();
  await next;
});

test('onPosted runs once, right after the post, and never for a call answered before it', async (t) => {
  const { host } = setup(t, autoEngine(() => new Promise(() => {})));
  const seen = [];
  host.call('report', {}, { onPosted: () => seen.push(FakeWorker.instances[0].posted.length) });
  assert.deepEqual(seen, []);
  await flush();
  assert.deepEqual(seen, [2]);
  await flush();
  assert.deepEqual(seen, [2]);

  const other = setup(t);
  let called = 0;
  const p = other.host.call('report', {}, { onPosted: () => { called += 1; } });
  other.host.reset({ restart: true });
  await p;
  await flush();
  assert.equal(called, 0);
  other.host.discardNow();
  host.discardNow();
});

test('a csp message is logged as [fmea-engine] CSP blocked: <directive>', async (t) => {
  const { host, logs } = setup(t);
  host.ensureStarted();
  FakeWorker.instances[0].emit({ type: 'csp', directive: 'connect-src' });
  assert.deepEqual(logs, ['[fmea-engine] CSP blocked: connect-src']);
  host.discardNow();
});
