import { test, expect } from '@playwright/test';
import { openApp, stateFile } from './helpers';

// App sidebar with sections (SDK NavSection) and nested pages (NavItem children): Automations gives admins
// "Operação" and "Administração"; in the latter "Cadastros" opens under the item and "Agendamento" in a menu beside it.
// Administração has an icon: in the collapsed sidebar it is one entry whose menu lists its pages.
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
  // the painted menu (its padding box: the transparent left border only bridges the gap from the item)
  const menu = await item.locator('.nav-children').evaluate((n) => ({ x: n.getBoundingClientRect().left + n.clientLeft, width: n.clientWidth }));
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

test('menu recolhido: seção sem ícone mostra as páginas; com ícone, um item e o menu ao lado', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('hub-app-nav', 'collapsed'));
  await openApp(page, '/apps/automations/runs');
  const [ops, admin] = [page.locator(`${side} details.sidebar-group`).first(), page.locator(`${side} details.has-icon`)];
  await expect(ops.locator('summary')).toBeHidden();
  await expect(ops.locator('a.nav-item', { hasText: 'Execuções' })).toBeVisible();
  const entry = admin.locator(':scope > summary');
  await expect(entry).toBeVisible();
  const menu = admin.locator(':scope > nav.sidebar-nav');
  await expect(menu).toBeHidden();
  await entry.hover();
  await expect(menu).toBeVisible();
  // the title is a header (its aria-label), then every page; each item's name heads its pages (two items here)
  expect(await menu.evaluate((n) => getComputedStyle(n, '::before').content)).toBe('"Administração"');
  for (const name of ['Processos', 'Pacotes', 'Gatilhos']) await expect(menu.locator('a.nav-item', { hasText: name })).toBeVisible();
  await expect(menu.locator('summary', { hasText: 'Agendamento' })).toBeVisible();
  const sb = (await page.locator(side).boundingBox())!;
  const link = menu.locator('a.nav-item', { hasText: 'Gatilhos' });
  const at = (await link.boundingBox())!;
  expect(at.x).toBeGreaterThanOrEqual(sb.x + sb.width);
  // straight from the entry to the option, as a person does (locator.hover would scroll the page first and leave
  // the entry, which closes the menu)
  await page.mouse.move(at.x + at.width / 2, at.y + at.height / 2, { steps: 8 });
  await page.mouse.click(at.x + at.width / 2, at.y + at.height / 2);
  await expect(page).toHaveURL(/\/apps\/automations\/triggers$/);
  await expect(page.locator(`${side} details.has-icon > summary`)).toHaveCSS('box-shadow', /inset/); // holds the current page
});

test('janela baixa: a barra rola e o menu ao lado cabe na janela', async ({ page }) => {
  await page.setViewportSize({ width: 1366, height: 360 });
  await openApp(page, '/apps/automations/processes');
  const bar = page.locator(side);
  expect(await bar.evaluate((n) => n.scrollHeight > n.clientHeight && getComputedStyle(n).overflowY === 'auto')).toBe(true);
  const item = page.locator(`${side} details.nav-popup`);
  await item.locator('summary').scrollIntoViewIfNeeded();
  await item.locator('summary').hover();
  const menu = (await item.locator('.nav-children').boundingBox())!;
  expect(menu.y).toBeGreaterThanOrEqual(0);
  expect(menu.y + menu.height).toBeLessThanOrEqual(360);
  await expect(item.locator('a.nav-item', { hasText: 'Gatilhos' })).toBeVisible();
});

test('max_visible: a lista mostra N itens e o resto rola', async ({ page }) => {
  await openApp(page, '/apps/automations/processes');
  const list = page.locator(`${side} details.nav-tree.has-active .nav-children`);
  const sizes = await list.evaluate((n) => {
    for (let i = 0; i < 4; i++) n.insertAdjacentHTML('beforeend', `<a class="nav-item nav-child" href="#"><span>Extra ${i}</span></a>`);
    n.setAttribute('style', '--nav-max:3'); // what NavItem(max_visible=3) renders
    return { client: n.clientHeight, scroll: n.scrollHeight, row: (n.querySelector('a') as HTMLElement).offsetHeight };
  });
  expect(sizes.scroll).toBeGreaterThan(sizes.client);
  expect(sizes.client).toBeLessThanOrEqual(sizes.row * 3 + 12);
});

test('menu recolhido com marcação fora do contrato: só ícones, sem rolagem lateral', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('hub-app-nav', 'collapsed'));
  await openApp(page, '/apps/automations/runs');
  const r = await page.locator(side).evaluate((s) => {
    const own = document.createElement('div');
    own.innerHTML = '<div class="menu-title" style="font-size:11px;white-space:nowrap">Relatórios gerenciais</div>'
      + '<nav class="sidebar-nav"><a class="nav-item" href="#"><svg viewBox="0 0 24 24"><path d="M4 20V10"/></svg>Consolidado mensal</a></nav>';
    s.insertBefore(own, s.querySelector('.sidebar-bottom'));
    const link = own.querySelector('a')!.getBoundingClientRect();
    return { title: getComputedStyle(own.firstElementChild!).display, wide: s.scrollWidth - s.clientWidth, linkRight: link.right, side: s.getBoundingClientRect().right };
  });
  expect(r.title).toBe('none');
  expect(r.wide).toBe(0);
  expect(r.linkRight).toBeLessThanOrEqual(r.side);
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
