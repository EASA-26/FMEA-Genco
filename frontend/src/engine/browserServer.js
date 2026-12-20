// In-page server: sign-in, shared marker, open tabs, idle check, report routes, upload and PDF cache (spec 4.3, 4.4).
import { credentialsMatch, lockoutKey } from './gate.js';
import { createEngineHost, EngineStartError } from './engineHost.js';
import {
  MSG_NOT_SIGNED_IN, MSG_LOGIN_FAILED, MSG_LOGIN_RATE_LIMITED, MSG_NOT_FOUND, MSG_BAD_REQUEST_FORMAT,
  MSG_INCOMPLETE, MSG_UPLOAD_SUPERSEDED, MSG_PDF_FAILED, MSG_SERVER_ERROR,
} from './serverMessages.js';

export const IDLE_LIMIT_MS = 3600000;
export const ASK_WAIT_MS = 200;
export const ACTIVITY_SEND_MS = 60000;
export const OUT_GRACE_MS = 2 * ASK_WAIT_MS;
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
const abortError = () => new DOMException('The operation was aborted.', 'AbortError');

// Rejects with AbortError when the signal aborts before the work answers; the work goes on.
function withSignal(work, signal) {
  if (!signal) return work;
  return new Promise((resolve, reject) => {
    if (signal.aborted) {
      work.catch(() => {});
      reject(abortError());
      return;
    }
    const onAbort = () => reject(abortError());
    signal.addEventListener('abort', onAbort, { once: true });
    work.then(resolve, reject).finally(() => signal.removeEventListener('abort', onAbort));
  });
}

const ROUTES = new Set([
  'DELETE /api/workbook',
  'GET /api/report',
  'POST /api/report/issues/acceptance',
  'GET /api/report/pdf',
  'POST /api/report/email',
]);

