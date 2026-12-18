import fs from 'node:fs';
import path from 'node:path';
import { test, expect, signIn, uploadWorkbook } from './fixtures.js';

const nativeDir = path.join(process.env.FMEA_E2E_LOG_DIR, 'native');
const BLOB_SRC = /^blob:.*#toolbar=0&navpanes=0$/;

const workflowStep = (page, label) =>
  page.getByRole('navigation', { name: 'Workflow', exact: true }).getByRole('button', { name: label });

test('07 two tabs keep their own workbooks (D4)', async ({ page, context }) => {
  const report = JSON.parse(fs.readFileSync(path.join(nativeDir, 'native', 'sample.json'), 'utf-8'));

  // Tab B is opened first and stays on the sign-in page.
  const b = await context.newPage();
  await b.goto('./');
  await expect(b.getByRole('heading', { name: 'Sign in', exact: true })).toBeVisible({ timeout: 60000 });

  // Tab A signs in and holds the sample report.
  await signIn(page);
  await uploadWorkbook(page, 'sample');

  // B, still on its sign-in page, signs in and uploads the edge workbook.
  await signIn(b);
  await uploadWorkbook(b, 'edge');

  // Each tab shows its own workbook.
  await expect(page.getByText('Workbook uploaded')).toBeVisible();
  await expect(page.locator('.file-panel-name')).toHaveText('sample.xlsx');
  await expect(b.getByText('Workbook uploaded')).toBeVisible();
  await expect(b.locator('.file-panel-name')).toHaveText('edge.xlsx');

  // B's sign-in closed nothing in A: Preview and Download still work there.
  await workflowStep(page, 'Preview Report').click();
  await expect(page.locator('iframe[title^="PDF preview of "]')).toHaveAttribute('src', BLOB_SRC, { timeout: 120000 });
  await workflowStep(page, 'Export PDF').click();
  const downloadEvent = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Download PDF', exact: true }).click();
  const download = await downloadEvent;
  expect(download.suggestedFilename()).toBe(report.pdf_filename);
});
