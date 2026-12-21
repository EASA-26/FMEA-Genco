import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { FakePyodide } from './fakes.mjs';

const mod = new URL('../../../frontend/src/engine/installCore.js', import.meta.url);
const { loadOptions, checkNamedDigest, parseBundle, installCore } = await import(mod);

const enc = (obj) => new TextEncoder().encode(JSON.stringify(obj));

test('loadOptions keeps the four URLs and silences output', () => {
  const o = loadOptions({
    indexURL: 'http://x/py/',
    lockFileURL: 'http://x/py/fmea-lock.json',
    packageBaseUrl: 'http://x/py/',
    stdLibURL: 'http://x/py/python_stdlib.zip',
    packages: ['pydantic'],
    coreURL: 'http://x/core.json',
  });
  assert.deepEqual(Object.keys(o).sort(), [
    'env', 'indexURL', 'lockFileURL', 'packageBaseUrl', 'packages', 'stdLibURL', 'stderr', 'stdout',
  ]);
  assert.equal(o.stdout('x'), undefined);
  assert.equal(o.stderr('x'), undefined);
  assert.deepEqual(o.env, { PYDANTIC_DISABLE_PLUGINS: '__all__' });
});

test('checkNamedDigest accepts a matching prefix and rejects another', async () => {
  const bytes = new TextEncoder().encode('SYNTHETIC');
  const hex = createHash('sha256').update(bytes).digest('hex').slice(0, 12);
  await checkNamedDigest(`fmea-core-${hex}.json`, bytes);
  await assert.rejects(
    checkNamedDigest('fmea-core-000000000000.json', bytes),
    { message: 'digest mismatch: fmea-core-000000000000.json' },
  );
  await assert.rejects(checkNamedDigest('fmea-core.json', bytes), { message: 'digest mismatch: fmea-core.json' });
});

test('parseBundle refuses a version other than 1', () => {
  assert.throws(() => parseBundle(enc({ v: 2, files: {}, binary: {} })));
  assert.deepEqual(parseBundle(enc({ v: 1, files: {}, binary: {} })), { v: 1, files: {}, binary: {} });
});

test('installCore writes text and base64 files under /fmea and builds the engine with max_upload_mb', async () => {
  const fake = new FakePyodide();
  const core = { v: 1, files: { 'backend/__init__.py': '', 'backend/browser/dispatch.py': '# SYNTHETIC\n' }, binary: {} };
  const logo = Buffer.from([0, 1, 2, 254, 255]).toString('base64');
  const assets = { v: 1, files: {}, binary: { 'backend/assets/tnb-genco-logo.png': logo } };
  const engine = await installCore(fake, [core, assets], { maxUploadMb: 20 });
  assert.equal(fake.files.get('/fmea/backend/browser/dispatch.py'), '# SYNTHETIC\n');
  assert.deepEqual([...fake.files.get('/fmea/backend/assets/tnb-genco-logo.png')], [0, 1, 2, 254, 255]);
  assert.ok(fake.dirs.has('/fmea/backend/browser'));
  assert.ok(fake.ran[0].includes('sys.path.insert(0, "/fmea")'));
  assert.deepEqual(fake.engineKwargs, { max_upload_mb: 20 });
  assert.equal(engine, fake.engine);
  assert.deepEqual(fake.engine.calls, [['warm_up']]);
  const lastWrite = fake.events.lastIndexOf('writeFile');
  assert.ok(lastWrite < fake.events.indexOf('pyimport'));
});
