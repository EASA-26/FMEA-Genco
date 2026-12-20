import { test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
  createBrowserServer, IDLE_LIMIT_MS, ASK_WAIT_MS, OUT_GRACE_MS, GATE_TIMEOUT_MS, LOGIN_WINDOW_MS, ME_PAYLOAD,
} from '../../../frontend/src/engine/browserServer.js';
import {
  MSG_NOT_SIGNED_IN, MSG_LOGIN_FAILED, MSG_LOGIN_RATE_LIMITED, MSG_BAD_REQUEST_FORMAT, MSG_NO_REPORT,
} from '../../../frontend/src/engine/serverMessages.js';
import {
  FakeWorker, FakeStorage, autoEngine, gateFetch, makeClock,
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

let key;
let clock;
beforeEach(() => {
  key = 'test-' + crypto.randomUUID();
  clock = makeClock(1700000000000);
  FakeWorker.instances.length = 0;
});

const autoNoReport = () => autoEngine(() => ({ status: 404, detail: MSG_NO_REPORT }));

function tab(t, over = {}) {
  const storage = over.storage ?? new FakeStorage();
  const s = createBrowserServer({
    workerUrl,
    engine,
    markerKey: key,
    WorkerImpl: autoNoReport(),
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

const post = (body) => ({ method: 'POST', body });
const login = (s, username = 'admin', password = V.password) =>
  s.engineFetch('/api/auth/login', post(JSON.stringify({ username, password })));
const getMe = (s) => s.engineFetch('/api/auth/me');
const dirty = (s) => s.host.call('load', { filename: 'SYNTHETIC.xlsx', data: new ArrayBuffer(8) });
const marker = (s) => s.storage.getItem(key);

function listen(t) {
  const msgs = [];
  const ch = new BroadcastChannel(key);
  ch.onmessage = (e) => msgs.push(e.data);
  t.after(() => ch.close());
  ch.send = (m) => ch.postMessage(m);
  return { msgs, ch };
}

const alive = () => FakeWorker.instances.filter((w) => !w.terminated);

test('the marker is exactly {"v":1,"at":now} after sign-in', async (t) => {
  const s = tab(t);
  const r = await login(s);
  assert.equal(r.status, 200);
  assert.deepEqual(await r.json(), ME_PAYLOAD);
  assert.equal(marker(s), JSON.stringify({ v: 1, at: clock.now() }));
});

test('the marker expires after 60 minutes; getMe answers 401 and removes it', async (t) => {
  const s = tab(t);
  await login(s);
  clock.advance(IDLE_LIMIT_MS);
  assert.equal((await getMe(s)).status, 200);
  clock.advance(IDLE_LIMIT_MS + 1);
  const r = await getMe(s);
  assert.equal(r.status, 401);
  assert.deepEqual(await r.json(), { detail: MSG_NOT_SIGNED_IN });
  assert.equal(marker(s), null);
});

test('getMe and signed-in calls refresh at', async (t) => {
  const s = tab(t);
  await login(s);
  clock.advance(600000);
  await getMe(s);
  assert.equal(marker(s), JSON.stringify({ v: 1, at: clock.now() }));
  clock.advance(600000);
  await s.engineFetch('/api/report');
  assert.equal(marker(s), JSON.stringify({ v: 1, at: clock.now() }));
});

test('logout resets the engine, removes the marker and sends out; 204 when valid, 401 otherwise', async (t) => {
  const { msgs } = listen(t);
  const s = tab(t);
  await login(s);
  await dirty(s);
  assert.equal(s.host.dirty, true);
  const r = await s.engineFetch('/api/auth/logout', post());
  assert.equal(r.status, 204);
  assert.equal(marker(s), null);
  assert.equal(s.host.dirty, false);
  assert.equal(s.host.state, 'starting');
  await delay(20);
  assert.ok(msgs.some((m) => m.type === 'out'));
  const r2 = await s.engineFetch('/api/auth/logout', post());
  assert.equal(r2.status, 401);
});

test('a tab without a marker asks once, waits 200 ms and adopts the newest valid at', async (t) => {
  const { msgs } = listen(t);
  const a = tab(t);
  await login(a);
  const b = tab(t);
  const asks = () => msgs.filter((m) => m.type === 'ask').length;
  const t0 = performance.now();
  const r = await getMe(b);
  assert.equal(r.status, 200);
  assert.ok(performance.now() - t0 >= ASK_WAIT_MS - 5, 'waited the ask time');
  assert.equal(asks(), 1);
  await getMe(b);
  assert.equal(asks(), 1);
});

test('a tab holding at keeps it on an older at and adopts a newer one', async (t) => {
  const { ch } = listen(t);
  const at = clock.now();
  const storage = new FakeStorage();
  storage.setItem(key, JSON.stringify({ v: 1, at }));
  const b = tab(t, { storage });
  ch.send({ type: 'at', at: at - 60000 });
  await delay(30);
  assert.equal(marker(b), JSON.stringify({ v: 1, at }));
  clock.advance(120000);
  ch.send({ type: 'at', at: at + 60000 });
  await delay(30);
  assert.equal(marker(b), JSON.stringify({ v: 1, at: at + 60000 }));
});

test('with no answer the asking tab answers 401', async (t) => {
  const { msgs } = listen(t);
  const s = tab(t);
  const r = await getMe(s);
  assert.equal(r.status, 401);
  await delay(20);
  assert.equal(msgs.filter((m) => m.type === 'ask').length, 1);
});

test('a sign-in sends at; other tabs adopt it and keep their engines (D4)', async (t) => {
  const { msgs } = listen(t);
  const a = tab(t);
  await login(a);
  await dirty(a);
  clock.advance(60000);
  const b = tab(t);
  await login(b);
  await delay(20);
  assert.ok(msgs.some((m) => m.type === 'at' && m.at === clock.now()));
  assert.equal(marker(a), JSON.stringify({ v: 1, at: clock.now() }));
  assert.equal(FakeWorker.instances[0].terminated, false);
  assert.equal(a.host.dirty, true);
});

test('activity sends at most one at a minute per tab', async (t) => {
  const { msgs } = listen(t);
  const s = tab(t);
  await login(s);
  await delay(20);
  msgs.length = 0;
  for (let i = 0; i < 3; i += 1) {
    clock.advance(10000);
    await getMe(s);
  }
  await delay(20);
  assert.equal(msgs.filter((m) => m.type === 'at').length, 0);
  clock.advance(30000);
  await getMe(s);
  await delay(20);
  assert.equal(msgs.filter((m) => m.type === 'at').length, 1);
});

test('out removes every other tab\'s marker and resets its engine without restart; its next call gets 401', async (t) => {
  const a = tab(t);
  const b = tab(t);
  await login(a);
  await login(b);
  await dirty(b);
  await delay(20); // let the sign-in messages settle before the sign-out
  const bWorker = FakeWorker.instances[0];
  await a.engineFetch('/api/auth/logout', post());
  await delay(20);
  assert.equal(marker(b), null);
  assert.equal(b.host.state, 'stopped');
  assert.equal(bWorker.terminated, true);
  assert.equal(alive().length, 1, 'only the logging-out tab restarted');
  const r = await b.engineFetch('/api/report');
  assert.equal(r.status, 401);
});

test('after a sign-out, an at sent before the other tabs heard out is ignored; a later sign-in is adopted', async (t) => {
  // Final review A4/B2: a third tab's activity at, posted just before it heard the out, must not
  // sign the tab that signed out (or the tab that heard the out) in again.
  const grace = OUT_GRACE_MS;
  assert.equal(grace, 2 * ASK_WAIT_MS);
  const { ch } = listen(t);
  const a = tab(t);
  const b = tab(t);
  await login(a);
  await delay(20);
  assert.notEqual(marker(b), null);
  const out = clock.now();
  await a.engineFetch('/api/auth/logout', post());
  await delay(20);
  assert.equal(marker(a), null);
  assert.equal(marker(b), null);
  clock.advance(grace);
  ch.send({ type: 'at', at: out });
  ch.send({ type: 'at', at: out + grace });
  await delay(30);
  assert.equal(marker(a), null, 'the tab that signed out stays signed out');
  assert.equal(marker(b), null, 'the tab that heard out stays signed out');
  clock.advance(1);
  ch.send({ type: 'at', at: clock.now() });
  await delay(30);
  assert.equal(marker(a), JSON.stringify({ v: 1, at: clock.now() }));
  assert.equal(marker(b), JSON.stringify({ v: 1, at: clock.now() }));
});

test('other message shapes, a future at and an at older than 60 minutes are ignored', async (t) => {
  const { msgs, ch } = listen(t);
  const b = tab(t);
  await login(b);
  await dirty(b);
  const c = tab(t);
  await delay(20);
  msgs.length = 0;
  const before = marker(b);
  const generation = b.host.generation;
  const now = clock.now();
  for (const m of [
    { type: 'at', at: now + 1 },
    { type: 'at', at: now - IDLE_LIMIT_MS - 1 },
    { type: 'at', at: '5' },
    { type: 'at', at: now, x: 1 },
    { type: 'out', x: 1 },
    { type: 'ask', x: 1 },
    'out',
    null,
  ]) ch.send(m);
  await delay(50);
  assert.equal(marker(c), null);
  assert.equal(marker(b), before);
  assert.equal(b.host.generation, generation);
  assert.equal(b.host.dirty, true);
  assert.deepEqual(msgs, []);
});

test('checkIdle with an expired marker and no newer at removes it and resets a dirty engine', async (t) => {
  const s = tab(t);
  await login(s);
  await dirty(s);
  clock.advance(IDLE_LIMIT_MS + 1);
  await s.checkIdle();
  assert.equal(marker(s), null);
  assert.equal(s.host.state, 'stopped');
  assert.equal(alive().length, 0);
});

test('checkIdle keeps the marker and the engine when another tab answers the ask', async (t) => {
  const { ch } = listen(t);
  ch.onmessage = (e) => { if (e.data?.type === 'ask') ch.send({ type: 'at', at: clock.now() }); };
  const s = tab(t);
  await login(s);
  await dirty(s);
  clock.advance(IDLE_LIMIT_MS + 1);
  await s.checkIdle();
  assert.equal(marker(s), JSON.stringify({ v: 1, at: clock.now() }));
  assert.equal(s.host.state, 'ready');
  assert.equal(s.host.dirty, true);
  assert.equal(alive().length, 1);
});

test('checkIdle on a not dirty engine removes the marker without reset', async (t) => {
  const s = tab(t);
  await login(s);
  const generation = s.host.generation;
  clock.advance(IDLE_LIMIT_MS + 1);
  await s.checkIdle();
  assert.equal(marker(s), null);
  assert.equal(s.host.generation, generation);
});

test('checkIdle without a marker sends nothing', async (t) => {
  const { msgs } = listen(t);
  const s = tab(t);
  await s.checkIdle();
  await delay(20);
  assert.deepEqual(msgs, []);
});

const BAD_GATES = [
  ['fetch error', () => gateFetch({ fail: true })],
  ['status 404', () => gateFetch({ status: 404, body: { v: 1, hash: V.hash } })],
  ['no answer in 30 s', () => gateFetch({ hang: true })],
  ['wrong version', () => gateFetch({ body: { v: 2, hash: V.hash } })],
  ['hash not a string', () => gateFetch({ body: { v: 1, hash: 5 } })],
  ['extra key', () => gateFetch({ body: { v: 1, hash: V.hash, x: 1 } })],
  ['not json', () => gateFetch({ body: 'not json' })],
];
for (const [name, make] of BAD_GATES) {
  test('gate.json that cannot be loaded answers 503 and counts nothing: ' + name, async (t) => {
    const hang = name === 'no answer in 30 s';
    if (hang) t.mock.timers.enable({ apis: ['setTimeout'] });
    let current = make();
    const bad = current;
    const s = tab(t, { fetchGate: (o) => current(o) });
    const p = login(s);
    if (hang) {
      await flush();
      t.mock.timers.tick(GATE_TIMEOUT_MS);
      await flush();
      t.mock.timers.tick(GATE_TIMEOUT_MS);
    }
    const r = await p;
    assert.equal(r.status, 503);
    assert.equal(await r.text(), '');
    assert.ok(bad.calls >= 2, 'the sign-in fetched again');
    current = gateFetch({ body: { v: 1, hash: V.hash } });
    assert.equal((await login(s)).status, 200);
  });
}

test('five failures then 429 even with the right password; a success clears the count', async (t) => {
  const s = tab(t);
  for (let i = 0; i < 5; i += 1) {
    const r = await login(s, 'admin', 'wrong');
    assert.equal(r.status, 401);
    assert.deepEqual(await r.json(), { detail: MSG_LOGIN_FAILED });
  }
  const limited = await login(s);
  assert.equal(limited.status, 429);
  assert.deepEqual(await limited.json(), { detail: MSG_LOGIN_RATE_LIMITED });
  clock.advance(LOGIN_WINDOW_MS);
  assert.equal((await login(s)).status, 200);
  for (let i = 0; i < 4; i += 1) assert.equal((await login(s, 'admin', 'wrong')).status, 401);
  assert.equal((await login(s)).status, 200);
  for (let i = 0; i < 5; i += 1) assert.equal((await login(s, 'admin', 'wrong')).status, 401);
});

test('the count is per normalised username: " Admin " shares admin\'s count, another name does not', async (t) => {
  const s = tab(t);
  for (let i = 0; i < 3; i += 1) await login(s, 'admin', 'wrong');
  for (let i = 0; i < 2; i += 1) await login(s, ' Admin ', 'wrong');
  assert.equal((await login(s, 'ADMIN')).status, 429);
  assert.equal((await login(s, 'other', 'wrong')).status, 401);
});

test('sign-in resets only a dirty engine; getMe starts a stopped or failed worker in the background', async (t) => {
  const plain = tab(t, { WorkerImpl: FakeWorker });
  assert.equal((await getMe(plain)).status, 401);
  assert.equal(plain.host.state, 'starting');
  assert.equal(FakeWorker.instances.length, 1);
  plain.close();

  FakeWorker.instances.length = 0;
  const s = tab(t);
  await getMe(s);
  assert.equal(FakeWorker.instances.length, 1);
  await login(s);
  assert.equal(FakeWorker.instances[0].terminated, false);
  await dirty(s);
  await login(s);
  assert.equal(FakeWorker.instances[0].terminated, true);
  await delay(20);
  assert.equal(FakeWorker.instances.length, 2);

  FakeWorker.instances.length = 0;
  class Failing extends FakeWorker {
    constructor(url, options) {
      super(url, options);
      queueMicrotask(() => this.emit({ type: 'failed' }));
    }
  }
  const f = tab(t, { WorkerImpl: Failing });
  await getMe(f);
  assert.equal(FakeWorker.instances.length, 1);
  await getMe(f);
  assert.equal(FakeWorker.instances.length, 2);
});

test('getMe answers ME_PAYLOAD', async (t) => {
  const s = tab(t);
  await login(s);
  const r = await getMe(s);
  assert.equal(r.status, 200);
  assert.equal(r.headers.get('Content-Type'), 'application/json');
  assert.deepEqual(await r.json(), ME_PAYLOAD);
});

test('a signed-in route without a marker answers 401 before reading the body', async (t) => {
  const s = tab(t);
  const r = await s.engineFetch('/api/report/issues/acceptance', {
    method: 'POST',
    get body() { throw new Error('read'); },
  });
  assert.equal(r.status, 401);
  assert.deepEqual(await r.json(), { detail: MSG_NOT_SIGNED_IN });
  assert.ok(FakeWorker.instances.every((w) => !w.posted.some((p) => p.message.type === 'call')));
});

for (const [name, fetchIt] of [
  ['a signed-in call', (s) => s.engineFetch('/api/report')],
  ['getMe', (s) => getMe(s)],
]) {
  test('an expired marker found at ' + name + ' resets a dirty engine with restart true, removes the marker and answers 401', async (t) => {
    const s = tab(t);
    await login(s);
    await dirty(s);
    clock.advance(IDLE_LIMIT_MS + 1);
    const r = await fetchIt(s);
    assert.equal(r.status, 401);
    assert.equal(marker(s), null);
    assert.equal(s.host.dirty, false);
    assert.equal(s.host.state, 'starting');
  });
}

test('login body rules: {} is a counted failure answering 401; "x", [] and {"username": 5} answer 422 and count nothing', async (t) => {
  const s = tab(t);
  for (const body of ['"x"', '[]', '{"username": 5}', '{"password": null}', 'not json']) {
    const r = await s.engineFetch('/api/auth/login', post(body));
    assert.equal(r.status, 422, body);
    assert.deepEqual(await r.json(), { detail: MSG_BAD_REQUEST_FORMAT });
  }
  for (let i = 0; i < 5; i += 1) {
    assert.equal((await s.engineFetch('/api/auth/login', post('{}'))).status, 401);
  }
  assert.equal((await s.engineFetch('/api/auth/login', post('{}'))).status, 429);
});
