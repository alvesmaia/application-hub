import { test, expect } from '@playwright/test';
import { apiAs, CP, gotoSafe, stateFile, uniq } from './helpers';

// "Aplicar (reiniciar)" per app × environment, without restarting anything: a variable bound to the collector in
// production and staging (no staging container) lists both targets; only production gets the button (with the
// container it would recreate); applying staging is refused (409) and creates nothing. The button is never clicked.
test.use({ storageState: stateFile('admin') });

test('aplicar por ambiente: alvo com container tem botão; sem container, aviso e 409 sem criar nada', async ({ page }) => {
  const api = await apiAs('admin');
  const name = `E2E_APPLY_${uniq()}`;
  const bindings = [{ app: 'collector', env: 'producao' }, { app: 'collector', env: 'staging' }];
  const made = await api.post('/api/admin/env', { data: { name, value: 'v1', kind: 'publica', bindings } });
  expect(made.status(), await made.text()).toBeLessThan(300);
  try {
    await gotoSafe(page, '/admin/env');
    const prod = page.locator('[data-apply-target="collector|producao"]');
    const stg = page.locator('[data-apply-target="collector|staging"]');
    await expect(prod).toContainText(`${CP}app-collector`);
    await expect(prod.locator('button[data-ops-apply="collector"][data-env="producao"]')).toBeVisible();
    await expect(stg).toContainText(`${CP}app-collector__staging`);
    await expect(stg).toContainText('sem container ativo');
    await expect(stg.locator('button')).toHaveCount(0);

    const before = (await (await api.get('/api/ops/runtime')).json()).engine.live.length;
    const r = await api.post('/api/ops/runtime/collector/apply?env=staging', { data: {} });
    expect(r.status()).toBe(409);
    expect((await r.json()).error).toContain('não existe');
    const after = (await (await api.get('/api/ops/runtime')).json()).engine.live.length;
    expect(after).toBe(before); // nothing created
  } finally {
    await api.delete(`/api/admin/env/${name}`);
  }
});
