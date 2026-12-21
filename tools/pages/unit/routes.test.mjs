import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createBrowserServer } from '../../../frontend/src/engine/browserServer.js';
import {
  MSG_NOT_FOUND, MSG_BAD_REQUEST_FORMAT, MSG_NO_REPORT, MSG_EMAIL_UNAVAILABLE, MSG_EXPORT_BLOCKED,
  MSG_SERVER_ERROR, MSG_PDF_FAILED, MSG_NOT_SIGNED_IN, MSG_INCOMPLETE, MSG_UPLOAD_SUPERSEDED,
} from '../../../frontend/src/engine/serverMessages.js';
import {
  FakeWorker, FakeStorage, FakeFileReader, autoEngine, gateFetch, makeClock, fakePdfBytes, fakeFile,
} from './fakes.mjs';

const data = JSON.parse(readFileSync(new URL('./gate-vectors.json', import.meta.url), 'utf8'));
const V = data.vectors.find((x) => x.name === 'match-accented-password');

const workerUrl = 'https://site.invalid/assets/engine.worker-0.js';
const indexURL = 'https://site.invalid/engine/py-314.0.8-000000000000/';
const engine = {
  indexURL,
  coreURL: 'https://site.invalid/engine/fmea-core-000000000000.json',
  assetsURL: 'https://site.invalid/engine/fmea-assets-000000000000.json',
  packages: ['pydantic'],
};
const delay = (ms) => new Promise((r) => setTimeout(r, ms));
const flush = () => new Promise((r) => setImmediate(r));
const hold = () => new Promise(() => {});
const pdf = fakePdfBytes();

let key;
let clock;
let handler;
let blobs;
let revoked;
beforeEach(() => {
  key = 'test-' + crypto.randomUUID();
  clock = makeClock(1700000000000);
  FakeWorker.instances.length = 0;
  FakeFileReader.instances.length = 0;
  handler = () => ({ status: 404, detail: MSG_NO_REPORT });
});

function spyUrls(t) {
  blobs = [];
  revoked = [];
  t.mock.method(URL, 'createObjectURL', (blob) => {
    blobs.push(blob);
    return 'blob:test/' + blobs.length;
  });
  t.mock.method(URL, 'revokeObjectURL', (url) => { revoked.push(url); });
}
const pdfBlobs = () => blobs.filter((b) => b.type === 'application/pdf');
const pdfUrlOf = (blob) => 'blob:test/' + (blobs.indexOf(blob) + 1);

function tab(t, over = {}) {
  const storage = over.storage ?? new FakeStorage();
  const s = createBrowserServer({
    workerUrl,
    engine,
    markerKey: key,
    WorkerImpl: autoEngine((op, args) => handler(op, args)),
    FileReaderImpl: FakeFileReader.scripted({ progress: [[4, 8]] }),
    maxUploadMb: 20,
    storage,
    Channel: BroadcastChannel,
    now: clock.now,
    fetchGate: gateFetch({ body: { v: 1, hash: V.hash } }),
    ...over,
  });
  s.storage = storage;
  t.after(() => s.close());
  return s;
}

const post = (body, extra = {}) => ({ method: 'POST', body, ...extra });
const login = (s) =>
  s.engineFetch('/api/auth/login', post(JSON.stringify({ username: 'admin', password: V.password })));
const dirty = (s) => s.host.call('load', { filename: 'SYNTHETIC.xlsx', data: new ArrayBuffer(8) });
const upload = (s, opts) => s.engineUpload(fakeFile(new Uint8Array(8), 'SYNTHETIC.xlsx'), opts);
const signedIn = async (t, over) => {
  const s = tab(t, over);
  await login(s);
  return s;
};
const allPosted = () => FakeWorker.instances.flatMap((w) => w.posted.map((p) => p.message));
const calls = (op) => allPosted().filter((m) => m.type === 'call' && (op === undefined || m.op === op));
const terminated = () => FakeWorker.instances.filter((w) => w.terminated);
async function until(fn) {
  for (let i = 0; i < 200 && !fn(); i += 1) await delay(5);
  assert.ok(fn(), 'condition was not reached');
}
const bytesOf = async (response) => Buffer.from(await response.arrayBuffer());

test('unknown routes answer 404 Not found. without a request', async (t) => {
  const fetchSpy = t.mock.method(globalThis, 'fetch');
  const s = tab(t);
  for (const [method, path] of [['POST', '/api/workbook'], ['GET', '/api/health'], ['PUT', '/api/report']]) {
    const r = await s.engineFetch(path, { method });
    assert.equal(r.status, 404);
    assert.deepEqual(await r.json(), { detail: MSG_NOT_FOUND });
  }
  assert.equal(fetchSpy.mock.callCount(), 0);
  assert.equal(calls().length, 0);
});

