import { test, expect, type APIRequestContext } from '@playwright/test';
import { apiAs, gotoSafe, json, stateFile } from './helpers';

// E-mail through Microsoft Graph: the hub's single "mail" connection is created on the Connections screen
// (Entra ID app registration + sender mailbox + hourly limit per app); the secret never comes back to the page.
// With the Graph simulator (profile sharepoint-sim) "Test connection" fetches only a token - no real message.
test.use({ storageState: stateFile('admin') });

const SIM = {
  tenant: '00000000-0000-0000-0000-00000000c0de',
  client: '11111111-2222-3333-4444-555555555555',
  secret: 'segredo-do-simulador',
};
const NAME = 'e2e-avisos';

async function dropMailConnections(api: APIRequestContext) {
  const v = await json(await api.get('/api/admin/connections'));
  for (const c of (v.connections || []) as { name: string; kind: string }[]) {
    if (c.kind === 'mail') await api.delete(`/api/admin/connections/${c.name}`);
  }
  return v;
}

test('conexão de e-mail: criar pela tela, única e testar o token @core', async ({ page }) => {
  const api = await apiAs('admin');
  const listed = await dropMailConnections(api);
  try {
    await gotoSafe(page, '/admin/connections');
    await page.locator('[data-conn-new-menu] > summary').click();
    await page.getByRole('menuitem', { name: 'E-mail (Microsoft 365)' }).click();
    const dlg = page.getByRole('dialog');
    await expect(dlg).toBeVisible();
    await dlg.getByLabel('Nome (usado pelos apps)').fill(NAME);
    await dlg.getByLabel('Tenant ID (diretório do Entra ID)').fill(SIM.tenant);
    await dlg.getByLabel('Client ID (app registration)').fill(SIM.client);
    await dlg.getByLabel('Autenticação').selectOption('secret');
    await dlg.getByLabel('Segredo do cliente').fill(SIM.secret);
    await dlg.getByLabel('Caixa remetente (conta de serviço)').fill('avisos@contoso.com');
    await dlg.getByLabel('E-mails por hora (por app)').fill('50');
    await dlg.getByRole('button', { name: 'Salvar' }).click();
    const row = page.locator(`tr[data-conn-row="${NAME}"]`);
    await expect(row).toBeVisible();
    await expect(row).toContainText('E-mail (Microsoft 365)');
    expect(await page.content()).not.toContain(SIM.secret);

    // At most one mail connection.
    const again = await api.post('/api/admin/connections', {
      data: { name: 'e2e-outra', kind: 'mail', tenant_id: SIM.tenant, client_id: SIM.client, secret: SIM.secret, sender: 'x@contoso.com' },
    });
    expect(again.status()).toBe(400);
    expect((await json(again)).error).toContain('uma única caixa');

    test.skip(!listed.graph || listed.graph.default !== false, 'sem o simulador do Graph');
    await row.locator('summary').click();
    await row.getByRole('menuitem', { name: 'Testar conexão' }).click();
    const result = page.locator(`[data-conn-result="${NAME}"]`);
    await expect(result).toContainText('Conexão OK', { timeout: 60_000 });
    await expect(result.locator('li[data-step="token"]')).toHaveClass(/done/);
  } finally {
    await api.delete(`/api/admin/connections/${NAME}`);
  }
});
