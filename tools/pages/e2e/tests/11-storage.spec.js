import { test, expect, markerKey, signIn, uploadWorkbook } from './fixtures.js';

const BLOB_SRC = /^blob:/;

test('11 storage holds only the sign-in marker', async ({ page }) => {
  await signIn(page);
  await uploadWorkbook(page, 'sample');
  await page
    .getByRole('navigation', { name: 'Workflow', exact: true })
    .getByRole('button', { name: 'Preview Report' })
    .click();
  await expect(page.locator('iframe[title^="PDF preview of "]')).toHaveAttribute('src', BLOB_SRC, { timeout: 120000 });

  const facts = await page.evaluate(async (key) => ({
    keys: Object.keys(sessionStorage),
    raw: sessionStorage.getItem(key),
    localLength: localStorage.length,
    cookie: document.cookie,
    caches: (await caches.keys()).length,
    databases: (await indexedDB.databases()).length,
    registrations: navigator.serviceWorker ? (await navigator.serviceWorker.getRegistrations()).length : 0,
  }), markerKey);

  expect(facts.keys).toEqual([markerKey]);
  const marker = JSON.parse(facts.raw);
  expect(marker !== null && typeof marker === 'object' && !Array.isArray(marker)).toBe(true);
  expect(Object.keys(marker)).toEqual(['v', 'at']);
  expect(marker.v).toBe(1);
  expect(Number.isFinite(marker.at)).toBe(true);
  expect(facts.raw).toBe(JSON.stringify({ v: 1, at: marker.at }));
  expect(facts.localLength).toBe(0);
  expect(facts.cookie).toBe('');
  expect(facts.caches).toBe(0);
  expect(facts.databases).toBe(0);
  expect(facts.registrations).toBe(0);

  // Sign-out removes the marker as well.
  await page.getByRole('button', { name: 'Sign out' }).click();
  await expect(page.getByRole('status').filter({ hasText: 'Signed out' })).toBeVisible();
  expect(await page.evaluate(() => sessionStorage.length)).toBe(0);
});
