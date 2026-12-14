import { test, expect } from '@playwright/test';
import { openApp, stateFile } from './helpers';

// App sidebar with sections (SDK NavSection) and nested pages (NavItem children): Automations gives admins
// "Operação" and "Administração"; in the latter "Cadastros" opens under the item and "Agendamento" in a menu beside it.
test.use({ storageState: stateFile('admin'), viewport: { width: 1366, height: 800 } });

const side = '#app-root .app-sidebar';

test('seções recolhem, lembram a escolha e abrem a que tem a página atual', async ({ page }) => {
  await openApp(page, '/apps/automations/processes');
  const current = page.locator(`${side} a.nav-child[aria-current="page"]`);
  await expect(current).toHaveText('Processos');
  await expect(page.locator(`${side} details.nav-tree.has-active`)).toHaveAttribute('open', '');
  const ops = page.locator(`${side} details.sidebar-group`).first();
  const catalog = ops.locator('a.nav-item', { hasText: 'Automações' });
  await expect(catalog).toBeVisible();
  await ops.locator('summary').click();
  await expect(catalog).toBeHidden();
  await openApp(page, '/apps/automations/processes');
  await expect(page.locator(`${side} details.sidebar-group`).first().locator('a.nav-item', { hasText: 'Automações' })).toBeHidden();
});

test('item em menu flutuante abre ao lado, cobre a linha inteira e o clique não o fecha', async ({ page }) => {
  await openApp(page, '/apps/automations/processes');
  const item = page.locator(`${side} details.nav-popup`);
  const link = item.locator('a.nav-item', { hasText: 'Gatilhos' });
  await expect(link).toBeHidden();
  await item.locator('summary').hover();
  await expect(link).toBeVisible();
  const sb = (await page.locator(side).boundingBox())!;
  const menu = (await item.locator('.nav-children').boundingBox())!;
  expect(menu.x).toBeGreaterThanOrEqual(sb.x + sb.width - 1);
  // the hover highlight fills the option: the link spans the menu minus its padding
  const box = (await link.boundingBox())!;
  expect(menu.width - box.width).toBeLessThanOrEqual(14);
  await expect(item.locator('.nav-children')).not.toContainText('Agendamento');
  await item.locator('summary').click();
  await link.hover();
  await expect(link).toBeVisible();
  await link.click();
  await expect(page).toHaveURL(/\/apps\/automations\/triggers$/);
});

test('menu recolhido: sem títulos de seção e subpáginas no menu flutuante', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('hub-app-nav', 'collapsed'));
  await openApp(page, '/apps/automations/runs');
  await expect(page.locator(`${side} summary.sidebar-caption`).first()).toBeHidden();
  const tree = page.locator(`${side} details.nav-tree`).first();
  const child = tree.locator('a.nav-item', { hasText: 'Processos' });
  await expect(child).toBeHidden();
  await tree.locator('summary').hover();
  await expect(child).toBeVisible();
});

test('card de métrica: rótulo acima do número mesmo com <span>/<strong>', async ({ page }) => {
  await openApp(page, '/apps/automations/runs');
  const card = await page.evaluate(() => {
    const c = document.createElement('div');
    c.className = 'metric-card';
    c.innerHTML = '<span class="metric-label">Total</span><strong class="metric-value">42</strong>';
    document.querySelector('#app-root .workspace-content')!.append(c);
    const [l, v] = [c.querySelector('.metric-label')!, c.querySelector('.metric-value')!].map((e) => e.getBoundingClientRect());
    c.remove();
    return { labelBottom: l.bottom, valueTop: v.top };
  });
  expect(card.valueTop).toBeGreaterThanOrEqual(card.labelBottom);
});
