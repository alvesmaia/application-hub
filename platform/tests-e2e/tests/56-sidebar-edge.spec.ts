import { test, expect, type Page } from '@playwright/test';
import { openApp, stateFile } from './helpers';

// A collapsed sidebar opens while the mouse is on its edge (hub-edge.js): the hub's rail and the apps' sidebar, whose
// app may choose another way (`AppInfo.nav_reveal`). On an icon it stays collapsed and shows the option's name.
test.use({ storageState: stateFile('admin'), viewport: { width: 1366, height: 800 } });

const RAIL = '#hub-rail';
const SIDE = '#app-root .app-sidebar';
const box = async (page: Page, sel: string) => (await page.locator(sel).boundingBox())!;
const right = (page: Page, sel: string) => page.locator(sel).evaluate((n) => Math.round(n.getBoundingClientRect().right));
const contentLeft = (page: Page, sel: string) => page.locator(sel).evaluate((n) => Math.round(n.getBoundingClientRect().left));
const glow = (page: Page) => page.evaluate(() => { const g = document.querySelector('.hub-edge-glow'); return g ? getComputedStyle(g).opacity : '0'; });
/** A height with no icon under the right edge. */
const LOW = 700;

async function railCollapsed(page: Page) {
  await page.context().addCookies([{ name: 'hub_rail_hub', value: 'collapsed', url: process.env.HUB || 'http://127.0.0.1:8093' }]);
  await page.addInitScript(() => localStorage.setItem('hub-rail-mode:hub', 'collapsed'));
  await page.goto('/applications');
  await expect(page.locator('body')).toHaveClass(/rail-collapsed/);
  await page.mouse.move(900, 500);
}
async function appCollapsed(page: Page, reveal = '') {
  await page.addInitScript(() => localStorage.setItem('hub-app-nav', 'collapsed'));
  await openApp(page, '/apps/automations/runs');
  if (reveal) await page.locator(SIDE).evaluate((s, m) => s.setAttribute('data-hub-nav-reveal', m), reveal); // what the SDK renders
  await page.mouse.move(900, 500);
}

test('menu do hub: as duas bordas expandem e empurram a página; sair recolhe; a escolha não muda @core', async ({ page }) => {
  await railCollapsed(page);
  const rest = await right(page, RAIL);
  for (const x of [rest + 2, 2]) {
    await page.mouse.move(x, LOW);
    await expect(page.locator('body')).toHaveClass(/rail-expanded/);
    await expect.poll(() => right(page, RAIL)).toBeGreaterThan(180);
    await expect.poll(async () => (await contentLeft(page, '#app-root')) - (await right(page, RAIL))).toBeGreaterThanOrEqual(0);
    await page.mouse.move(120, 300);
    await page.waitForTimeout(500);
    await expect(page.locator('body')).toHaveClass(/rail-expanded/); // inside it stays open
    await page.mouse.move(900, 500);
    await expect(page.locator('body')).toHaveClass(/rail-collapsed/);
    await expect.poll(() => right(page, RAIL)).toBe(rest);
  }
  expect(await page.evaluate(() => localStorage.getItem('hub-rail-mode:hub'))).toBe('collapsed');
});

test('menu do hub: sobre o ícone mostra o nome e não expande; cruzar a borda até ele também não', async ({ page }) => {
  await railCollapsed(page);
  const home = page.locator(`${RAIL} .rail-item`).first();
  const b = (await home.boundingBox())!;
  await page.mouse.move((await right(page, RAIL)) + 2, b.y + b.height / 2);
  await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2);
  await page.waitForTimeout(600);
  await expect(page.locator('body')).toHaveClass(/rail-collapsed/);
  await expect(home.locator('.rail-tooltip')).toHaveCSS('opacity', '1');
  await expect(home.locator('.rail-tooltip')).toBeVisible();
});

test('realce só na junção com a página e só com o mouse sobre ela', async ({ page }) => {
  await railCollapsed(page);
  const edge = await right(page, RAIL);
  await page.mouse.move(edge + 40, LOW);
  expect(await glow(page)).toBe('0');
  await page.mouse.move(edge + 1, LOW);
  await expect(page.locator('.hub-edge-glow')).toHaveClass(/on/);
  await page.mouse.move(900, 500);
  await expect(page.locator('.hub-edge-glow')).not.toHaveClass(/on/);
  await page.mouse.move(2, LOW); // the left edge opens without it
  await expect(page.locator('.hub-edge-glow')).not.toHaveClass(/on/);
  await expect(page.locator('body')).toHaveClass(/rail-expanded/);
});

