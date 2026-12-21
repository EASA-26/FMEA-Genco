// Shared test helpers for the browser-edition unit tests (no node:test import).
// Task 15 adds more shared helpers to this file; keep the exports below stable.
//
// Exports:
//   FakePyodide        records FS and Python calls; returns a scripted BrowserEngine
//   fakeLoadPyodide    wraps a FakePyodide as a loadPyodide function
//   fakePdfBytes       synthetic PDF-looking bytes, built at run time

const METHODS = ['warm_up', 'load_workbook', 'get_report', 'set_acceptance', 'get_pdf', 'email', 'discard'];

export class FakePyodide {
  /**
   * @param {{replies?: Object<string, object|function>, log?: string[]}} options
   *   replies: per engine method, a dict or a function of the call args (it may throw).
   *   log: shared list that receives 'call <method>' entries.
   */
  constructor({ replies = {}, log = [] } = {}) {
    this.dirs = new Set();
    this.files = new Map(); // path -> string | Uint8Array
    this.ran = []; // code strings passed to runPython
    this.events = []; // 'mkdirTree' | 'writeFile' | 'runPython' | 'pyimport', in call order
    this.loadOptions = null;
    this.engineKwargs = null;
    this.log = log;
    this.replies = replies;
    this.FS = {
      mkdirTree: (path) => {
        this.events.push('mkdirTree');
        this.dirs.add(path);
      },
      writeFile: (path, data) => {
        this.events.push('writeFile');
        this.files.set(path, data);
      },
    };
    const fake = this;
    const engine = { calls: [] };
    for (const method of METHODS) {
      engine[method] = (...args) => {
        engine.calls.push([method, ...args]);
        log.push('call ' + method);
        // Real Python None crosses into JS as undefined, so warm_up() returns undefined.
        if (method === 'warm_up') return undefined;
        const reply = replies[method];
        const dict = typeof reply === 'function' ? reply(...args) : reply ?? { status: 200 };
        return { toJs: () => ({ ...dict }), destroy() {} };
      };
    }
    this.engine = engine;
    this._module = {
      BrowserEngine: {
        callKwargs(kw) {
          fake.engineKwargs = kw;
          return fake.engine;
        },
      },
      destroy() {},
    };
  }

  runPython(code) {
    this.events.push('runPython');
    this.ran.push(code);
    return (x) => x; // stands in for the bytes helper
  }

  pyimport(name) {
    this.events.push('pyimport');
    if (name !== 'backend.browser.dispatch') throw new Error('unexpected module ' + name);
    return this._module;
  }
}

/** Returns a loadPyodide stand-in that records its options and resolves to `fake`. */
export function fakeLoadPyodide(fake) {
  return async (options) => {
    fake.loadOptions = options;
    return fake;
  };
}

/** Synthetic PDF-looking bytes; the signature is assembled at run time, never a literal. */
export function fakePdfBytes() {
  return new TextEncoder().encode('%' + 'PDF-1.7\n% SYNTHETIC\n%%EOF\n');
}

// ---- Task 14: engine host helpers ----
//   FakeWorker   a WorkerImpl stand-in that records what the host posts
//   autoEngine   a WorkerImpl class that answers loaded -> init -> ready and each call
//   makeClock    a manual clock

export class FakeWorker {
  static instances = [];

  constructor(url, options) {
    this.url = url;
    this.options = options;
    this.posted = [];
    this.terminated = false;
    this.listeners = { message: [], error: [] };
    FakeWorker.instances.push(this);
  }

  postMessage(message, transfer = []) {
    this.posted.push({ message, transfer });
  }

  addEventListener(type, listener) {
    (this.listeners[type] ??= []).push(listener);
  }

  terminate() {
    this.terminated = true;
  }

  /** Delivers a worker message to the host (a terminated fake still delivers it). */
  emit(data) {
    for (const listener of [...this.listeners.message]) listener({ data });
  }

