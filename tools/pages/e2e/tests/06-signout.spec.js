import { test, expect, engineWorker, signIn, uploadWorkbook } from './fixtures.js';

/** `promise`, or a failure with `message` after `ms` milliseconds. */
function within(promise, ms, message) {
  let timer;
  const limit = new Promise((_, reject) => {
    timer = setTimeout(() => reject(new Error(message)), ms);
  });
  return Promise.race([promise, limit]).finally(() => clearTimeout(timer));
}

test('06 sign-out in one tab closes the engine of the other', async ({ page, context }) => {
  // Tab A holds the sample report.
  await signIn(page);
  await uploadWorkbook(page, 'sample');

  // Tab B is signed in by A's sign-in and holds the edge report.
  const b = await context.newPage();
  await b.goto('./');
  await expect(b.getByRole('button', { name: 'Browse files' })).toBeVisible({ timeout: 180000 });
  await expect(b.getByRole('heading', { name: 'Sign in', exact: true })).toHaveCount(0);
  await uploadWorkbook(b, 'edge');
  const wB = await engineWorker(b);
  const closedB = new Promise((r) => wB.once('close', r));

  // Signing out in A.
  await page.getByRole('button', { name: 'Sign out' }).click();
  const signedOut = page.getByRole('status').filter({ hasText: 'Signed out' });
  await expect(signedOut).toBeVisible();
  // hasText ignores case, so 'You have signed out.' alone would match: check the label itself.
  await expect(signedOut.locator('.alert-label')).toHaveText('Signed out');
  await expect(signedOut).toContainText('You have signed out.');

  // B's engine closes at once and its screen does not change.
  await within(closedB, 10000, "Tab B's engine worker did not close within 10 s of the sign-out");
  await expect(b.getByText('Workbook uploaded')).toBeVisible();
  await expect(b.locator('.file-panel-name')).toHaveText('edge.xlsx');

  // B's next action asks to sign in again. B's edge report has open errors, so Preview
  // only shows "Preview blocked" and calls nothing; Accept on Data Checks is a call.
  await b
    .getByRole('navigation', { name: 'Report sections', exact: true })
    .getByRole('button', { name: 'Data Checks' })
    .click();
  await b.locator('.issue-group-error').getByRole('button', { name: /^Accept:/ }).first().click();
  const ended = b.getByRole('status').filter({ hasText: 'Session ended' });
  await expect(ended).toBeVisible({ timeout: 60000 });
  await expect(ended).toContainText('Your session has ended. Please sign in again.');
});