test('aberto pelo mouse: o botão fixa; recolher não reabre com o mouse parado; Esc fecha', async ({ page }) => {
  await railCollapsed(page);
  await page.mouse.move(2, LOW);
  await expect(page.locator('body')).toHaveClass(/rail-expanded/);
  await page.keyboard.press('Escape');
  await expect(page.locator('body')).toHaveClass(/rail-collapsed/);
  await page.mouse.move(900, 500);
  await page.mouse.move(2, LOW);
  await expect(page.locator('body')).toHaveClass(/rail-expanded/);
  await page.keyboard.press('Control+b');
  await page.mouse.move(900, 500);
  await page.waitForTimeout(600);
  await expect(page.locator('body')).toHaveClass(/rail-expanded/);
  expect(await page.evaluate(() => localStorage.getItem('hub-rail-mode:hub'))).toBe('expanded');
  await page.mouse.move(2, LOW);
  await page.keyboard.press('Control+b');
  await page.mouse.move(3, LOW + 5);
  await page.waitForTimeout(500);
  await expect(page.locator('body')).toHaveClass(/rail-collapsed/);
});

test('app, padrão: como o menu do hub; ícone mostra o nome @core', async ({ page }) => {
  await appCollapsed(page);
  const rest = await right(page, SIDE);
  const icon = page.locator(`${SIDE} a.nav-item`).first();
  await icon.hover();
  await page.waitForTimeout(500);
  expect(await right(page, SIDE)).toBe(rest);
  await expect(page.locator(`${SIDE} .nav-tip`)).toBeVisible();
  await expect(page.locator(`${SIDE} .nav-tip`)).toHaveText((await icon.locator('> span').first().textContent())!.trim());
  await page.mouse.move(rest + 2, LOW);
  await expect(page.locator('.hub-edge-glow')).toHaveClass(/on/);
  await expect.poll(() => right(page, SIDE)).toBeGreaterThan(180);
  await expect(page.locator(`${SIDE} .nav-tip`)).toHaveCount(0);
  await expect.poll(async () => (await contentLeft(page, '.workspace-content')) - (await right(page, SIDE))).toBe(0);
  // going to a page keeps it open under the mouse
  await page.locator(`${SIDE} a.nav-item`).nth(1).click();
  await expect(page.locator('#app-root .component-loading')).toHaveCount(0, { timeout: 10_000 });
  expect(await right(page, SIDE)).toBeGreaterThan(180);
  await page.mouse.move(900, 500);
  await expect.poll(() => right(page, SIDE)).toBe(rest);
  expect(await page.evaluate(() => localStorage.getItem('hub-app-nav'))).toBe('collapsed');
});

test('app, overlay: abre por cima e a página não se move', async ({ page }) => {
  await appCollapsed(page, 'overlay');
  const [rest, left] = [await right(page, SIDE), await contentLeft(page, '.workspace-content')];
  const width = (await box(page, '.workspace-content')).width;
  await page.mouse.move(rest + 2, LOW);
  await expect.poll(() => right(page, SIDE)).toBeGreaterThan(180);
  expect(await contentLeft(page, '.workspace-content')).toBe(left);
  expect((await box(page, '.workspace-content')).width).toBe(width);
  expect(await page.evaluate(() => !!document.elementFromPoint(150, 400)?.closest('.app-sidebar'))).toBe(true);
  await page.mouse.move(900, 500);
  await expect.poll(() => right(page, SIDE)).toBe(rest);
});

test('app, hidden: sem ícones; a borda da janela abre por cima e o botão fixa', async ({ page }) => {
  await appCollapsed(page, 'hidden');
  await expect.poll(() => right(page, SIDE)).toBe(0);
  expect(await contentLeft(page, '.workspace-content')).toBe(0);
  const toggle = page.locator(`${SIDE} .app-nav-toggle`);
  await expect(toggle).toBeVisible();
  await page.mouse.move(4, LOW);
  await expect.poll(() => right(page, SIDE)).toBeGreaterThan(180);
  expect(await contentLeft(page, '.workspace-content')).toBe(0);
  await page.mouse.move(900, 500);
  await expect.poll(() => right(page, SIDE)).toBe(0);
  await toggle.click();
  await page.mouse.move(900, 500);
  await page.waitForTimeout(600);
  expect(await contentLeft(page, '.workspace-content')).toBeGreaterThan(180);
});

test('app, click: a borda não abre, só o botão', async ({ page }) => {
  await appCollapsed(page, 'click');
  const rest = await right(page, SIDE);
  for (const x of [rest + 2, 2]) {
    await page.mouse.move(x, LOW);
    await page.waitForTimeout(500);
    expect(await right(page, SIDE)).toBe(rest);
  }
  expect(await glow(page)).toBe('0');
  await page.keyboard.press('Control+b');
  await expect.poll(() => right(page, SIDE)).toBeGreaterThan(180);
});

test('toque não abre pela borda', async ({ page }) => {
  await railCollapsed(page);
  await page.evaluate((y) => document.elementFromPoint(2, y)!.dispatchEvent(new PointerEvent('pointermove', { pointerType: 'touch', clientX: 2, clientY: y, bubbles: true })), LOW);
  await page.waitForTimeout(400);
  await expect(page.locator('body')).toHaveClass(/rail-collapsed/);
});