  /** Delivers a worker error event to the host. */
  fail(error) {
    for (const listener of [...this.listeners.error]) listener({ error, message: String(error) });
  }
}

/** A WorkerImpl class: loaded, then init -> ready, and each call answered by handler(op, args). */
export function autoEngine(handler) {
  return class AutoEngine extends FakeWorker {
    constructor(url, options) {
      super(url, options);
      queueMicrotask(() => this.emit({ type: 'loaded' }));
    }

    postMessage(message, transfer = []) {
      super.postMessage(message, transfer);
      if (message.type === 'init') {
        queueMicrotask(() => this.emit({ type: 'ready' }));
      } else if (message.type === 'call') {
        (async () => {
          const reply = await handler(message.op, message.args);
          this.emit({ type: 'reply', id: message.id, ...reply });
        })();
      }
    }
  };
}

export function makeClock(start = 0) {
  let t = start;
  return {
    now: () => t,
    advance(ms) {
      t += ms;
    },
  };
}

// ---- Task 15: in-page server helpers ----
//   FakeStorage   the Storage API on a Map
//   gateFetch     a fetchGate stand-in for gate.json

export class FakeStorage {
  #map = new Map();

  get length() { return this.#map.size; }

  getItem(key) { return this.#map.has(key) ? this.#map.get(key) : null; }

  setItem(key, value) { this.#map.set(String(key), String(value)); }

  removeItem(key) { this.#map.delete(key); }

  clear() { this.#map.clear(); }

  key(i) { return [...this.#map.keys()][i] ?? null; }
}

/** Returns ({signal}) => Promise<Response>; `.calls` counts its calls. */
export function gateFetch({ body, status = 200, fail = false, hang = false } = {}) {
  const fn = ({ signal } = {}) => {
    fn.calls += 1;
    if (fail) return Promise.reject(new TypeError('Failed to fetch'));
    if (hang) {
      return new Promise((resolve, reject) => {
        if (signal?.aborted) { reject(signal.reason); return; }
        signal?.addEventListener('abort', () => reject(signal.reason), { once: true });
      });
    }
    return Promise.resolve(new Response(typeof body === 'string' ? body : JSON.stringify(body), { status }));
  };
  fn.calls = 0;
  return fn;
}

// ---- Task 16: upload helpers ----
//   fakeFile         a File stand-in: {name, size, bytes}
//   FakeFileReader   a FileReader stand-in with scripted or test-driven events

export function fakeFile(bytes, name) {
  return { name, size: bytes.length, bytes };
}

export class FakeFileReader {
  static instances = [];

  constructor() {
    this.listeners = {};
    this.result = null;
    this.file = null;
    this.aborted = false;
    this.reading = false;
    FakeFileReader.instances.push(this);
  }

  addEventListener(type, listener) {
    (this.listeners[type] ??= []).push(listener);
  }

  readAsArrayBuffer(file) {
    this.file = file;
    this.reading = true;
  }

  abort() {
    this.aborted = true;
    this.reading = false;
    this.#fire('abort', {});
  }

  progress(loaded, total) {
    this.#fire('progress', { loaded, total, lengthComputable: true });
  }

  load() {
    this.reading = false;
    this.result = this.file.bytes.slice().buffer;
    this.#fire('load', {});
  }

  error() {
    this.reading = false;
    this.#fire('error', {});
  }

  #fire(type, event) {
    for (const listener of [...(this.listeners[type] ?? [])]) listener(event);
  }

  /** A subclass that fires each [loaded, total] and then the outcome ('load', 'error', 'hold') in microtasks. */
  static scripted({ progress = [], outcome = 'load' } = {}) {
    return class ScriptedReader extends FakeFileReader {
      readAsArrayBuffer(file) {
        super.readAsArrayBuffer(file);
        queueMicrotask(() => {
          for (const [loaded, total] of progress) this.progress(loaded, total);
          if (outcome === 'load') this.load();
          else if (outcome === 'error') this.error();
        });
      }
    };
  }
}
