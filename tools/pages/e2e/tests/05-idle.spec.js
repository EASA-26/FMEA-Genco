import { test, expect, engineWorker, signIn, uploadWorkbook } from './fixtures.js';

/** `promise`, or a failure with `message` after `ms` milliseconds of real time. */
function within(promise, ms, message) {
  let timer;
  const limit = new Promise((_, reject) => {
    timer = setTimeout(() => reject(new Error(message)), ms);
  });
  return Promise.race([promise, limit]).finally(() => clearTimeout(timer));
}

test('05 idle: after 61 minutes the engine closes and the next action asks to sign in', async ({ page }) => {
  // Date.now and the 60 s idle check of client.js run on the fake clock.
  await page.clock.install();
  await page.goto('./');
  await signIn(page);
  await uploadWorkbook(page, 'sample');
  const w = await engineWorker(page);
  const closed = new Promise((r) => w.once('close', r));

  // 61 minutes (Playwright reads 'mm:ss' only up to 59 minutes, so '61:00' is written as hh:mm:ss).
  await page.clock.fastForward('01:01:00');
  await within(closed, 30000, 'The engine worker did not close within 30 s of the idle limit');

  // The screen does not change until the next action.
  await expect(page.getByText('Workbook uploaded')).toBeVisible();

  await page
    .getByRole('navigation', { name: 'Workflow', exact: true })
    .getByRole('button', { name: 'Preview Report' })
    .click();
  const notice = page.getByRole('status').filter({ hasText: 'Session ended' });
  await expect(notice).toBeVisible({ timeout: 60000 });
  await expect(notice).toContainText('Your session has ended. Please sign in again.');
});
