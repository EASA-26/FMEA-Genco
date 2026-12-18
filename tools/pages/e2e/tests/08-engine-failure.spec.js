import { test, expect, password, setFaults, uploadWorkbook } from './fixtures.js';

const UNAVAILABLE = 'The FMEA service is not available right now. Please try again in a moment.';
// Pyodide only logs a warning when its WebAssembly file does not load, so each start fails only
// by the engine start timeout (180000 ms, spec section 8). That timer begins before the wait
// for it does (at page load, or at Try again), so each wait gets 60 s more.
const RETRY_LIMIT = 180000 + 60000;

test('08 engine failure shows Not ready until the files load', async ({ page }) => {
  // The waits below add up to more than the 600 s test limit of the config.
  test.setTimeout(900000);

  // The engine's WebAssembly file answers 404 (no-store), so the engine cannot start.
  setFaults(['pyodide.asm.wasm']);
  await page.goto('./');

  // By hand: signIn() would wait for Browse files, which never comes here.
  await page.getByLabel('Username', { exact: true }).fill('admin');
  await page.getByLabel('Password', { exact: true }).fill(password());
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();

  const heading = page.getByRole('heading', { name: 'Workspace not ready', exact: true });
  const notReady = page.getByRole('alert').filter({ hasText: 'Not ready' });
  await expect(heading).toBeVisible({ timeout: RETRY_LIMIT });
  await expect(notReady).toContainText('The workspace could not be prepared');
  await expect(notReady).toContainText(UNAVAILABLE);

  // Try again starts a new engine, which fails the same way.
  const retried = page.waitForEvent('worker', { timeout: 30000 });
  await notReady.getByRole('button', { name: 'Try again' }).click();
  await retried;
  await expect(heading).toBeVisible({ timeout: RETRY_LIMIT });
  await expect(notReady).toContainText('The workspace could not be prepared');
  await expect(notReady).toContainText(UNAVAILABLE);

  // Once the file loads again, Try again opens the workspace and an upload works.
  setFaults([]);
  await notReady.getByRole('button', { name: 'Try again' }).click();
  await expect(page.getByRole('button', { name: 'Browse files' })).toBeVisible({ timeout: 180000 });
  await uploadWorkbook(page, 'sample');
});
