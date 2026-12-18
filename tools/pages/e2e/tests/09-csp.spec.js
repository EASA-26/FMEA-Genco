import fs from 'node:fs';
import path from 'node:path';
import { test, expect, engineWorker, expectViolations, signIn } from './fixtures.js';

const proxyLog = path.join(process.env.FMEA_E2E_LOG_DIR, 'proxy-requests.jsonl');

function size(file) {
  try { return fs.statSync(file).size; } catch { return 0; }
}

/** The JSON lines `file` gained after byte `offset`. */
function linesSince(file, offset) {
  if (size(file) <= offset) return [];
  return fs.readFileSync(file).subarray(offset).toString('utf-8')
    .split('\n').filter((x) => x.trim() !== '').map((x) => JSON.parse(x));
}

// Source of a module worker the page makes from a blob: URL; it inherits the page's CSP.
const PROBE = [
  "self.addEventListener('securitypolicyviolation', (e) => postMessage('violation:' + e.effectiveDirective));",
  "fetch('https://example.invalid/').then(() => postMessage('fetched'), () => postMessage('blocked'));",
].join('\n');

test('09 CSP binds a page blob worker and the engine worker', async ({ page }) => {
  expectViolations(/connect-src/);
  const proxyOffset = size(proxyLog);
  await signIn(page);

  // Page probe: a blob: module worker made by the page.
  const messages = await page.evaluate((source) => new Promise((resolve) => {
    const url = URL.createObjectURL(new Blob([source], { type: 'text/javascript' }));
    const worker = new Worker(url, { type: 'module' });
    const got = [];
    let timer = null;
    const finish = () => {
      clearTimeout(timer);
      worker.terminate();
      URL.revokeObjectURL(url);
      resolve(got);
    };
    timer = setTimeout(finish, 10000);
    worker.addEventListener('message', (e) => {
      got.push(String(e.data));
      if (got.includes('blocked') && got.some((m) => m.startsWith('violation:'))) finish();
    });
    worker.addEventListener('error', (e) => got.push('error:' + e.message));
  }), PROBE);
  expect(messages).toContain('blocked');
  expect(messages).toContain('violation:connect-src');

  // Engine probe: the same fetch inside the engine worker; the host logs the forwarded violation.
  const logged = page.waitForEvent('console', {
    predicate: (m) => m.text().includes('[fmea-engine] CSP blocked: connect-src'),
    timeout: 30000,
  });
  const w = await engineWorker(page);
  expect(await w.evaluate(() => fetch('https://example.invalid/').then(() => 'fetched', () => 'blocked'))).toBe('blocked');
  await logged;

  // Neither request left the browser.
  const hosts = linesSince(proxyLog, proxyOffset).map((l) => l.host);
  expect(hosts).not.toContain('example.invalid');
});
