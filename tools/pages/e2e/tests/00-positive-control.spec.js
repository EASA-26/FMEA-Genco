import fs from 'node:fs';
import path from 'node:path';
import { test, expect } from './fixtures.js';

test('positive control: the proxy sees a request from a page without CSP', async ({ page }) => {
  await page.goto('about:blank');
  await page.evaluate(() => fetch('http://fmea-leak-check.invalid/').catch(() => null));
  const log = path.join(process.env.FMEA_E2E_LOG_DIR, 'proxy-requests.jsonl');
  await expect.poll(() => {
    try {
      return fs.readFileSync(log, 'utf-8').split('\n').filter(Boolean)
        .some((x) => JSON.parse(x).host === 'fmea-leak-check.invalid');
    } catch { return false; }
  }, { timeout: 10000 }).toBe(true);
});
