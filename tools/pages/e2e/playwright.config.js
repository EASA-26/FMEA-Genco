import { defineConfig } from '@playwright/test';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const base = process.env.FMEA_PAGES_BASE;
if (base !== '/FMEA-Genco/' && base !== '/FMEA-Genco/try/') {
  throw new Error('FMEA_PAGES_BASE must be /FMEA-Genco/ or /FMEA-Genco/try/');
}
if (!process.env.FMEA_TEST_PASSWORD_FILE) {
  throw new Error('FMEA_TEST_PASSWORD_FILE is not set');
}
if (!process.env.FMEA_E2E_LOG_DIR) {
  // Worker processes load this file again and must see the same folder.
  process.env.FMEA_E2E_LOG_DIR = fs.mkdtempSync(path.join(os.tmpdir(), 'fmea-e2e-'));
}
const logDir = process.env.FMEA_E2E_LOG_DIR;
const python = process.env.FMEA_PYTHON || 'python';
const repoRoot = fileURLToPath(new URL('../../../', import.meta.url));

export default defineConfig({
  testDir: 'tests',
  globalSetup: './tests/global-setup.js',
  workers: 1,
  reporter: 'list',
  timeout: 600000,
  outputDir: process.env.FMEA_E2E_OUTPUT || 'test-results',
  use: {
    headless: false,
    trace: 'off',
    screenshot: 'off',
    video: 'off',
    acceptDownloads: true,
    baseURL: 'http://127.0.0.1:8765' + base,
    proxy: { server: 'http://127.0.0.1:8766', bypass: '127.0.0.1,localhost' },
  },
  projects: [
    { name: 'chrome', use: { channel: 'chrome' } },
    { name: 'msedge', use: { channel: 'msedge' } },
    {
      // A default Firefox shows a PDF tab and saves downloads; Playwright's build does only one at a
      // time. firefox keeps the build default (PDFs become downloads, which the download tests need);
      // test 13, the PDF tab, runs in firefox-pdf instead.
      name: 'firefox',
      testIgnore: '13-open-in-new-tab.spec.js',
      use: {
        browserName: 'firefox',
        launchOptions: {
          firefoxUserPrefs: { 'network.proxy.allow_hijacking_localhost': false },
        },
      },
    },
    {
      name: 'firefox-pdf',
      testMatch: ['00-positive-control.spec.js', '13-open-in-new-tab.spec.js'],
      use: {
        browserName: 'firefox',
        launchOptions: {
          // Playwright's Firefox build forces PDFs into downloads; a default Firefox shows them.
          firefoxUserPrefs: {
            'network.proxy.allow_hijacking_localhost': false,
            'pdfjs.disabled': false,
          },
        },
      },
    },
  ],
  webServer: [
    {
      command: `"${python}" tools/pages/serve_site.py --root frontend/dist-pages --base ${base} --port 8765 --log "${path.join(logDir, 'site-requests.jsonl')}" --faults "${path.join(logDir, 'faults.txt')}"`,
      cwd: repoRoot,
      url: 'http://127.0.0.1:8765' + base,
      reuseExistingServer: false,
    },
    {
      command: `"${python}" tools/pages/e2e/logging_proxy.py --port 8766 --log "${path.join(logDir, 'proxy-requests.jsonl')}"`,
      cwd: repoRoot,
      port: 8766,
      reuseExistingServer: false,
    },
  ],
});
