import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
  PY_WHITESPACE,
  pyStrip,
  codePointLength,
  parseHash,
  verifyPassword,
  credentialsMatch,
  lockoutKey,
} from '../../../frontend/src/engine/gate.js';

const data = JSON.parse(readFileSync(new URL('./gate-vectors.json', import.meta.url), 'utf8'));
const vec = (name) => {
  const v = data.vectors.find((x) => x.name === name);
  assert.ok(v, `missing vector ${name}`);
  return v;
};
const V = vec('match-accented-password');

test('every vector gives the stated result', async () => {
  for (const v of data.vectors) {
    assert.equal(await verifyPassword(v.password, v.hash), v.match, v.name);
    assert.equal(parseHash(v.hash) === null, v.name.startsWith('malformed-'), v.name);
  }
});

test('pyStrip follows Python str.strip', () => {
  for (const c of PY_WHITESPACE) assert.equal(pyStrip(c + 'a' + c), 'a');
  assert.equal(pyStrip('\x1c\x1d\x1e\x1f admin \u3000\u2029'), 'admin');
  assert.equal(pyStrip('\ufeffadmin\u200b'), '\ufeffadmin\u200b');
  assert.equal(pyStrip(' a b '), 'a b');
});

test('credentialsMatch accepts " admin " and "\\x1fadmin" but not "Admin" or "\\ufeffadmin"', async () => {
  assert.equal(await credentialsMatch(' admin ', V.password, V.hash), true);
  assert.equal(await credentialsMatch('\x1fadmin', V.password, V.hash), true);
  assert.equal(await credentialsMatch('Admin', V.password, V.hash), false);
  assert.equal(await credentialsMatch('\ufeffadmin', V.password, V.hash), false);
});

test('1024 code points are checked and 1025 fail', async () => {
  const E = vec('match-1024-emoji-code-points');
  assert.equal(E.password.length, 2048);
  assert.equal(codePointLength(E.password), 1024);
  assert.equal(await credentialsMatch('admin', E.password, E.hash), true);
  assert.equal(await credentialsMatch('admin', E.password + '\u{1F600}', E.hash), false);
  assert.equal(await credentialsMatch(' '.repeat(1019) + 'admin', V.password, V.hash), true);
  assert.equal(await credentialsMatch(' '.repeat(1020) + 'admin', V.password, V.hash), false);
});

test('credentialsMatch never trims the password', async () => {
  const S = vec('match-spaced-multiword-password');
  assert.equal(await credentialsMatch('admin', S.password, S.hash), true);
  assert.equal(await credentialsMatch('admin', S.password.trim(), S.hash), false);
  assert.equal(await credentialsMatch('admin', pyStrip(S.password), S.hash), false);
  const T = vec('no-match-trailing-space-added');
  assert.equal(await credentialsMatch('admin', T.password, T.hash), false);
});

test('lockoutKey normalises like the server', () => {
  assert.equal(lockoutKey(' Admin '), 'admin');
  assert.equal(lockoutKey('\x1fADMIN\u3000'), 'admin');
  assert.equal(lockoutKey('\ufeffAdmin'), '\ufeffadmin');
  assert.equal(lockoutKey('Other'), 'other');
});

test('without String.prototype.isWellFormed a lone surrogate still fails and a right password still matches', async (t) => {
  // Final review B3: Chrome/Edge before 111 and Firefox before 119 lack isWellFormed.
  const saved = Object.getOwnPropertyDescriptor(String.prototype, 'isWellFormed');
  delete String.prototype.isWellFormed;
  t.after(() => Object.defineProperty(String.prototype, 'isWellFormed', saved));
  assert.equal(typeof ''.isWellFormed, 'undefined');
  assert.equal(await verifyPassword(V.password, V.hash), true);
  assert.equal(await credentialsMatch('admin', V.password, V.hash), true);
  const E = vec('match-emoji-password');
  assert.equal(await verifyPassword(E.password, E.hash), true);
  for (const name of ['lone-surrogate-fails', 'lone-surrogate-vs-replacement-char']) {
    const L = vec(name);
    assert.equal(await verifyPassword(L.password, L.hash), false, name);
    assert.equal(await credentialsMatch('admin', L.password, L.hash), false, name);
  }
});
