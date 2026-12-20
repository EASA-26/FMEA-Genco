// Engine host (main thread): owns the worker bootstrap and lifecycle (spec 4.2).
import {
  MSG_UPLOAD_SUPERSEDED, MSG_NO_REPORT, MSG_PDF_FAILED, MSG_SERVER_ERROR,
} from './serverMessages.js';

export const ENGINE_START_TIMEOUT_MS = 180000;

export class EngineStartError extends Error {
  constructor(message = 'The engine could not be started.') {
    super(message);
    this.name = 'EngineStartError';
  }
}

const abortError = () => new DOMException('The operation was aborted.', 'AbortError');
const REPLY_KEYS = ['detail', 'errorCount', 'json', 'pdf', 'pdfVersion'];

export function createEngineHost({
  workerUrl, engine, WorkerImpl, now, maxUploadMb, onReset = () => {}, log = (line) => console.error(line),
}) {
  void now; // accepted for the spec 4.2 signature; the start timeout is a setTimeout
  let state = 'stopped';
  let epoch = 0;
  let dirty = false;
  let generation = 0;
  let crashed = false;
  let worker = null;
  let bootUrl = null;
  let startTimer = null;
  let restartTimer = null;
  let nextId = 0;
  const records = new Map();
  let waiters = [];

  function revokeBoot() {
    if (bootUrl !== null) {
      URL.revokeObjectURL(bootUrl);
      bootUrl = null;
    }
  }

  function clearTimers() {
    if (startTimer !== null) clearTimeout(startTimer);
    if (restartTimer !== null) clearTimeout(restartTimer);
    startTimer = null;
    restartTimer = null;
  }

  function answer(record, outcome, isError = false) {
    if (record.answered) return;
    record.answered = true;
    records.delete(record.id);
    if (isError) record.reject(outcome);
    else record.resolve(outcome);
  }

  function rejectWaiters(error) {
    const list = waiters;
    waiters = [];
    for (const waiter of list) waiter.fail(error);
  }

  function startFailed(current) {
    if (current !== worker || state !== 'starting') return;
    revokeBoot();
    clearTimers();
    current.terminate();
    worker = null;
    state = 'failed';
    rejectWaiters(new EngineStartError());
  }

  function becomeReady() {
    clearTimers();
    state = 'ready';
    const list = waiters;
    waiters = [];
    for (const waiter of list) waiter.ok();
  }

  function crash(extraPosted = false) {
    let posted = extraPosted;
    for (const record of [...records.values()]) {
      if (!record.posted) continue;
      posted = true;
      answer(record, {
        status: 500, detail: record.op === 'pdf' ? MSG_PDF_FAILED : MSG_SERVER_ERROR,
      });
    }
    reset({ restart: true });
    if (!posted) crashed = true;
  }

  function onReply(message) {
    const record = records.get(message.id);
    if (!record || record.answered || !record.posted || record.generation !== generation) return;
    const reply = { status: message.status };
    for (const key of REPLY_KEYS) if (message[key] !== undefined) reply[key] = message[key];
    answer(record, reply);
    if (message.restart) crash(true);
  }

  function start() {
    restartTimer = null;
    epoch += 1;
    dirty = false;
    state = 'starting';
    const src = 'import(' + JSON.stringify(workerUrl) + ').catch(() => postMessage({type: "failed"}));';
    bootUrl = URL.createObjectURL(new Blob([src], { type: 'text/javascript' }));
    let current;
    try {
      current = new WorkerImpl(bootUrl, { type: 'module', name: 'fmea-engine' });
    } catch {
      // The browser refused the worker (for example a stricter policy): a failed start, not a hang.
      revokeBoot();
      clearTimers();
      worker = null;
      state = 'failed';
      rejectWaiters(new EngineStartError());
      return;
    }
    worker = current;
    current.addEventListener('message', (event) => {
      if (current !== worker) return;
      const msg = event.data ?? {};
      switch (msg.type) {
        case 'loaded':
          revokeBoot();
          current.postMessage({
            type: 'init',
            config: {
              indexURL: engine.indexURL,
              lockFileURL: engine.indexURL + 'fmea-lock.json',
              packageBaseUrl: engine.indexURL,
              stdLibURL: engine.indexURL + 'python_stdlib.zip',
              coreURL: engine.coreURL,
              assetsURL: engine.assetsURL,
              packages: engine.packages,
              maxUploadMb,
            },
          });
          break;
        case 'ready':
          if (state === 'starting') becomeReady();
          break;
        case 'failed':
          startFailed(current);
          break;
        case 'fatal':
          if (state === 'starting') startFailed(current);
          else if (state === 'ready') crash();
          break;
        case 'reply':
          onReply(msg);
          break;
        case 'csp':
          log('[fmea-engine] CSP blocked: ' + msg.directive);
          break;
        default:
          break;
      }
    });
    current.addEventListener('error', () => {
      if (current !== worker) return;
      revokeBoot();
      if (state === 'starting') startFailed(current);
      else if (state === 'ready') crash();
    });
    startTimer = setTimeout(() => startFailed(current), ENGINE_START_TIMEOUT_MS);
  }

  function reset({ restart }) {
    generation += 1;
    clearTimers();
    revokeBoot();
    if (worker) {
      worker.terminate();
      worker = null;
    }
    dirty = false;
    crashed = false;
    for (const record of [...records.values()]) {
      if (record.op === 'load') {
        if (record.signal?.aborted) answer(record, abortError(), true);
        else answer(record, { status: 409, detail: MSG_UPLOAD_SUPERSEDED });
      } else {
        answer(record, { status: 404, detail: MSG_NO_REPORT });
      }
    }
    onReset();
    if (restart) {
      state = 'starting';
      restartTimer = setTimeout(start, 0);
    } else {
      state = 'stopped';
      rejectWaiters(new EngineStartError());
    }
  }

  function ensureStarted() {
    if (state === 'stopped' || state === 'failed') start();
  }

  function whenReady({ signal } = {}) {
    if (signal?.aborted) return Promise.reject(abortError());
    if (state === 'ready') return Promise.resolve();
    ensureStarted();
    if (state === 'failed') return Promise.reject(new EngineStartError()); // the start failed at once
    return new Promise((resolve, reject) => {
      const waiter = {
        ok: () => { signal?.removeEventListener('abort', onAbort); resolve(); },
        fail: (error) => { signal?.removeEventListener('abort', onAbort); reject(error); },
      };
      function onAbort() {
        waiters = waiters.filter((w) => w !== waiter);
        reject(abortError());
      }
      signal?.addEventListener('abort', onAbort, { once: true });
      waiters.push(waiter);
    });
  }

  function call(op, args = {}, { signal, transfer, onPosted } = {}) {
    return new Promise((resolve, reject) => {
      const record = {
        id: ++nextId, op, signal, generation: null, posted: false, answered: false, resolve, reject,
      };
      records.set(record.id, record);
      whenReady({ signal }).then(() => {
        if (record.answered) return;
        if (op === 'load') dirty = true;
        record.generation = generation;
        record.posted = true;
        worker.postMessage({ type: 'call', id: record.id, op, args }, transfer ?? []);
        onPosted?.();
      }, (error) => answer(record, error, true));
    });
  }

  return {
    get state() { return state; },
    get epoch() { return epoch; },
    get dirty() { return dirty; },
    get generation() { return generation; },
    get crashed() { return crashed; },
    get busy() { return [...records.values()].some((r) => r.posted); },
    ensureStarted,
    whenReady,
    call,
    beginUpload() { generation += 1; return generation; },
    takeCrashed() { const was = crashed; crashed = false; return was; },
    clearCrashed() { crashed = false; },
    reset,
    discardNow() { reset({ restart: false }); },
  };
}
