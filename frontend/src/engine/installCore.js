// Installs the Python core into Pyodide's in-memory filesystem.
// No Vite-only inputs: shared with the Node parity harness (spec 4.2, 10.3).

export function loadOptions({ indexURL, lockFileURL, packageBaseUrl, stdLibURL, packages }) {
  return {
    indexURL,
    lockFileURL,
    packageBaseUrl,
    stdLibURL,
    packages,
    stdout: () => {},
    stderr: () => {},
    env: { PYDANTIC_DISABLE_PLUGINS: '__all__' },
  };
}

// The name carries the first 12 hex of the file's own SHA-256 (content-addressed).
export async function checkNamedDigest(name, bytes) {
  const match = /-([0-9a-f]{12})\.json$/.exec(name);
  const digest = await crypto.subtle.digest('SHA-256', bytes);
  const hex = Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, '0')).join('');
  if (!match || !hex.startsWith(match[1])) throw new Error('digest mismatch: ' + name);
}

export function parseBundle(bytes) {
  const bundle = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(bytes));
  if (!bundle || bundle.v !== 1) throw new Error('unsupported bundle version');
  return bundle;
}

function writeFile(pyodide, root, path, data) {
  const full = root + '/' + path;
  const slash = full.lastIndexOf('/');
  pyodide.FS.mkdirTree(full.slice(0, slash));
  pyodide.FS.writeFile(full, data);
}

export async function installCore(pyodide, bundles, { maxUploadMb, root = '/fmea' }) {
  for (const bundle of bundles) {
    for (const [path, text] of Object.entries(bundle.files ?? {})) {
      writeFile(pyodide, root, path, text);
    }
    for (const [path, b64] of Object.entries(bundle.binary ?? {})) {
      writeFile(pyodide, root, path, Uint8Array.from(atob(b64), (c) => c.charCodeAt(0)));
    }
  }
  pyodide.runPython('import sys\nsys.path.insert(0, ' + JSON.stringify(root) + ')');
  const dispatch = pyodide.pyimport('backend.browser.dispatch');
  const engine = dispatch.BrowserEngine.callKwargs({ max_upload_mb: maxUploadMb });
  dispatch.destroy?.();
  engine.warm_up(); // Python None arrives in JS as undefined: nothing to destroy
  return engine;
}
