import { test, expect, signIn, uploadWorkbook } from './fixtures.js';

const BLOB_SRC = /^blob:.*#toolbar=0&navpanes=0$/;

const workflowStep = (page, label) =>
  page.getByRole('navigation', { name: 'Workflow', exact: true }).getByRole('button', { name: label });
const reportSection = (page, label) =>
  page.getByRole('navigation', { name: 'Report sections', exact: true }).getByRole('button', { name: label });

test('03 edge workbook: accept one, accept all, undo; preview blocked, allowed, blocked', async ({ page }) => {
  await signIn(page);
  await uploadWorkbook(page, 'edge');

  // Blocked by the three open errors: no PDF frame.
  await workflowStep(page, 'Preview Report').click();
  await expect(page.locator('#blocked-title')).toBeVisible();
  await expect(page.locator('#blocked-title')).toContainText('3 errors');
  await expect(page.locator('iframe')).toHaveCount(0);

  // Accept one error, then the rest with Accept all.
  await reportSection(page, 'Data Checks').click();
  const errors = page.locator('.issue-group-error');
  await expect(errors.locator('.count-pill')).toHaveText('3');
  await errors.getByRole('button', { name: /^Accept:/ }).first().click();
  // The single accept took effect: one error moved to Accepted before Accept all is pressed.
  await expect(errors.locator('.count-pill')).toHaveText('2');
  await expect(page.locator('.issue-group-accepted .count-pill')).toHaveText('1');
  await errors.getByRole('button', { name: 'Accept all' }).click();
  await expect(
    page.getByRole('status').filter({ has: page.locator('.alert-label').getByText('Ready', { exact: true }) }),
  ).toBeVisible();

  // Allowed: the PDF frame.
  await workflowStep(page, 'Preview Report').click();
  await expect(page.locator('iframe[title^="PDF preview of "]')).toHaveAttribute('src', BLOB_SRC, { timeout: 120000 });

  // Undo one: the export gate runs again and blocks with one error.
  await reportSection(page, 'Data Checks').click();
  const accepted = page.locator('.issue-group-accepted');
  await accepted.getByRole('button', { name: /^Accepted/ }).click();
  await accepted.getByRole('button', { name: /^Undo:/ }).first().click();
  await expect(page.locator('.issue-group-error')).toBeVisible();
  await workflowStep(page, 'Preview Report').click();
  await expect(page.locator('#blocked-title')).toContainText('1 error');
});
