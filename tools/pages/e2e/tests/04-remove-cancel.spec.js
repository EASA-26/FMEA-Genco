import { test, expect, signIn, uploadWorkbook } from './fixtures.js';

test('04 cancel while reading, then remove: uploads still work', async ({ page }) => {
  await signIn(page);

  // Cancel while the engine reads the workbook: back to the empty Upload card.
  await uploadWorkbook(page, 'sample', { wait: false });
  await expect(page.getByText('Reading sheets and checking the data…')).toBeVisible();
  await page.getByRole('button', { name: 'Cancel', exact: true }).click({ timeout: 10000 });
  await expect(page.getByRole('button', { name: 'Browse files' })).toBeVisible();
  await expect(page.getByText('Workbook uploaded')).toBeHidden();

  // An immediate re-upload succeeds.
  await uploadWorkbook(page, 'sample');

  // Remove, then upload again.
  await page.getByRole('button', { name: 'Remove', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Browse files' })).toBeVisible();
  await uploadWorkbook(page, 'edge');
});