test('a download other than 0 or 1 answers 422', async (t) => {
  const s = await signedIn(t);
  for (const path of ['/api/report/pdf?download=true', '/api/report/pdf?download=2', '/api/report/pdf']) {
    const r = await s.engineFetch(path);
    assert.equal(r.status, 422);
    assert.deepEqual(await r.json(), { detail: MSG_BAD_REQUEST_FORMAT });
  }
  assert.equal(calls('pdf').length, 0);
});

test('report, accept and email forward to the worker and wrap the reply', async (t) => {
  const s = await signedIn(t);
  handler = (op, args) => {
    if (op === 'report') return { status: 200, json: '{"report_id":"r1"}' };
    if (op === 'accept') return { status: 200, json: JSON.stringify({ got: args.body }) };
    if (op === 'email') return { status: 501, detail: MSG_EMAIL_UNAVAILABLE };
    return { status: 409, detail: MSG_EXPORT_BLOCKED, errorCount: 3 };
  };
  const r = await s.engineFetch('/api/report');
  assert.equal(r.status, 200);
  assert.equal(r.headers.get('Content-Type'), 'application/json');
  assert.equal(await r.text(), '{"report_id":"r1"}');
  const body = JSON.stringify({ issue_id: 'i1', accepted: true });
  const a = await s.engineFetch('/api/report/issues/acceptance', post(body));
  assert.equal(await a.text(), JSON.stringify({ got: body }));
  assert.equal(calls('accept')[0].args.body, body);
  const e = await s.engineFetch('/api/report/email', post('{}'));
  assert.equal(e.status, 501);
  assert.deepEqual(await e.json(), { detail: MSG_EMAIL_UNAVAILABLE });
  const p = await s.engineFetch('/api/report/pdf?download=1');
  assert.equal(p.status, 409);
  assert.deepEqual(await p.json(), { detail: MSG_EXPORT_BLOCKED, error_count: 3 });
});

test('pdf 200 is an application/pdf Blob; the next call sends haveVersion and reuses the Blob', async (t) => {
  spyUrls(t);
  const s = await signedIn(t);
  let n = 0;
  handler = () => (n++ === 0 ? { status: 200, pdf: pdf.slice().buffer, pdfVersion: 1 } : { status: 200, pdfVersion: 1 });
  const r1 = await s.engineFetch('/api/report/pdf?download=0');
  assert.equal(r1.status, 200);
  assert.equal(r1.headers.get('Content-Type'), 'application/pdf');
  assert.ok((await bytesOf(r1)).equals(Buffer.from(pdf)));
  const r2 = await s.engineFetch('/api/report/pdf?download=1');
  assert.equal(r2.headers.get('Content-Type'), 'application/pdf');
  assert.ok((await bytesOf(r2)).equals(Buffer.from(pdf)));
  assert.deepEqual(calls('pdf').map((m) => m.args.haveVersion), [null, 1]);
});

test('two pdf calls of one version share one Blob and one object URL', async (t) => {
  spyUrls(t);
  const s = await signedIn(t);
  let n = 0;
  let release;
  const gate = new Promise((r) => { release = r; });
  handler = async () => {
    if (n++ === 0) return { status: 200, pdf: pdf.slice().buffer, pdfVersion: 1 };
    await gate;
    return { status: 200, pdf: pdf.slice().buffer, pdfVersion: 1 };
  };
  const p1 = s.engineFetch('/api/report/pdf?download=0');
  const p2 = s.engineFetch('/api/report/pdf?download=0');
  await p1;
  const before = s.pdfUrl();
  release();
  await p2;
  assert.deepEqual(calls('pdf').map((m) => m.args.haveVersion), [null, null]);
  assert.equal(s.pdfUrl(), before);
  assert.equal(pdfBlobs().length, 1);
  assert.equal(pdfBlobs()[0].type, 'application/pdf');
  assert.ok(!revoked.includes(before));
});

test('a reset revokes the PDF object URL', async (t) => {
  spyUrls(t);
  const s = await signedIn(t);
  handler = (op) => (op === 'pdf' ? { status: 200, pdf: pdf.slice().buffer, pdfVersion: 1 } : { status: 200, json: '{}' });
  await s.engineFetch('/api/report/pdf?download=0');
  const url = s.pdfUrl();
  assert.ok(url);
  await dirty(s);
  const r = await s.engineFetch('/api/workbook', { method: 'DELETE' });
  assert.equal(r.status, 204);
  assert.ok(revoked.includes(url));
  assert.equal(s.pdfUrl(), null);
});

