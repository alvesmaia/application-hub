import { test, expect } from '@playwright/test';
import { apiAs, stateFile, uniq } from './helpers';

// Variables page: a row click opens the side panel already in edit mode; internal variables are read-only;
// deleting asks for confirmation; the application counter shows the apps on hover.
test.use({ storageState: stateFile('admin') });

test('Variáveis: editar no painel, internas só leitura, excluir com confirmação @core', async ({ page }) => {
  const api = await apiAs('admin');
  const name = `E2E_PAINEL_${uniq()}`;
  const bindings = [{ app: 'inventory', env: 'producao' }, { app: 'collector', env: 'producao' }];
  const made = await api.post('/api/admin/env', { data: { name, value: 'v1', kind: 'publica', bindings } });
  expect(made.status(), await made.text()).toBeLessThan(300);
  try {
    await page.goto(`/admin/env?f.name=${name}`);
    const row = page.locator('tr[data-env-row]').filter({ hasText: name });
    await expect(row).toBeVisible();
    // Counter: hover shows the apps and environments; it does not open the panel.
    await row.locator('[data-env-count]').hover();
    const card = page.locator('#env-count-pop.show');
    await expect(card).toContainText('Produção');
    await row.locator('[data-env-count]').click();
    await expect(page.locator('[data-env-drawer]')).toBeHidden();

    // Edit on click: description saved and shown in its column.
    await row.locator('td').first().click();
    const panel = page.locator('[data-env-drawer]');
    await expect(panel.locator('#ev-desc')).toBeFocused();
    await panel.locator('#ev-desc').fill('Descrição pelo painel.');
    await panel.locator('[data-env-save]').click();
    await expect(page.locator('#toast')).toContainText('Variável atualizada');
    await expect(page.locator('tr[data-env-row]').filter({ hasText: name }).locator('.env-desc-cell')).toHaveText('Descrição pelo painel.');

    // Delete asks first; cancelling keeps the variable.
    await page.locator('tr[data-env-row]').filter({ hasText: name }).locator('td').first().click();
    await panel.locator('[data-env-delete]').click();
    const confirm = page.locator('.hub-confirm');
    await expect(confirm).toContainText(name);
    await confirm.locator('[data-hub-confirm="no"]').click();
    await expect(confirm).toHaveCount(0);
    expect((await (await api.get('/api/admin/env')).json()).some((v: { name: string }) => v.name === name)).toBe(true);
    await panel.locator('[data-env-delete]').click();
    await confirm.locator('[data-hub-confirm="yes"]').click();
    await expect(page.locator('#toast')).toContainText('Variável excluída');
    expect((await (await api.get('/api/admin/env')).json()).some((v: { name: string }) => v.name === name)).toBe(false);

    // Internal: read-only panel with its built-in description.
    await page.goto('/admin/env?f.name=PORT');
    await page.locator('tr[data-env-row]').filter({ hasText: 'PORT' }).first().locator('td').first().click();
    await expect(panel).toContainText('Injetada pela plataforma');
    await expect(panel.locator('form, [data-env-save], [data-env-delete]')).toHaveCount(0);
  } finally {
    await api.delete(`/api/admin/env/${name}`).catch(() => undefined);
    await api.dispose();
  }
});
