// Engine worker: starts Pyodide, installs the core, answers calls one at a time
// (spec 4.2). It posts nothing but protocol messages and logs nothing.
import { loadOptions, checkNamedDigest, parseBundle, installCore } from './installCore.js';

const RENAMED = { error_count: 'errorCount', pdf_version: 'pdfVersion' };
const PLAIN = ['status', 'detail', 'json', 'restart'];

async function fetchBytes(fetchImpl, url) {
  const response = await fetchImpl(url);
  if (!response.ok) throw new Error('fetch failed');
  return new Uint8Array(await response.arrayBuffer());
}

export function createEngineWorker({
  post,
  // @vite-ignore keeps Vite from touching the runtime URL; the import is checked against script-src.
  importModule = (url) => import(/* @vite-ignore */ url),
  fetchImpl = fetch,
}) {
  let engine = null;
  let toBytes = null;
  let queue = Promise.resolve();

  async function init(config) {
    try {
      const { loadPyodide } = await importModule(config.indexURL + 'pyodide.mjs');
      const pyodide = await loadPyodide(loadOptions(config));
      const bundles = [];
      for (const url of [config.coreURL, config.assetsURL]) {
        const bytes = await fetchBytes(fetchImpl, url);
        await checkNamedDigest(url.split('/').pop(), bytes);
        bundles.push(parseBundle(bytes));
      }
      const installed = await installCore(pyodide, bundles, { maxUploadMb: config.maxUploadMb });
      toBytes = pyodide.runPython('lambda b: b.to_bytes()');
      engine = installed;
      post({ type: 'ready' });
    } catch {
      post({ type: 'failed' });
    }
  }

  async function run({ id, op, args = {} }) {
    const made = [];
    try {
      if (!engine) throw new Error('not ready');
      let result;
      switch (op) {
        case 'load': {
          const bytes = toBytes(new Uint8Array(args.data));
          made.push(bytes);
          result = engine.load_workbook(args.filename, bytes);
          break;
        }
        case 'report': result = engine.get_report(); break;
        case 'accept': result = engine.set_acceptance(args.body); break;
        case 'pdf': result = engine.get_pdf(args.haveVersion ?? null); break;
        case 'email': result = engine.email(args.body); break;
        case 'discard': result = engine.discard(); break;
        default: throw new Error('unknown op');
      }
      made.push(result);
      const dict = result.toJs({ dict_converter: Object.fromEntries });
      const reply = { type: 'reply', id };
      const transfer = [];
      for (const key of PLAIN) if (key in dict) reply[key] = dict[key];
      for (const [from, to] of Object.entries(RENAMED)) if (from in dict) reply[to] = dict[from];
      if ('pdf' in dict) {
        reply.pdf = dict.pdf.slice().buffer;
        transfer.push(reply.pdf);
      }
      post(reply, transfer);
    } catch {
      post({ type: 'fatal' });
    } finally {
      for (const x of made) x?.destroy?.();
    }
  }

  return {
    onMessage(event) {
      const msg = event.data;
      if (msg.type === 'init') return init(msg.config);
      if (msg.type === 'call') {
        // A throw that run() does not catch (releasing its results) is a crash; the queue goes on.
        queue = queue.then(() => run(msg)).catch(() => post({ type: 'fatal' }));
        return queue;
      }
      return Promise.resolve();
    },
  };
}

if (typeof WorkerGlobalScope !== 'undefined' && self instanceof WorkerGlobalScope) {
  const worker = createEngineWorker({
    post: (message, transfer = []) => self.postMessage(message, transfer),
  });
  self.addEventListener('message', (event) => { worker.onMessage(event); });
  self.addEventListener('securitypolicyviolation', (e) =>
    self.postMessage({ type: 'csp', directive: e.effectiveDirective }));
  self.postMessage({ type: 'loaded' });
}
