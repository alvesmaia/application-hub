// Containers › app details: the app's actions live in one "Ações" menu, and removing an app asks only for its name
// (no password: users who sign in through Entra have none in the hub).
import { test, expect } from '@playwright/test';
import { stateFile } from './helpers';

test.use({ storageState: stateFile('admin') });

test('the app actions menu removes an app with no password', async ({ page }) => {
  await page.goto('/admin/runtime');
  await page.click('tr[data-ops-row="collector|producao"]');
  const detail = page.locator('[data-ops-detail="collector|producao"]');
  await expect(detail.locator('[data-ops-db-actions] > button')).toHaveCount(0); // no loose buttons
  await detail.locator('[data-ops-app-menu] summary').click();
  const items = detail.locator('[data-ops-app-menu] [role="menuitem"]');
  await expect(items.first()).toBeVisible();
  await expect(items.last()).toHaveText(/Remover aplicação/);
  await items.last().click();
  const dlg = page.getByRole('dialog', { name: /Remover aplicação/ });
  await expect(dlg.locator('input[type="password"]')).toHaveCount(0);
  await dlg.locator('[data-rm="backup"]').uncheck();
  await dlg.locator('[data-rm="confirm"]').fill('collector');
  await dlg.getByRole('button', { name: 'Remover', exact: true }).click();
  await expect(page.locator('tr[data-ops-row="collector|producao"]')).toHaveCount(0, { timeout: 120_000 });
});
