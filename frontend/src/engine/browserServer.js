// In-page server, part 1: sign-in, shared marker, open tabs and idle check (spec 4.3, 4.4).
import { credentialsMatch, lockoutKey } from './gate.js';
import { createEngineHost } from './engineHost.js';
import {
  MSG_NOT_SIGNED_IN, MSG_LOGIN_FAILED, MSG_LOGIN_RATE_LIMITED, MSG_NOT_FOUND, MSG_BAD_REQUEST_FORMAT,
} from './serverMessages.js';

export const IDLE_LIMIT_MS = 3600000;
export const ASK_WAIT_MS = 200;
export const ACTIVITY_SEND_MS = 60000;
export const GATE_TIMEOUT_MS = 30000;
export const LOGIN_MAX_FAILURES = 5;
export const LOGIN_WINDOW_MS = 300000;
export const ME_PAYLOAD = { user: { name: 'admin' }, auth_mode: 'local', features: { outlook_email: false } };

const isPlainObject = (v) => v !== null && typeof v === 'object' && !Array.isArray(v);
const hasExactKeys = (obj, keys) => {
  const own = Object.keys(obj);
  return own.length === keys.length && keys.every((k) => Object.prototype.hasOwnProperty.call(obj, k));
};
const jsonResponse = (obj, status = 200) => new Response(JSON.stringify(obj), {
  status, headers: { 'Content-Type': 'application/json' },
});
const emptyResponse = (status) => new Response(null, { status });