test('a new pdf version replaces the Blob and revokes the old URL', async (t) => {
  spyUrls(t);
  const s = await signedIn(t);
  let version = 0;
  handler = () => {
    version += 1;
    const bytes = new Uint8Array([...pdf, version]);
    return { status: 200, pdf: bytes.buffer, pdfVersion: version };
  };
  await s.engineFetch('/api/report/pdf?download=0');
  const first = s.pdfUrl();
  const r2 = await s.engineFetch('/api/report/pdf?download=0');
  assert.equal((await bytesOf(r2)).at(-1), 2);
  assert.ok(revoked.includes(first));
  const second = s.pdfUrl();
  assert.notEqual(second, first);
  assert.equal(pdfBlobs().length, 2);
  assert.equal(second, pdfUrlOf(pdfBlobs()[1]));
  assert.equal(revoked.filter((u) => u === first).length, 1);
});

test('DELETE when dirty resets and answers 204 at once; when clean waits for ready; a failed start answers 503', async (t) => {
  const d = await signedIn(t);
  await dirty(d);
  const r = await d.engineFetch('/api/workbook', { method: 'DELETE' });
  assert.equal(r.status, 204);
  assert.equal(d.host.state, 'starting');

  FakeWorker.instances.length = 0;
  const c = await signedIn(t, { WorkerImpl: FakeWorker });
  let settled = false;
  const pending = c.engineFetch('/api/workbook', { method: 'DELETE' }).then((x) => { settled = true; return x; });
  await delay(20);
  assert.equal(settled, false);
  FakeWorker.instances[0].emit({ type: 'loaded' });
  FakeWorker.instances[0].emit({ type: 'ready' });
  assert.equal((await pending).status, 204);

  class Failing extends FakeWorker {
    constructor(url, options) {
      super(url, options);
      queueMicrotask(() => this.emit({ type: 'failed' }));
    }
  }
  const f = await signedIn(t, { WorkerImpl: Failing });
  const fr = await f.engineFetch('/api/workbook', { method: 'DELETE' });
  assert.equal(fr.status, 503);
  assert.equal(await fr.text(), '');
});

test('after a crash the next report call answers 500 at once and the one after it 404; DELETE clears crashed', async (t) => {
  const s = await signedIn(t);
  const live = () => FakeWorker.instances.filter((w) => !w.terminated).at(-1);
  assert.equal((await s.engineFetch('/api/report')).status, 404);
  live().fail(new Error('x'));
  let before = calls().length;
  let r = await s.engineFetch('/api/report');
  assert.equal(r.status, 500);
  assert.deepEqual(await r.json(), { detail: MSG_SERVER_ERROR });
  assert.equal(calls().length, before);
  r = await s.engineFetch('/api/report');
  assert.equal(r.status, 404);
  assert.deepEqual(await r.json(), { detail: MSG_NO_REPORT });
  await delay(20);
  live().fail(new Error('x'));
  before = calls().length;
  r = await s.engineFetch('/api/report/pdf?download=0');
  assert.equal(r.status, 500);
  assert.deepEqual(await r.json(), { detail: MSG_PDF_FAILED });
  assert.equal(calls().length, before);
  await delay(20);
  live().fail(new Error('x'));
  r = await s.engineFetch('/api/workbook', { method: 'DELETE' });
  assert.equal(r.status, 204);
  r = await s.engineFetch('/api/report');
  assert.equal(r.status, 404);
  assert.deepEqual(await r.json(), { detail: MSG_NO_REPORT });
});

test('engineUpload rejects AbortError when the signal is already aborted', async (t) => {
  const s = await signedIn(t);
  await assert.rejects(upload(s, { signal: AbortSignal.abort() }), { name: 'AbortError' });
  assert.equal(FakeFileReader.instances.length, 0);
});

test('engineUpload answers 401 when not signed in', async (t) => {
  const s = tab(t);
  const r = await upload(s, {});
  assert.equal(r.status, 401);
  assert.deepEqual(await r.json(), { detail: MSG_NOT_SIGNED_IN });
  assert.equal(FakeFileReader.instances.length, 0);
});

