import fs from 'node:fs';
import path from 'node:path';
import { test, expect, signIn, uploadWorkbook } from './fixtures.js';

const nativeDir = path.join(process.env.FMEA_E2E_LOG_DIR, 'native');
const BLOB_SRC = /^blob:.*#toolbar=0&navpanes=0$/;

const workflowStep = (page, label) =>
  page.getByRole('navigation', { name: 'Workflow', exact: true }).getByRole('button', { name: label });

test('13 open in new tab: the popup shows the preview PDF', async ({ page }) => {
  const report = JSON.parse(fs.readFileSync(path.join(nativeDir, 'native', 'sample.json'), 'utf-8'));

  await signIn(page);
  await uploadWorkbook(page, 'sample');

  // Preview: a blob: frame with the view-only parameters, and the frame loads it.
  await workflowStep(page, 'Preview Report').click();
  const frame = page.getByTitle(`PDF preview of ${report.pdf_filename}`);
  await expect(frame).toHaveAttribute('src', BLOB_SRC, { timeout: 120000 });
  const src = await frame.getAttribute('src');
  await expect.poll(() => page.frames().some((f) => f.url() === src), { timeout: 60000 }).toBe(true);

  // Open in new tab: the popup shows that blob URL (an error page would change the URL).
  const popupEvent = page.waitForEvent('popup');
  await page.getByRole('link', { name: 'Open in new tab' }).click();
  const popup = await popupEvent;
  await popup.waitForLoadState();
  expect(popup.url()).toBe(src);
  await popup.close();
});