export function createBrowserServer({
  workerUrl, engine, markerKey, WorkerImpl, maxUploadMb, storage, Channel, now, fetchGate,
  FileReaderImpl = globalThis.FileReader,
}) {
  let pdfCache = null; // {epoch, pdfVersion, blob, url}
  function dropPdfCache() {
    if (pdfCache?.url) URL.revokeObjectURL(pdfCache.url);
    pdfCache = null;
  }
  const host = createEngineHost({
    workerUrl, engine, WorkerImpl, now, maxUploadMb, onReset: dropPdfCache,
  });
  const channel = new Channel(markerKey);
  const failures = new Map();
  let lastSent = null;
  let askWait = null;
  // When this tab signed out or heard 'out'. Another tab may have sent an activity 'at' just
  // before it heard the 'out'; an 'at' up to OUT_GRACE_MS after this moment is such a message.
  let signedOutAt = null;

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
      if (signedOutAt !== null && at <= signedOutAt + OUT_GRACE_MS) return;
      const own = markerAt();
      if (own === null || at > own) writeMarker(at); // no marker, a malformed one, or an older at
    } else if (m.type === 'out' && hasExactKeys(m, ['type'])) {
      signedOutAt = now();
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
    signedOutAt = null;
    const at = now();
    writeMarker(at);
    lastSent = at;
    post({ type: 'at', at });
    return jsonResponse(ME_PAYLOAD);
  }

  async function dispatch(path, init) {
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
      signedOutAt = now();
      host.reset({ restart: true });
      storage.removeItem(markerKey);
      post({ type: 'out' });
      return wasValid ? emptyResponse(204) : jsonResponse({ detail: MSG_NOT_SIGNED_IN }, 401);
    }
    const [pathname, query = ''] = String(path).split('?');
    if (!ROUTES.has(method + ' ' + pathname)) return jsonResponse({ detail: MSG_NOT_FOUND }, 404);
    if (!(await signedIn())) return refuse();
    touch();
    const signal = init.signal;
    if (pathname === '/api/workbook') return handleDiscard(signal);
    if (pathname === '/api/report/pdf') {
      const download = new URLSearchParams(query).get('download');
      if (download !== '0' && download !== '1') return jsonResponse({ detail: MSG_BAD_REQUEST_FORMAT }, 422);
      return handlePdf(signal);
    }
    if (pathname === '/api/report/issues/acceptance') return reportCall('accept', { body: init.body ?? '' }, signal);
    if (pathname === '/api/report/email') return reportCall('email', { body: init.body ?? '' }, signal);
    return reportCall('report', {}, signal);
  }

  const engineFetch = (path, init = {}) => withSignal(dispatch(path, init), init.signal);

  async function handleDiscard(signal) {
    host.clearCrashed();
    if (host.dirty) {
      host.reset({ restart: true });
      return emptyResponse(204);
    }
    try {
      await host.whenReady({ signal });
    } catch (error) {
      if (error instanceof EngineStartError) return emptyResponse(503);
      throw error;
    }
    return emptyResponse(204);
  }

  function wrapReply(reply) {
    if (reply.json !== undefined) return new Response(reply.json, {
      status: reply.status, headers: { 'Content-Type': 'application/json' },
    });
    if (reply.detail === undefined) return emptyResponse(reply.status);
    const body = { detail: reply.detail };
    if (reply.errorCount !== undefined) body.error_count = reply.errorCount;
    return jsonResponse(body, reply.status);
  }

  async function callWorker(op, args, signal, extra = {}) {
    try {
      return await host.call(op, args, { signal, ...extra });
    } catch (error) {
      if (error instanceof EngineStartError) return null;
      throw error;
    }
  }

  async function reportCall(op, args, signal) {
    if (host.takeCrashed()) return jsonResponse({ detail: MSG_SERVER_ERROR }, 500);
    const reply = await callWorker(op, args, signal);
    return reply === null ? emptyResponse(503) : wrapReply(reply);
  }

  async function handlePdf(signal) {
    if (host.takeCrashed()) return jsonResponse({ detail: MSG_PDF_FAILED }, 500);
    const haveVersion = pdfCache && pdfCache.epoch === host.epoch ? pdfCache.pdfVersion : null;
    const reply = await callWorker('pdf', { haveVersion }, signal);
    if (reply === null) return emptyResponse(503);
    if (reply.status !== 200) return wrapReply(reply);
    const epoch = host.epoch;
    if (!pdfCache || pdfCache.epoch !== epoch || pdfCache.pdfVersion !== reply.pdfVersion) {
      if (!reply.pdf) return jsonResponse({ detail: MSG_PDF_FAILED }, 500);
      dropPdfCache();
      pdfCache = {
        epoch, pdfVersion: reply.pdfVersion, blob: new Blob([reply.pdf], { type: 'application/pdf' }), url: null,
      };
    }
    return new Response(pdfCache.blob, { headers: { 'Content-Type': 'application/pdf' } });
  }

  function readFile(file, signal, onProgress) {
    return new Promise((resolve, reject) => {
      const reader = new FileReaderImpl();
      const cleanup = () => signal?.removeEventListener('abort', onAbort);
      function onAbort() {
        cleanup();
        reject(abortError());
        reader.abort();
      }
      reader.addEventListener('progress', (event) => {
        if (event.total > 0 && event.loaded / event.total < 1) onProgress?.(event.loaded / event.total);
      });
      reader.addEventListener('load', () => { cleanup(); resolve(reader.result); });
      const failed = () => { cleanup(); resolve(null); };
      reader.addEventListener('error', failed);
      reader.addEventListener('abort', failed);
      signal?.addEventListener('abort', onAbort, { once: true });
      reader.readAsArrayBuffer(file);
    });
  }

  async function engineUpload(file, { onProgress, signal } = {}) {
    if (signal?.aborted) throw abortError();
    if (!(await signedIn())) return refuse();
    touch();
    if (signal?.aborted) throw abortError();
    if (host.busy) host.reset({ restart: true });
    host.clearCrashed();
    const gen = host.beginUpload();
    const buffer = await readFile(file, signal, onProgress);
    if (buffer === null) return jsonResponse({ detail: MSG_INCOMPLETE }, 400);
    onProgress?.(1);
    if (host.generation !== gen) return jsonResponse({ detail: MSG_UPLOAD_SUPERSEDED }, 409);
    if (signal?.aborted) throw abortError();
    let posted = false;
    const onAbort = () => {
      if (posted && host.dirty) host.reset({ restart: true });
    };
    signal?.addEventListener('abort', onAbort, { once: true });
    try {
      const reply = await callWorker('load', { filename: file.name, data: buffer }, signal, {
        transfer: [buffer], onPosted: () => { posted = true; },
      });
      return reply === null ? emptyResponse(503) : wrapReply(reply);
    } finally {
      signal?.removeEventListener('abort', onAbort);
    }
  }

  async function checkIdle() {
    if (!markerExists() || markerValid()) return;
    if (await signedIn()) return;
    storage.removeItem(markerKey);
    if (host.dirty) host.reset({ restart: false });
  }

  return {
    engineFetch,
    engineUpload,
    pdfUrl: () => (pdfCache ? (pdfCache.url ??= URL.createObjectURL(pdfCache.blob)) : null),
    discardNow: () => host.discardNow(),
    checkIdle,
    close() {
      channel.close();
      host.discardNow();
    },
    host,
  };
}
