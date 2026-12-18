import { test, expect } from '@playwright/test';
import { stateFile } from './helpers';

// Governance › Versions: timeline of the CHANGELOG with the installed version marked, items linked to their
// commit (new tab) and older versions grouped by minor.
test.use({ storageState: stateFile('admin') });

test('versions: item do menu, versão instalada, commits e versões antigas agrupadas @core', async ({ page }) => {
  await page.goto('/admin');
  await expect(page.locator('.platform-rail a[href="/admin/versions"]')).toHaveCount(1);
  await page.goto('/admin/versions');
  await expect(page.locator('h1.page-title')).toHaveText('Versions');
  const installed = page.locator('.cl-rel.is-installed');
  await expect(installed).toHaveCount(1);
  await expect(installed.locator('.cl-latest')).toHaveText('Installed');
  await expect(installed.locator('h2 time')).toHaveText(/^\(\d{2}\/\d{2}\/\d{4}\)$/);
  const hash = page.locator('.cl-list > .cl-rel a.cl-hash').first();
  await expect(hash).toHaveAttribute('href', /^https:\/\/github\.com\/[^/]+\/[^/]+\/commit\/[0-9a-f]{40}$/);
  await expect(hash).toHaveAttribute('target', '_blank');
  await expect(hash).toHaveText(/^[0-9a-f]{7}$/);
  await expect(page.locator('.cl-list > .cl-rel')).toHaveCount(10);
  const older = page.locator('details.cl-older').first();
  await older.locator('summary').click();
  await expect(older.locator('.cl-rel').first()).toBeVisible();
  // the line linking the dots is thin (1px)
  const width = await page.locator('.cl-list').evaluate((el) => getComputedStyle(el, '::before').width);
  expect(width).toBe('1px');
});
