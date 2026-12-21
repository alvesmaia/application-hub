import { test, expect } from '@playwright/test';
import { apiAs, json, stateFile } from './helpers';

// Settings › Appearance (white label): header color, uploaded logo and the "Código" box; one Save applies everything
// (settings PUT, then the brand files). The file fields are styled even though the page opens on another tab.
test.use({ storageState: stateFile('admin') });

const LOGO = Buffer.from('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 10"><rect width="40" height="10" fill="#c00"/></svg>');

test('appearance: cor da barra, logo e bloco de código salvos e aplicados @core', async ({ page }) => {
  const api = await apiAs('admin');
  const before = await json(await api.get('/api/admin/settings'));
  try {
    await page.goto('/admin?tab=language');
    await page.getByRole('tab', { name: 'Appearance' }).click();
    const panel = page.locator('#p-appearance');
    await expect(panel).toBeVisible();
    await expect(panel.locator('.hub-file')).toHaveCount(3); // enhanced while the tab was closed

    await page.locator('#chrome_color_on').check();
    await page.locator('#chrome_color').fill('#ffcc00');
    const code = page.locator('#look_code');
    await expect(code).toHaveValue(/header: #ffcc00/);
    await code.fill('header: #ffcc00\ntoggle-icon: menu\nfont: Georgia\nnonsense line');
    await expect(panel.locator('[data-code-msg]')).toContainText('nonsense line');
    await expect(page.locator('#toggle_icon')).toHaveValue('menu');
    await expect(page.locator('#brand_font')).toHaveValue('Georgia');

    await page.locator('#brand_logo').setInputFiles({ name: 'wide.svg', mimeType: 'image/svg+xml', buffer: LOGO });
    await expect(panel.locator('[data-look-preview] img')).toHaveAttribute('src', /^blob:/);
    // wrong type is refused on selection with a short note
    await page.locator('#brand_favicon').setInputFiles({ name: 'x.gif', mimeType: 'image/gif', buffer: Buffer.from('GIF89a') });
    await expect(panel.locator('.ap-note')).toBeVisible();

    await Promise.all([page.waitForEvent('load'), panel.locator('button[type="submit"]').click()]); // saving reloads
    const saved = await json(await api.get('/api/admin/settings'));
    expect(saved.chrome_color).toBe('#ffcc00');
    expect(saved.toggle_icon).toBe('menu');
    expect(saved.brand_assets.logo).toMatch(/^[0-9a-f]{12}$/);

    const header = page.locator('.platform-header');
    await expect(header).toHaveCSS('background-color', 'rgb(255, 204, 0)');
    await expect(header.locator('.brand-mark img')).toHaveAttribute('src', `/assets/brand/logo?v=${saved.brand_assets.logo}`);
    await expect(page.locator('html')).toHaveAttribute('data-hub-toggle-icon', 'menu');
    const font = await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue('--font-ui'));
    expect(font).toContain('Georgia');
    // the developer portal gets the same theme
    await page.goto('/developers');
    await expect(page.locator('.platform-header')).toHaveCSS('background-color', 'rgb(255, 204, 0)');
  } finally {
    await api.delete('/api/admin/brand/logo', { headers: { 'content-type': 'application/json' } });
    await api.put('/api/admin/settings', { data: before });
    await api.dispose();
  }
});

test('appearance: sem rolagem horizontal no celular', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 });
  await page.goto('/admin?tab=appearance');
  await expect(page.locator('#p-appearance')).toBeVisible();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(0);
});

test('appearance: portal do desenvolvedor usa a cor da barra lateral no tema claro', async ({ page }) => {
  // Regression: devdocs.css `.dev-nav{background:transparent}` beat the custom background (white text on white).
  const api = await apiAs('admin');
  const before = await json(await api.get('/api/admin/settings'));
  try {
    const r = await api.put('/api/admin/settings', { data: { ...before, sidebar_color: '#1f2933', sidebar_accent: '#f59e0b' } });
    expect(r.ok()).toBeTruthy();
    await page.emulateMedia({ colorScheme: 'light' });
    await page.goto('/developers');
    const nav = page.locator('.dev-nav');
    await expect(nav).toHaveCSS('background-color', 'rgb(31, 41, 51)');
    await expect(nav.locator('.dev-nav-head')).toHaveCSS('color', 'rgb(255, 255, 255)');
  } finally {
    await api.put('/api/admin/settings', { data: before });
    await api.dispose();
  }
});