export function createBrowserServer({
  workerUrl, engine, markerKey, WorkerImpl, maxUploadMb, storage, Channel, now, fetchGate,
  FileReaderImpl = globalThis.FileReader,
}) {
  void FileReaderImpl; // used by the upload route (a later task)
  const host = createEngineHost({ workerUrl, engine, WorkerImpl, now, maxUploadMb });
  const channel = new Channel(markerKey);
  const failures = new Map();
  let lastSent = null;
  let askWait = null;

  async function loadGate() {
    const controller = new AbortController();
    let timer;
    const timeout = new Promise((resolve) => {
      timer = setTimeout(() => { controller.abort(); resolve(null); }, GATE_TIMEOUT_MS);
    });
    const work = (async () => {
      try {
        const res = await fetchGate({ signal: controller.signal });
        if (res.status !== 200) return null;
        const body = JSON.parse(await res.text());
        if (!isPlainObject(body) || !hasExactKeys(body, ['v', 'hash'])) return null;
        if (body.v !== 1 || typeof body.hash !== 'string') return null;
        return body.hash;
      } catch {
        return null;
      }
    })();
    try {
      return await Promise.race([work, timeout]);
    } finally {
      clearTimeout(timer);
    }
  }
  let gate = loadGate();

  // ---- marker ----
  const markerExists = () => storage.getItem(markerKey) !== null;
  function markerAt() {
    const raw = storage.getItem(markerKey);
    if (raw === null) return null;
    try {
      const parsed = JSON.parse(raw);
      if (isPlainObject(parsed) && hasExactKeys(parsed, ['v', 'at'])
        && parsed.v === 1 && typeof parsed.at === 'number' && Number.isFinite(parsed.at)) return parsed.at;
    } catch { /* not well-formed */ }
    return null;
  }
  const writeMarker = (at) => storage.setItem(markerKey, JSON.stringify({ v: 1, at }));
  function markerValid() {
    const at = markerAt();
    return at !== null && now() - at <= IDLE_LIMIT_MS;
  }
  const post = (message) => channel.postMessage(message);

  channel.addEventListener('message', (event) => {
    const m = event.data;
    if (!isPlainObject(m)) return;
    if (m.type === 'ask' && hasExactKeys(m, ['type'])) {
      if (markerValid()) post({ type: 'at', at: markerAt() });
    } else if (m.type === 'at' && hasExactKeys(m, ['type', 'at'])) {
      const { at } = m;
      if (typeof at !== 'number' || !Number.isFinite(at)) return;
      if (at > now() || now() - at > IDLE_LIMIT_MS) return;
      const own = markerAt();
      if (own === null || at > own) writeMarker(at); // no marker, a malformed one, or an older at
    } else if (m.type === 'out' && hasExactKeys(m, ['type'])) {
      if (markerExists()) {
        storage.removeItem(markerKey);
        host.reset({ restart: false });
      }
    }
  });

  async function signedIn() {
    if (markerValid()) return true;
    post({ type: 'ask' });
    if (!askWait) {
      askWait = new Promise((resolve) => { setTimeout(resolve, ASK_WAIT_MS); })
        .then(() => { askWait = null; });
    }
    await askWait;
    return markerValid();
  }

  function touch() {
    const at = now();
    writeMarker(at);
    if (lastSent === null || at - lastSent >= ACTIVITY_SEND_MS) {
      lastSent = at;
      post({ type: 'at', at });
    }
  }

  function refuse() {
    if (host.dirty) host.reset({ restart: true });
    if (markerExists()) storage.removeItem(markerKey);
    return jsonResponse({ detail: MSG_NOT_SIGNED_IN }, 401);
  }

  async function handleLogin(init) {
    let body;
    try {
      body = typeof init.body === 'string' ? JSON.parse(init.body) : null;
    } catch {
      body = null;
    }
    if (!isPlainObject(body)
      || ('username' in body && typeof body.username !== 'string')
      || ('password' in body && typeof body.password !== 'string')) {
      return jsonResponse({ detail: MSG_BAD_REQUEST_FORMAT }, 422);
    }
    const username = body.username ?? '';
    const password = body.password ?? '';
    let hash = await gate;
    if (hash === null) {
      gate = loadGate();
      hash = await gate;
    }
    if (hash === null) return emptyResponse(503);

    const key = lockoutKey(username);
    const recent = (failures.get(key) ?? []).filter((at) => now() - at < LOGIN_WINDOW_MS);
    failures.set(key, recent);
    if (recent.length >= LOGIN_MAX_FAILURES) return jsonResponse({ detail: MSG_LOGIN_RATE_LIMITED }, 429);
    recent.push(now());
    if (!(await credentialsMatch(username, password, hash))) {
      return jsonResponse({ detail: MSG_LOGIN_FAILED }, 401);
    }
    failures.delete(key);
    if (host.dirty) host.reset({ restart: true });
    const at = now();
    writeMarker(at);
    lastSent = at;
    post({ type: 'at', at });
    return jsonResponse(ME_PAYLOAD);
  }

  async function engineFetch(path, init = {}) {
    const method = (init.method ?? 'GET').toUpperCase();
    const route = String(path).split('?')[0];
    if (route === '/api/auth/me' && method === 'GET') {
      host.ensureStarted();
      if (await signedIn()) {
        touch();
        return jsonResponse(ME_PAYLOAD);
      }
      return refuse();
    }
    if (route === '/api/auth/login' && method === 'POST') return handleLogin(init);
    if (route === '/api/auth/logout' && method === 'POST') {
      const wasValid = markerValid();
      host.reset({ restart: true });
      storage.removeItem(markerKey);
      post({ type: 'out' });
      return wasValid ? emptyResponse(204) : jsonResponse({ detail: MSG_NOT_SIGNED_IN }, 401);
    }
    if (route.startsWith('/api/')) {
      if (!(await signedIn())) return refuse();
      touch();
    }
    return jsonResponse({ detail: MSG_NOT_FOUND }, 404); // later tasks replace this line
  }

  async function checkIdle() {
    if (!markerExists() || markerValid()) return;
    if (await signedIn()) return;
    storage.removeItem(markerKey);
    if (host.dirty) host.reset({ restart: false });
  }

  return {
    engineFetch,
    engineUpload: undefined, // later task
    pdfUrl: () => null, // later task
    discardNow: () => host.discardNow(),
    checkIdle,
    close() {
      channel.close();
      host.discardNow();
    },
    host,
  };
}
