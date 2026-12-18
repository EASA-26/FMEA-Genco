import { test, expect, password, signIn } from './fixtures.js';

const WRONG = 'Incorrect username or password.';
const LOCKED = 'Too many sign-in attempts. Please wait a few minutes and try again.';

/** One sign-in attempt; resolves once the page has the answer (the button is back). */
async function attempt(page, secret) {
  await page.getByLabel('Username', { exact: true }).fill('admin');
  await page.getByLabel('Password', { exact: true }).fill(secret);
  const button = page.getByRole('button', { name: 'Sign in', exact: true });
  await button.click();
  await expect(button).toBeEnabled({ timeout: 60000 });
  return page.getByRole('alert').filter({ hasText: 'Sign-in failed' });
}

test('01 sign-in: lockout per tab, shared sign-in, gone after the last tab closes', async ({ page, context }) => {
  await page.goto('./');
  for (let n = 1; n <= 5; n += 1) {
    const alert = await attempt(page, 'wrong-' + n);
    await expect(alert).toContainText(WRONG);
  }
  const locked = await attempt(page, password());
  await expect(locked).toContainText(LOCKED);

  // The lockout is per tab: a new tab signs in with the right password.
  const tab2 = await context.newPage();
  await signIn(tab2);
  await expect(tab2.getByRole('button', { name: 'Browse files' })).toBeVisible();
  await tab2.reload();
  await expect(tab2.getByRole('button', { name: 'Browse files' })).toBeVisible({ timeout: 180000 });
  await expect(tab2.getByRole('heading', { name: 'Sign in', exact: true })).toHaveCount(0);

  // A tab opened while another is signed in is signed in too.
  const tab3 = await context.newPage();
  await tab3.goto('./');
  await expect(tab3.getByRole('button', { name: 'Browse files' })).toBeVisible({ timeout: 180000 });
  await expect(tab3.getByRole('heading', { name: 'Sign in', exact: true })).toHaveCount(0);

  // After every tab of the site is closed, a new tab asks for sign-in again.
  await page.close();
  await tab2.close();
  await tab3.close();
  const tab4 = await context.newPage();
  await tab4.goto('./');
  await expect(tab4.getByRole('heading', { name: 'Sign in', exact: true })).toBeVisible({ timeout: 60000 });
});