test('engineUpload reports progress below 1, then 1', async (t) => {
  const s = await signedIn(t, { FileReaderImpl: FakeFileReader.scripted({ progress: [[4, 8], [8, 8]] }) });
  handler = () => ({ status: 200, json: '{}' });
  const seen = [];
  const r = await upload(s, { onProgress: (v) => seen.push(v) });
  assert.equal(r.status, 200);
  assert.deepEqual(seen, [0.5, 1]);
});

test('engineUpload: a read error answers 400 MSG_INCOMPLETE and posts nothing', async (t) => {
  const s = await signedIn(t, { FileReaderImpl: FakeFileReader.scripted({ outcome: 'error' }) });
  const r = await upload(s, {});
  assert.equal(r.status, 400);
  assert.deepEqual(await r.json(), { detail: MSG_INCOMPLETE });
  assert.equal(s.host.dirty, false);
  assert.equal(terminated().length, 0);
  assert.equal(calls('load').length, 0);
});

test('an abort during the read rejects AbortError without a reset', async (t) => {
  const s = await signedIn(t, { FileReaderImpl: FakeFileReader.scripted({ outcome: 'hold' }) });
  const ac = new AbortController();
  const p = upload(s, { signal: ac.signal });
  await flush();
  ac.abort();
  await assert.rejects(p, { name: 'AbortError' });
  assert.equal(FakeFileReader.instances[0].aborted, true);
  assert.equal(terminated().length, 0);
});

test('an abort after the hand-over resets and rejects AbortError', async (t) => {
  const s = await signedIn(t);
  handler = (op) => (op === 'load' ? hold() : { status: 404, detail: MSG_NO_REPORT });
  const ac = new AbortController();
  const p = upload(s, { signal: ac.signal });
  await until(() => calls('load').length === 1);
  ac.abort();
  await assert.rejects(p, { name: 'AbortError' });
  assert.equal(FakeWorker.instances[0].terminated, true);
  assert.equal(s.host.state, 'starting');
});

test('a generation moved during the read answers 409 MSG_UPLOAD_SUPERSEDED and sends nothing', async (t) => {
  const s = await signedIn(t, { FileReaderImpl: FakeFileReader.scripted({ outcome: 'hold' }) });
  const p = upload(s, {});
  await flush();
  s.host.reset({ restart: true });
  FakeFileReader.instances[0].load();
  const r = await p;
  assert.equal(r.status, 409);
  assert.deepEqual(await r.json(), { detail: MSG_UPLOAD_SUPERSEDED });
  assert.equal(calls('load').length, 0);
});

test('an upload while a call runs resets first', async (t) => {
  const s = await signedIn(t);
  handler = (op) => (op === 'pdf' ? hold() : { status: 200, json: '{"ok":1}' });
  const pending = s.engineFetch('/api/report/pdf?download=0');
  await until(() => calls('pdf').length === 1);
  const r = await upload(s, {});
  const old = await pending;
  assert.equal(old.status, 404);
  assert.deepEqual(await old.json(), { detail: MSG_NO_REPORT });
  assert.equal(FakeWorker.instances[0].terminated, true);
  assert.ok(FakeWorker.instances[1].posted.some((p) => p.message.op === 'load'));
  assert.equal(r.status, 200);
});

test('the workbook buffer is transferred, not copied', async (t) => {
  const s = await signedIn(t);
  handler = () => ({ status: 200, json: '{}' });
  await upload(s, {});
  const posted = FakeWorker.instances.flatMap((w) => w.posted).find((p) => p.message.op === 'load');
  assert.equal(posted.message.args.data, FakeFileReader.instances[0].result);
  assert.equal(posted.transfer[0], posted.message.args.data);
  assert.equal(posted.message.args.filename, 'SYNTHETIC.xlsx');
});

test('a failed engine start during an upload answers 503', async (t) => {
  class Failing extends FakeWorker {
    constructor(url, options) {
      super(url, options);
      queueMicrotask(() => this.emit({ type: 'failed' }));
    }
  }
  const s = await signedIn(t, { WorkerImpl: Failing });
  const r = await upload(s, {});
  assert.equal(r.status, 503);
  assert.equal(await r.text(), '');
});

test('an aborted init.signal rejects AbortError', async (t) => {
  const s = await signedIn(t);
  handler = () => hold();
  const ac = new AbortController();
  const p = s.engineFetch('/api/report', { signal: ac.signal });
  await until(() => calls('report').length === 1);
  ac.abort();
  await assert.rejects(p, { name: 'AbortError' });
  await assert.rejects(s.engineFetch('/api/report', { signal: AbortSignal.abort() }), { name: 'AbortError' });
});
