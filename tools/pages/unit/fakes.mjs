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
