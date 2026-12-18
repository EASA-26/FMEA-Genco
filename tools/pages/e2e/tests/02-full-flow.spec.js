import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { test, expect, signIn, uploadWorkbook } from './fixtures.js';
import { mailtoLink } from '../../../../frontend/src/lib/email.js';

const repoRoot = fileURLToPath(new URL('../../../../', import.meta.url));
const nativeDir = path.join(process.env.FMEA_E2E_LOG_DIR, 'native');
const BLOB_SRC = /^blob:.*#toolbar=0&navpanes=0$/;
const RECIPIENT = 'qa@example.invalid';

const workflowStep = (page, label) =>
  page.getByRole('navigation', { name: 'Workflow', exact: true }).getByRole('button', { name: label });
const reportSection = (page, label) =>
  page.getByRole('navigation', { name: 'Report sections', exact: true }).getByRole('button', { name: label });

test('02 full flow: sample workbook from upload to Report complete', async ({ page }, testInfo) => {
  // A mailto: link would open the mail app: keep its href instead; downloads still work.
  await page.addInitScript(() => {
    const original = HTMLAnchorElement.prototype.click;
    HTMLAnchorElement.prototype.click = function click() {
      if (String(this.href).startsWith('mailto:')) {
        window.__fmeaMailto = this.href;
        return undefined;
      }
      return original.call(this);
    };
  });
  const report = JSON.parse(fs.readFileSync(path.join(nativeDir, 'native', 'sample.json'), 'utf-8'));

  await signIn(page);
  await uploadWorkbook(page, 'sample', { wait: false });
  await expect(page.getByRole('progressbar', { name: 'Upload progress' })).toBeVisible();
  await expect(page.getByText('Workbook uploaded')).toBeVisible({ timeout: 180000 });
  await expect(page.locator('.file-panel-name')).toHaveText(report.source_filename);

  await page.getByRole('button', { name: 'Proceed to Review Data' }).click();
  await reportSection(page, 'Data Checks').click();
  await expect(page.getByText('Ready to export · no problems found')).toBeVisible();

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

  // Download: the saved name and the bytes match the native PDF.
  await workflowStep(page, 'Export PDF').click();
  const downloadEvent = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Download PDF', exact: true }).click();
  const download = await downloadEvent;
  expect(download.suggestedFilename()).toBe(report.pdf_filename);
  const saved = testInfo.outputPath(report.pdf_filename);
  await download.saveAs(saved);
  execFileSync(
    process.env.FMEA_PYTHON || 'python',
    ['tools/pages/parity/compare.py', 'pdf', saved, path.join(nativeDir, 'native', 'sample.pdf')],
    { cwd: repoRoot },
  );

  // Mail-app path: the PDF downloads and the mailto: link has the recipients, subject and body.
  await page.locator('#email-to').fill(RECIPIENT);
  const mailDownloadEvent = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Download PDF & open email' }).click();
  await mailDownloadEvent;
  await expect
    .poll(() => page.evaluate(() => window.__fmeaMailto))
    .toBe(mailtoLink([RECIPIENT], report.station, report.analysis_date_text));

  await page.getByRole('button', { name: 'Finish', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'Report complete' })).toBeVisible();
  await page.getByRole('button', { name: 'Start a new report' }).click();
  await expect(page.getByRole('button', { name: 'Browse files' })).toBeVisible();
});
