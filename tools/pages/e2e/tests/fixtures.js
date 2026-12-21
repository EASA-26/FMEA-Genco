import { test as base, expect } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const siteBase = process.env.FMEA_PAGES_BASE;
const logDir = process.env.FMEA_E2E_LOG_DIR;
const siteLog = path.join(logDir, 'site-requests.jsonl');
const proxyLog = path.join(logDir, 'proxy-requests.jsonl');
const faultsFile = path.join(logDir, 'faults.txt');
const hostsFile = fileURLToPath(new URL('../background-hosts.json', import.meta.url));

export const markerKey = siteBase === '/FMEA-Genco/try/' ? 'fmea-genco-try.signin' : 'fmea-genco.signin';

const escaped = siteBase.replace(/[.*+?^${}()|[\]\\/]/g, '\\$&');
export const SITE_PATH_RE = new RegExp(
  '^' + escaped +
  '(|index\\.html|404\\.html|favicon\\.svg|gate\\.json|assets/[^/?#]+\\.(js|css|png|woff2)' +
  '|engine/fmea-(core|assets)-[0-9a-f]{12}\\.json' +
  '|engine/py-314\\.0\\.8-[0-9a-f]{12}/(pyodide\\.mjs|pyodide\\.asm\\.mjs|pyodide\\.asm\\.wasm|python_stdlib\\.zip|fmea-lock\\.json|[A-Za-z0-9_.+-]+\\.whl))$',
);

export function password() {
  return fs.readFileSync(process.env.FMEA_TEST_PASSWORD_FILE, 'utf-8');
}

export async function signIn(page) {
  if (page.url() === 'about:blank') await page.goto('./');
  await page.getByLabel('Username', { exact: true }).fill('admin');
  await page.getByLabel('Password', { exact: true }).fill(password());
  await page.getByRole('button', { name: 'Sign in' }).click();
  await page.getByText('Browse files').first().waitFor({ timeout: 180000 });
}

export async function uploadWorkbook(page, caseName, { wait = true } = {}) {
  await page.locator('input[type=file]').setInputFiles(
    path.join(logDir, 'native', 'workbooks', `${caseName}.xlsx`),
  );
  if (wait) await page.getByText('Workbook uploaded').first().waitFor({ timeout: 180000 });
}

export async function engineWorker(page) {
  const deadline = Date.now() + 180000;
  while (Date.now() < deadline) {
    for (const worker of page.workers()) {
      const name = await worker.evaluate(() => self.name).catch(() => null);
      if (name === 'fmea-engine') return worker;
    }
    await page.waitForTimeout(200);
  }
  throw new Error('The fmea-engine worker did not start within 180000 ms');
}

export function setFaults(lines) {
  fs.writeFileSync(faultsFile, lines.join('\n'));
}

let allowedViolations = null;
export function expectViolations(pattern) {
  allowedViolations = pattern;
}

function size(file) {
  try { return fs.statSync(file).size; } catch { return 0; }
}

function linesSince(file, offset) {
  if (size(file) <= offset) return [];
  const buf = fs.readFileSync(file);
  return buf.subarray(offset).toString('utf-8').split('\n').filter((x) => x.trim() !== '').map((x) => JSON.parse(x));
}

const VIOLATION_RE = /Content[ -]Security[ -]Policy|\[csp\]|\[fmea-engine\] CSP blocked/i;

export const test = base.extend({
  endChecks: [async ({ context }, use, testInfo) => {
    allowedViolations = null;
    const siteOffset = size(siteLog);
    const proxyOffset = size(proxyLog);
    const violations = [];
    await context.addInitScript(() => {
      document.addEventListener('securitypolicyviolation', (e) => {
        console.error('[csp] ' + e.effectiveDirective);
      });
    });
    context.on('console', (msg) => {
      if (VIOLATION_RE.test(msg.text())) violations.push(msg.text());
    });
    await use();
    await new Promise((r) => setTimeout(r, 500));
    setFaults([]);
    const siteLines = linesSince(siteLog, siteOffset);
    const badSite = siteLines.filter((l) => l.method !== 'GET' || !SITE_PATH_RE.test(l.path));
    expect(badSite, 'site requests outside the allowlist').toEqual([]);
    const allowedHosts = new Set(['fmea-leak-check.invalid']);
    // firefox-pdf is Firefox with its PDF viewer on: it gets Firefox's background list, no other.
    const browser = testInfo.project.name === 'firefox-pdf' ? 'firefox' : testInfo.project.name;
    for (const h of JSON.parse(fs.readFileSync(hostsFile, 'utf-8'))) {
      if (h.browser === browser) allowedHosts.add(h.host);
    }
    const badHosts = linesSince(proxyLog, proxyOffset).filter((l) => !allowedHosts.has(l.host));
    expect(badHosts, 'hosts seen by the proxy').toEqual([]);
    const unexpected = violations.filter((v) => !(allowedViolations && allowedViolations.test(v)));
    expect(unexpected, 'security policy violations').toEqual([]);
    if (allowedViolations) {
      expect(violations.some((v) => allowedViolations.test(v)), 'an expected violation').toBe(true);
    }
  }, { auto: true }],
});

export { expect };
