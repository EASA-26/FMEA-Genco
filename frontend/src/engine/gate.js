// In-page password check: the same rules as backend/auth/passwords.py.
// Runs in the browser; no Node-only API is used.
import { scryptAsync } from '@noble/hashes/scrypt.js';

export const MAX_CREDENTIAL_LENGTH = 1024;
// Every character c for which Python's c.isspace() is true.
export const PY_WHITESPACE = "\t\n\u000b\f\r\u001c\u001d\u001e\u001f \u0085\u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000";

const WS_CLASS = '[' + [...PY_WHITESPACE].map((c) => '\\u' + c.charCodeAt(0).toString(16).padStart(4, '0')).join('') + ']';
const INT_RE = new RegExp('^' + WS_CLASS + '*[+-]?[0-9](?:_?[0-9])*' + WS_CLASS + '*$');
const B64_RE = /^[A-Za-z0-9+/]*={0,2}$/;
const SPACE = new Set(PY_WHITESPACE);

const MAX_N = 2n ** 17n;

/** Python str.strip() with no argument. */
export function pyStrip(text) {
  let start = 0;
  let end = text.length;
  while (start < end && SPACE.has(text[start])) start += 1;
  while (end > start && SPACE.has(text[end - 1])) end -= 1;
  return text.slice(start, end);
}

export function codePointLength(text) {
  return [...text].length;
}

function parseInteger(text) {
  if (!INT_RE.test(text)) return null;
  const core = pyStrip(text);
  const negative = core[0] === '-';
  const digits = core.replace(/^[+-]/, '').replace(/_/g, '');
  const value = BigInt(digits);
  return negative ? -value : value;
}

function decodeBase64(text) {
  if (!B64_RE.test(text) || text.length % 4 !== 0) return null;
  const raw = atob(text);
  const out = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i += 1) out[i] = raw.charCodeAt(i);
  return out;
}

/** Split an encoded hash into its parts, or null when it is not valid. */
export function parseHash(encoded) {
  if (typeof encoded !== 'string') return null;
  const parts = pyStrip(encoded).split('$');
  if (parts.length !== 6 || parts[0] !== 'scrypt') return null;
  const n = parseInteger(parts[1]);
  const r = parseInteger(parts[2]);
  const p = parseInteger(parts[3]);
  if (n === null || r === null || p === null) return null;
  const salt = decodeBase64(parts[4]);
  const key = decodeBase64(parts[5]);
  if (salt === null || key === null) return null;
  const powerOfTwo = n > 1n && (n & (n - 1n)) === 0n;
  if (!(powerOfTwo && n <= MAX_N && r >= 1n && r <= 16n && p >= 1n && p <= 4n)) return null;
  if (salt.length === 0 || key.length < 16 || key.length > 64) return null;
  return { n: Number(n), r: Number(r), p: Number(p), salt, key };
}

const utf8 = (text) => new TextEncoder().encode(text);
// String.prototype.isWellFormed is missing before Chrome/Edge 111 and Firefox 119.
const LONE_SURROGATE = /\p{Cs}/u;
const wellFormed = (text) =>
  (typeof text.isWellFormed === 'function' ? text.isWellFormed() : !LONE_SURROGATE.test(text));

export async function verifyPassword(password, encoded) {
  if (typeof password !== 'string') return false;
  try {
    // Python's strict UTF-8 encoding refuses a lone surrogate; so must the page.
    if (!wellFormed(password)) return false;
    const parsed = parseHash(encoded);
    if (parsed === null) return false;
    const { n, r, p, salt, key } = parsed;
    const actual = await scryptAsync(utf8(password), salt, { N: n, r, p, dkLen: key.length });
    if (actual.length !== key.length) return false;
    let diff = 0;
    for (let i = 0; i < key.length; i += 1) diff |= actual[i] ^ key[i];
    return diff === 0;
  } catch {
    return false;
  }
}

export async function credentialsMatch(username, password, encoded) {
  if (typeof username !== 'string' || typeof password !== 'string') return false;
  if (codePointLength(username) > MAX_CREDENTIAL_LENGTH || codePointLength(password) > MAX_CREDENTIAL_LENGTH) {
    return false;
  }
  try {
    const passwordOk = await verifyPassword(password, encoded);
    return pyStrip(username) === 'admin' && passwordOk;
  } catch {
    return false;
  }
}

export function lockoutKey(username) {
  return pyStrip(username).toLowerCase();
}
