import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { test, expect, password, setFaults, uploadWorkbook } from './fixtures.js';

const repoRoot = fileURLToPath(new URL('../../../../', import.meta.url));
const siteLog = path.join(process.env.FMEA_E2E_LOG_DIR, 'site-requests.jsonl');

function size(file) {
  try { return fs.statSync(file).size; } catch { return 0; }
}

/** The JSON lines `file` gained after byte `offset`. */
function linesSince(file, offset) {
  if (size(file) <= offset) return [];
  return fs.readFileSync(file).subarray(offset).toString('utf-8')
    .split('\n').filter((x) => x.trim() !== '').map((x) => JSON.parse(x));
}

/** The reportlab wheel's file name, from the one lock file of the built site. */
function reportlabWheel() {
  const engineDir = path.join(repoRoot, 'frontend', 'dist-pages', 'engine');
  const dirs = fs.readdirSync(engineDir).filter((n) => n.startsWith('py-'));
  expect(dirs, 'engine folders in frontend/dist-pages/engine').toHaveLength(1);
  const lock = JSON.parse(fs.readFileSync(path.join(engineDir, dirs[0], 'fmea-lock.json'), 'utf-8'));
  const name = lock.packages.reportlab.file_name;
  expect(name).toMatch(/^reportlab-.+\.whl$/);
  return name;
}

test('12 a changed engine file stops the engine', async ({ page }) => {
  // The waits below add up to more than the 600 s test limit of the config.
  test.setTimeout(900000);

  const siteOffset = size(siteLog);
  const name = reportlabWheel();

  // The wheel is served with 200 (no-store) and one byte changed: a byte of its first file's
  // modification time, which unpacking never reads. Only its fingerprint differs.
  setFaults(['corrupt ' + name]);
  await page.goto('./');

  // By hand: signIn() would wait for Browse files, which never comes here.
  await page.getByLabel('Username', { exact: true }).fill('admin');
  await page.getByLabel('Password', { exact: true }).fill(password());
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();

  const heading = page.getByRole('heading', { name: 'Workspace not ready', exact: true });
  const notReady = page.getByRole('alert').filter({ hasText: 'Not ready' });
  await expect(heading).toBeVisible({ timeout: 180000 });
  await expect(notReady).toContainText('The workspace could not be prepared');

  // The changed wheel was served, and the changed byte is its first file's modification time,
  // which unpacking never reads, so only the fingerprint check can have stopped it.
  const served = linesSince(siteLog, siteOffset)
    .filter((l) => l.method === 'GET' && l.path.endsWith('/' + name) && l.status === 200);
  expect(served.length, 'GET of the changed wheel answered 200').toBeGreaterThan(0);

  // Try again starts a new engine, which fails the same way.
  const retried = page.waitForEvent('worker', { timeout: 30000 });
  await notReady.getByRole('button', { name: 'Try again' }).click();
  await retried;
  await expect(heading).toBeVisible({ timeout: 180000 });
  await expect(notReady).toContainText('The workspace could not be prepared', { timeout: 180000 });

  // Once the line is removed, Try again opens the workspace and an upload works.
  setFaults([]);
  await notReady.getByRole('button', { name: 'Try again' }).click();
  await expect(page.getByRole('button', { name: 'Browse files' })).toBeVisible({ timeout: 180000 });
  await uploadWorkbook(page, 'sample');
});
