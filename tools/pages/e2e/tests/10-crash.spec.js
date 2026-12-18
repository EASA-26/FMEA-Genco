import { test, expect, engineWorker, signIn, uploadWorkbook } from './fixtures.js';

const PDF_FAILED = 'The PDF could not be created. Please try again or contact support.';

/** `promise`, or a failure with `message` after `ms` milliseconds. */
function within(promise, ms, message) {
  let timer;
  const limit = new Promise((_, reject) => {
    timer = setTimeout(() => reject(new Error(message)), ms);
  });
  return Promise.race([promise, limit]).finally(() => clearTimeout(timer));
}

test('10 a crash answers Preview failed, then Workbook closed', async ({ page }) => {
  await signIn(page);
  await uploadWorkbook(page, 'sample');

  // No call is pending: an uncaught error in the engine worker; the host's crash reset ends it.
  const w = await engineWorker(page);
  const closed = new Promise((r) => w.once('close', r));
  await w.evaluate('setTimeout(() => { throw new Error("simulated") })');
  await within(closed, 30000, 'The engine worker did not close within 30 s of the crash');

  // The next report call answers the step's generic error.
  await page
    .getByRole('navigation', { name: 'Workflow', exact: true })
    .getByRole('button', { name: 'Preview Report' })
    .click();
  const failed = page.getByRole('alert').filter({ hasText: 'Preview failed' });
  await expect(failed).toBeVisible({ timeout: 120000 });
  await expect(failed).toContainText(PDF_FAILED);

  // The one after it finds no report: Workbook closed, on the Upload step.
  await failed.getByRole('button', { name: 'Try again' }).click();
  const closedNotice = page.getByRole('status').filter({ hasText: 'Workbook closed' });
  await expect(closedNotice).toBeVisible({ timeout: 120000 });
  await expect(page.getByRole('button', { name: 'Browse files' })).toBeVisible();

  // A new upload works.
  await uploadWorkbook(page, 'sample');
});
