import { test, expect } from '@playwright/test';
import { apiAs, CP, gotoSafe, stateFile, uniq } from './helpers';

// "Aplicar (reiniciar)" per app × environment, without restarting anything: a variable bound to an app in
// production and staging (an app with no staging container) lists both targets; only production gets the button (with the
// container it would recreate); applying staging is refused (409) and creates nothing. The button is never clicked.
test.use({ storageState: stateFile('admin') });

test('aplicar por ambiente: alvo com container tem botão; sem container, aviso e 409 sem criar nada', async ({ page }) => {
  const api = await apiAs('admin');
  // An app running in production without a staging container (earlier specs deploy or remove some apps).
  const rt = await (await api.get('/api/ops/runtime')).json();
  const live = new Set((rt.engine.live as { name: string }[]).map((x) => x.name));
  const app = (rt.apps as { id: string }[]).map((r) => r.id)
    .find((id) => live.has(`${CP}app-${id}`) && !live.has(`${CP}app-${id}__staging`))!;
  expect(app, 'um app só em produção').toBeTruthy();
  const name = `E2E_APPLY_${uniq()}`;
  const bindings = [{ app, env: 'producao' }, { app, env: 'staging' }];
  const made = await api.post('/api/admin/env', { data: { name, value: 'v1', kind: 'publica', bindings } });
  expect(made.status(), await made.text()).toBeLessThan(300);
  try {
    await gotoSafe(page, '/admin/env');
    const prod = page.locator(`[data-apply-target="${app}|producao"]`);
    const stg = page.locator(`[data-apply-target="${app}|staging"]`);
    await expect(prod).toContainText(`${CP}app-${app}`);
    await expect(prod.locator(`button[data-ops-apply="${app}"][data-env="producao"]`)).toBeVisible();
    await expect(stg).toContainText(`${CP}app-${app}__staging`);
    await expect(stg).toContainText('sem container ativo');
    await expect(stg.locator('button')).toHaveCount(0);

    const before = (await (await api.get('/api/ops/runtime')).json()).engine.live.length;
    const r = await api.post(`/api/ops/runtime/${app}/apply?env=staging`, { data: {} });
    expect(r.status()).toBe(409);
    expect((await r.json()).error).toContain('não existe');
    const after = (await (await api.get('/api/ops/runtime')).json()).engine.live.length;
    expect(after).toBe(before); // nothing created
  } finally {
    await api.delete(`/api/admin/env/${name}`);
  }
});
