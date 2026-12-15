import { test, expect, type Page } from '@playwright/test';
import { stateFile } from './helpers';

// Loading indicator of the apps, the platform rail's round button (2 modes) and the app page header.
test.use({ storageState: stateFile('admin') });

/** Delays the app's fragment responses (slow network). */
async function slowFragments(page: Page, app: string, ms: number) {
  await page.route(`**/_frag/${app}**`, async (route) => {
    const req = route.request();
    if (req.method() !== 'GET' || new URL(req.url()).pathname.includes('/assets/')) return route.continue();
    await new Promise((r) => setTimeout(r, ms));
    await route.continue();
  });
}

test('loader: abrir o app mostra o carregador 0→100% em ~3,5 s, depois o skeleton e o conteúdo @core', async ({ browser }) => {
  const ctx = await browser.newContext({ storageState: stateFile('admin') });
  const page = await ctx.newPage();
  await page.addInitScript(() => {
    const w = window as unknown as { __pct: string[]; __t: Record<string, number> };
    w.__pct = []; w.__t = {};
    new MutationObserver(() => {
      const p = document.querySelector('.app-loading .loader-percentage');
      if (p && w.__pct[w.__pct.length - 1] !== p.textContent) w.__pct.push(p.textContent || '');
      if (!document.querySelector('.app-loading') && w.__pct.length && !w.__t.loaderGone) w.__t.loaderGone = performance.now();
      if (document.querySelector('.component-loading .skeleton-page-heading') && !w.__t.skeleton) w.__t.skeleton = performance.now();
      if (document.querySelector('.app-sidebar') && !document.querySelector('.component-loading') && !w.__t.content) w.__t.content = performance.now();
    }).observe(document, { subtree: true, childList: true, characterData: true, attributes: true });
  });
  await page.goto('/apps/inventory');
  const loader = page.locator('#app-root .app-loading');
  await expect(loader).toBeVisible();
  await expect(loader.locator('.loader-app-name')).toHaveText(/Ativos/);
  await expect(loader.locator('.loader-message')).toHaveText('Preparando sua aplicação');
  await expect(loader.locator('.loader-footer')).toContainText('Carregando workspace');
  await expect(page.locator('.platform-header')).toBeVisible();
  await expect(page.locator('#app-root .component-loading-caption')).toHaveText(/Carregando Gestão de Ativos/, { timeout: 6_000 });
  await expect(page.locator('#app-root .component-loading')).toHaveCount(0, { timeout: 6_000 });
  await expect(page.locator('#app-root .app-sidebar')).toBeVisible();
  const { pct, t } = await page.evaluate(() => { const w = window as unknown as { __pct: string[]; __t: Record<string, number> }; return { pct: w.__pct, t: w.__t }; });
  expect(pct[0]).toBe('0%');
  expect(pct[pct.length - 1]).toBe('100%');
  const nums = pct.map((x) => parseInt(x, 10));
  expect(nums.every((n, i) => i === 0 || n >= nums[i - 1]), 'percentual só cresce').toBe(true);
  expect(t.loaderGone, 'carregador por ~3,5 s').toBeGreaterThan(3300);
  expect(t.loaderGone).toBeLessThan(4600);
  expect(t.content - t.skeleton, 'skeleton por ~0,9 s').toBeGreaterThan(800);
  await ctx.close();
});

test('loader: fragmento lento - o skeleton fica até o conteúdo chegar (nunca área vazia)', async ({ browser }) => {
  const ctx = await browser.newContext({ storageState: stateFile('admin') });
  const page = await ctx.newPage();
  await slowFragments(page, 'suppliers', 8000);
  await page.goto('/apps/suppliers');
  await expect(page.locator('#app-root .component-loading')).toBeVisible({ timeout: 6_000 });
  await page.waitForTimeout(1500);
  await expect(page.locator('#app-root .component-loading')).toBeVisible();
  await expect(page.locator('#app-root .component-loading')).toHaveCount(0, { timeout: 15_000 });
  await expect(page.locator('#app-root .app-sidebar')).toBeVisible();
  await ctx.close();
});

test('loader: troca de página no app mostra só o skeleton (~0,7 s) @core', async ({ page }) => {
  await page.goto('/apps/inventory');
  await expect(page.locator('#app-root .component-loading')).toHaveCount(0, { timeout: 10_000 });
  await expect(page.locator('#app-root .app-sidebar')).toBeVisible();
  const t0 = Date.now();
  await page.locator('.sidebar-nav a.nav-item[href="/apps/inventory/movements"]').click();
  const busy = page.locator('#app-root .workspace-content.component-loading');
  await expect(busy).toBeVisible();
  await expect(page.locator('#app-root .app-loading')).toHaveCount(0);
  await expect(page.locator('#app-root .app-sidebar')).toBeVisible();
  await expect(busy).toHaveCount(0, { timeout: 10_000 });
  expect(Date.now() - t0).toBeGreaterThanOrEqual(650);
  await expect(page.locator('.sidebar-nav a.nav-item.active[href="/apps/inventory/movements"]')).toBeVisible();
  // Browser back cancels the skeleton (as in the mockup).
  await page.goBack();
  await expect(page).toHaveURL(/\/apps\/inventory$/);
  await expect(page.locator('#app-root .component-loading')).toHaveCount(0);
});

