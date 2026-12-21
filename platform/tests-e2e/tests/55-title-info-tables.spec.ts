import { test, expect } from '@playwright/test';
import { stateFile } from './helpers';

// The page title opens the "About this page" panel (no separate "i", no eyebrow above it); tables keep one
// line per row, never scroll sideways at desktop widths and show the full text of a cut cell on hover.
test.use({ storageState: stateFile('admin') });

test('título abre o painel "Sobre esta página"; Esc fecha e volta o foco ao título @core', async ({ page }) => {
  await page.goto('/admin/tasks');
  await expect(page.locator('.page-head .eyebrow:visible')).toHaveCount(0);
  await expect(page.locator('.page-head .hub-info-toggle')).toHaveCount(0);
  const title = page.locator('h1.page-title > button.hub-title-info');
  await expect(title).toHaveText('Tasks');
  await expect(title).toHaveAttribute('aria-haspopup', 'dialog');
  await expect(title).toHaveAttribute('aria-controls', 'hub-page-info');
  await expect(title).toHaveAttribute('aria-expanded', 'false');
  await title.click();
  const panel = page.locator('#hub-page-info');
  await expect(panel).toBeVisible();
  await expect(title).toHaveAttribute('aria-expanded', 'true');
  await page.keyboard.press('Escape');
  await expect(panel).toBeHidden();
  await expect(title).toHaveAttribute('aria-expanded', 'false');
  await expect(title).toBeFocused();
});

for (const width of [1440, 1280, 1024, 800]) {
  for (const path of ['/admin/tasks', '/admin/users', '/admin/env']) {
    test(`${path} sem rolagem horizontal nas tabelas a ${width}px @core`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await page.goto(path);
      await expect(page.locator('table.data-table').first()).toBeVisible();
      // auto-layout tables are fitted on the next frame: poll until no panel scrolls sideways
      await expect.poll(() => page.locator('table.data-table').evaluateAll((ts) =>
        ts.filter((t) => t.getClientRects().length && t.parentElement!.scrollWidth > t.parentElement!.clientWidth + 1).length)).toBe(0);
      const cell = page.locator('table.data-table tbody td').first();
      if (!(await cell.count())) return; // fresh instance: no rows yet (e.g. no tasks have run)
      expect(await cell.evaluate((c) => getComputedStyle(c).whiteSpace)).toBe('nowrap');
    });
  }
}

test('célula cortada com "…" mostra o texto completo ao passar o mouse @core', async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto('/admin/env');
  const cut = page.locator('#env-table tbody td').first();
  await expect(cut).toBeVisible();
  // A long value in a cell: it ends in "…" and, on hover, the shell sets the title with the full text.
  const text = `${'VALOR_LONGO_'.repeat(40)}FIM`;
  await cut.evaluate((c, t) => { c.removeAttribute('title'); c.textContent = t; }, text);
  expect(await cut.evaluate((c) => c.scrollWidth > c.clientWidth)).toBe(true);
  await cut.hover();
  await expect(cut).toHaveAttribute('title', text);
});
