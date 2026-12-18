import { test, expect } from '@playwright/test';
import { apiAs, json, stateFile } from './helpers';

// Governança › Configurações: tabs Appearance · Language and region · Applications · Security and keys · Usage; the
// "visible in the catalog" switch saves as catalog_hidden_apps; old keys (#chaves, ?tab=geral) still open their tab.
test.use({ storageState: stateFile('admin') });

test('governança: abas e chave "visível no catálogo" salva @core', async ({ page }) => {
  const api = await apiAs('admin');
  const before = await json(await api.get('/api/admin/settings'));
  try {
    await page.goto('/admin');
    for (const t of ['Appearance', 'Language and region', 'Applications', 'Security and keys', 'Usage']) await expect(page.getByRole('tab', { name: t })).toBeVisible();
    await page.getByRole('tab', { name: 'Applications' }).click();
    const sw = page.locator('input[name="catalog_visible_app"][value="collector"]');
    await expect(sw).toBeChecked();
    await sw.uncheck();
    await Promise.all([page.waitForEvent('load'), page.locator('#p-applications button[type="submit"]').click()]); // saving reloads
    await expect.poll(async () => (await json(await api.get('/api/admin/settings'))).catalog_hidden_apps).toContain('collector');
    await page.goto('/admin#chaves');
    await expect(page.locator('#p-security')).toBeVisible();
    await expect(page.locator('#p-security')).toContainText('Cofre de segredos');
    await expect(page).toHaveURL(/\/admin\?tab=security$/);
    await page.goto('/admin?tab=geral');
    await expect(page.locator('#p-language')).toBeVisible();
    await page.goto('/admin');
    await expect(page.locator('#p-appearance')).toBeVisible(); // first tab = default
  } finally {
    await api.put('/api/admin/settings', { data: before });
    await api.dispose();
  }
});
