import { test, expect, type Page } from '@playwright/test';
import { apiAs, gotoSafe, newRoleContext } from './helpers';

/* Connections: short rows, the side panel with every detail, and the checkbox lists of the forms. */
const NAME = 'e2e-painel';
const BODY = {
  name: NAME, kind: 's3', description: 'Arquivos do painel', endpoint: 'http://127.0.0.1:9', bucket: 'e2e', access_key: 'E2E',
  secret: 'segredo-e2e-painel', bindings: [{ app: 'inventory', env: 'producao' }, { app: 'inventory', env: 'staging' }, { app: 'collector', env: 'staging' }],
};

const drawer = (page: Page) => page.locator('[data-ops-drawer]');
const row = (page: Page) => page.locator(`tr[data-conn-row="${NAME}"]`);

test.describe('Connections: painel lateral @core', () => {
  test.beforeEach(async () => {
    const api = await apiAs('admin');
    await api.delete(`/api/admin/connections/${NAME}`);
    expect((await api.post('/api/admin/connections', { data: BODY })).status()).toBe(201);
  });
  test.afterEach(async () => { await (await apiAs('admin')).delete(`/api/admin/connections/${NAME}`); });

  test('linha enxuta, detalhes no painel e janela acima dele', async ({ browser }) => {
    const page = await (await newRoleContext(browser, 'admin')).newPage();
    await gotoSafe(page, '/admin/connections');
    await expect(row(page).locator('td')).toHaveCount(5);
    await expect(row(page)).toContainText('+1'); // two applications: the first one and a counter
    await expect(row(page)).not.toContainText('E2E');
    const dot = row(page).locator('[data-conn-failed]');
    await expect(dot).toBeHidden(); // never tested
    await row(page).locator('td').first().click();
    await expect(drawer(page)).toBeVisible();
    await expect(drawer(page)).toContainText('Produção, Staging');
    await expect(drawer(page)).toContainText('http://127.0.0.1:9');
    expect(await page.content()).not.toContain(BODY.secret);
    // a failed test shows its steps, now and after a reload
    await drawer(page).getByRole('button', { name: 'Testar conexão' }).click();
    await expect(page.locator(`[data-conn-result="${NAME}"]`)).toContainText('O teste falhou', { timeout: 60_000 });
    await expect(dot).toBeVisible(); // the row shows it at once, and after a reload
    await gotoSafe(page, '/admin/connections');
    await expect(dot).toBeVisible();
    await expect(dot).toHaveAttribute('title', 'O último teste falhou');
    await row(page).focus();
    await page.keyboard.press('Enter');
    await expect(drawer(page).locator('li.failed').first()).toBeVisible();
    // the form takes the panel's place, usable, and Esc closes it
    await drawer(page).getByRole('button', { name: 'Editar' }).click();
    await expect(drawer(page)).toBeHidden();
    await page.getByRole('dialog').getByRole('button', { name: 'Cancelar' }).click();
    await expect(page.getByRole('dialog')).toHaveCount(0);
  });

  test('vínculos em lista: vinculadas primeiro, um ambiente por coluna, salva', async ({ browser }) => {
    const page = await (await newRoleContext(browser, 'admin')).newPage();
    await gotoSafe(page, '/admin/connections');
    await row(page).locator('summary').click();
    await row(page).getByRole('menuitem', { name: 'Vínculos' }).click();
    const dlg = page.getByRole('dialog');
    await expect(dlg.getByRole('heading')).toContainText(NAME);
    await expect(dlg.locator('[data-binding]:checked')).toHaveCount(3);
    await expect(dlg.locator('tbody tr').nth(1).locator('input:checked')).not.toHaveCount(0);
    await expect(dlg.locator('tbody tr').nth(2).locator('input:checked')).toHaveCount(0);
    await dlg.locator('[data-binding][data-app="collector"][data-env="staging"]').uncheck();
    await dlg.getByRole('button', { name: 'Salvar' }).click();
    await expect(row(page)).not.toContainText('+1');
  });
});
