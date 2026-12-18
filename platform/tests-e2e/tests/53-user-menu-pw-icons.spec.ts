import { test, expect } from '@playwright/test';
import { stateFile } from './helpers';

// User menu: environment in a dropdown and one full-width line between sections.
// New user modal: "Generate another" and "Copy" are icon buttons beside the field, as tall as it.
test.use({ storageState: stateFile('admin') });

test('menu do usuário: ambiente em dropdown e linhas iguais entre as seções @core', async ({ page }) => {
  await page.goto('/');
  await page.locator('.hub-user-menu summary').click();
  const pop = page.locator('.hub-user-popover');
  await expect(pop.locator('#hub-env-select')).toHaveValue('producao');
  const rules = await pop.locator('.hub-um-section').evaluateAll((els) =>
    els.map((el) => [getComputedStyle(el).borderTopWidth, Math.round(el.getBoundingClientRect().width)]));
  expect(rules.length).toBe(3);
  const popWidth = await pop.evaluate((el) => el.clientWidth);
  for (const [w, width] of rules) { expect(w).toBe('1px'); expect(width).toBe(popWidth); }
});

test('novo usuário: gerar outra e copiar viram ícones ao lado do campo @core', async ({ page }) => {
  await page.goto('/admin/users');
  await page.getByRole('button', { name: 'Novo usuário' }).click();
  const row = page.locator('.modal .pw-row');
  const input = row.locator('#user-pw');
  const gen = row.getByRole('button', { name: 'Gerar outra' });
  await expect(gen.locator('svg')).toBeVisible();
  await expect(row.getByRole('button', { name: 'Copiar' }).locator('svg')).toBeVisible();
  const before = await input.inputValue();
  await gen.click();
  await expect(input).not.toHaveValue(before);
  const [ih, bh] = [await input.evaluate((e) => e.getBoundingClientRect().height), await gen.evaluate((e) => e.getBoundingClientRect().height)];
  expect(Math.abs(ih - bh)).toBeLessThan(1);
  await page.locator('.modal [data-close]').first().click();
});
