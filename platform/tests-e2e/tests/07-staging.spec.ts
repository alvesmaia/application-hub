import { test, expect } from '@playwright/test';
import { CP, USERS } from './helpers';

// Environment mode in the user menu ("Env: Produção | Staging"): on the hub's screens it shows only the apps of that
// environment, linked there; inside an app it opens the same page in the other environment. The URL fixes the
// environment (`/apps/<id>` = production) and the STAGING badge sits in the header. Uses its own login.
test('Env no menu de usuário: Aplicações só do ambiente, app abre nele e volta à produção', async ({ browser }) => {
  test.skip(!CP.startsWith('app-hub-'), 'só na pilha Python');
  const ctx = await browser.newContext({ storageState: { cookies: [], origins: [] } });
  const page = await ctx.newPage();
  await page.goto('/login');
  await page.fill('#email', USERS.admin.email);
  await page.fill('#password', USERS.admin.password);
  await page.click('button.auth-submit');
  await expect(page).toHaveURL(/\/$|\/applications/);
  await page.goto('/admin/deploys');
  const link = page.locator('a[href^="/staging/apps/"]').first();
  await expect(link, 'há um app com staging ativo (rode 06-ops antes)').toBeAttached();
  const app = (await link.getAttribute('href'))!.replace('/staging', '');
  const id = app.split('/')[2];

  // Production: every app, linked to /apps/<id>, no badge.
  await page.goto('/applications');
  await expect(page.locator('[data-hub-env-badge]')).toHaveCount(0);
  const all = await page.locator('.app-card').count();
  await page.locator('.hub-user-menu summary').click();
  await page.locator('.hub-user-menu [data-hub-env="staging"]').click();

  // Staging mode: only the staging apps, linked there; the badge shows.
  await expect(page).toHaveURL((u) => u.pathname === '/applications');
  await expect(page.locator('[data-hub-env-badge]')).toHaveText('STAGING');
  const card = page.locator(`.app-card[data-app="${id}"]`);
  await expect(card.locator('a.open-link')).toHaveAttribute('href', `/staging${app}`);
  expect(await page.locator('.app-card').count()).toBeLessThanOrEqual(all);
  await card.locator('a.open-link').click();
  await expect(page).toHaveURL((u) => u.pathname === `/staging${app}`);
  await expect(page.locator('[data-hub-env-badge]')).toHaveText('STAGING');
  await expect(page.locator('#app-root .app-sidebar')).toBeVisible({ timeout: 30_000 });

  // Inside the app: "Env: Produção" opens the same app in production and turns the mode off.
  await page.locator('.hub-user-menu summary').click();
  await expect(page.locator('.hub-user-menu [data-hub-env="staging"]')).toHaveAttribute('aria-current', 'true');
  await page.locator('.hub-user-menu [data-hub-env="producao"]').click();
  await expect(page).toHaveURL((u) => u.pathname === app);
  await expect(page.locator('[data-hub-env-badge]')).toHaveCount(0);
  await expect(page.locator('#app-root .app-sidebar')).toBeVisible({ timeout: 30_000 });
  await page.goto('/applications');
  await expect(page.locator('[data-hub-env-badge]')).toHaveCount(0);
  expect(await page.locator('.app-card').count()).toBe(all);
  await ctx.close();
});