const mode = (page: Page) => page.evaluate(() => ['expanded', 'collapsed', 'hidden'].find((m) => document.body.classList.contains(`rail-${m}`)));

test('rail do hub: botão redondo na borda alterna 2 modos, lembrados entre páginas @core', async ({ browser }) => {
  const ctx = await browser.newContext({ storageState: stateFile('admin'), viewport: { width: 1280, height: 720 } });
  const page = await ctx.newPage();
  const toggle = page.locator('#hub-rail > [data-hub-rail-toggle]');
  const rail = page.locator('#hub-rail');

  await page.goto('/applications');
  expect(await mode(page)).toBe('expanded');
  await expect(page.locator('.platform-header [data-hub-rail-toggle]')).toHaveCount(0); // no longer in the header
  await expect(toggle).toHaveAttribute('aria-expanded', 'true');
  // Shows only with the pointer over the rail; it straddles the rail's right edge.
  await expect(toggle).toHaveCSS('opacity', '0');
  await rail.hover();
  await expect(toggle).toHaveCSS('opacity', '1');
  const edge = async () => {
    const b = await toggle.boundingBox(); const r = await rail.boundingBox();
    return b && r ? Math.round(b.x + b.width / 2 - (r.x + r.width)) : 99;
  };
  await expect.poll(edge).toBe(0);
  await toggle.click();
  expect(await mode(page)).toBe('collapsed');
  await expect(toggle).toHaveAttribute('aria-expanded', 'false');
  await expect.poll(async () => (await rail.boundingBox())?.width ?? 999).toBeLessThanOrEqual(60);
  await expect.poll(edge).toBe(0);
  await expect(toggle.locator('svg')).toHaveCSS('transform', 'none'); // chevron points outwards
  // A section with a single page opens it directly (no menu nor hint beside it).
  const single = rail.locator('.rail-group-single').first();
  if (await single.count()) {
    await single.locator('.rail-group-label').hover();
    await expect(single.locator('.rail-group-items')).toBeHidden();
    await expect(single.locator('.rail-group-label .rail-tooltip')).toBeHidden();
  }
  const home = rail.locator('.rail-item').first();
  await home.hover();
  await expect(home.locator('.rail-tooltip')).toBeHidden(); // a single page: no hint beside it
  await page.reload();
  expect(await mode(page)).toBe('collapsed');
  await page.locator('body').press('Control+b');
  expect(await mode(page)).toBe('expanded');
  // An app page has no hub rail, whatever was chosen outside.
  await page.locator('body').press('Control+b');
  await page.goto('/apps/inventory');
  await expect(page.locator('#app-root .app-sidebar')).toBeVisible({ timeout: 20_000 });
  expect(await mode(page)).toBe('hidden');
  await expect(rail).toHaveCount(0);
  await page.goto('/applications');
  expect(await mode(page)).toBe('collapsed');
  await page.locator('body').press('Control+b');
  await ctx.close();
});

test('app aberto: menu de apps (9 pontos), nome do app no header e botão redondo do sidebar @core', async ({ browser }) => {
  const ctx = await browser.newContext({ storageState: stateFile('admin'), viewport: { width: 1280, height: 720 } });
  const page = await ctx.newPage();
  await page.goto('/apps/inventory');
  const side = page.locator('#app-root .app-sidebar');
  await expect(side).toBeVisible({ timeout: 20_000 });
  await expect(page.locator('.hub-app-crumb')).toBeVisible();
  // Apps menu: Home, the apps the user sees (current one marked) and all apps.
  const menu = page.locator('[data-hub-apps]');
  await menu.locator('summary').click();
  await expect(menu.locator('.hub-apps-item[aria-current="page"]')).toHaveCount(1);
  await expect(menu.locator('a[href="/"]').first()).toBeVisible();
  await expect(menu.locator('a.hub-apps-all')).toHaveAttribute('href', '/applications');
  await page.keyboard.press('Escape');
  // Round collapse button: shows on sidebar hover, one chevron, toggles the app sidebar.
  const btn = side.locator('[data-hub-menu="collapse"]');
  await expect(btn).toHaveCSS('opacity', '0');
  await side.hover();
  await expect(btn).toHaveCSS('opacity', '1');
  await expect(btn.locator('svg path')).toHaveCount(1);
  const shownMenus = () => page.evaluate(() => [...document.querySelectorAll('#workspace .app-sidebar .nav-children, #workspace .app-sidebar details.has-icon>.sidebar-nav')]
    .filter((n) => { const c = getComputedStyle(n); return c.position === 'fixed' && c.visibility === 'visible' && n.getBoundingClientRect().width > 0; }).length);
  await btn.click();
  await expect(page.locator('html')).toHaveClass(/app-nav-collapsed/);
  expect(await shownMenus()).toBe(0); // no flash of every flyout while switching
  await page.mouse.move(900, 500);
  await page.locator('body').press('Control+b');
  await expect(page.locator('html')).not.toHaveClass(/app-nav-collapsed/);
  // Admin gets "Manage this app" in the user menu.
  await expect(page.locator('[data-hub-manage-app]')).toHaveAttribute('href', '/admin/deploys?app=inventory');
  await ctx.close();
});
