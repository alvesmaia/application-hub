import { test, expect } from '@playwright/test';
import { stateFile } from './helpers';

// Application catalog: no "i" on the card; a click on the card (or its title, by keyboard) opens the app's side panel
// with description, version and, for admins, the stack (manifest `stack`). Star and "Open" keep their own action.
test.use({ storageState: stateFile('admin') });

test('aplicações: clicar no card abre o painel lateral da aplicação (Esc fecha) @core', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto('/applications');
  const card = page.locator('.app-card[data-app="inventory"]');
  const panel = page.locator('#app-info-inventory');
  await expect(card.locator('.hub-stack-toggle')).toHaveCount(0);
  await expect(panel).toBeHidden();
  await card.locator('p').click();
  await expect(panel).toBeVisible();
  await expect(panel.locator('h2')).toHaveText('Gestão de Ativos');
  await expect(panel).toContainText('Python 3.12 · FastAPI');
  await expect(panel).toContainText('hub-sdk-python 1.0');
  await expect(panel).toContainText('PostgreSQL 16');
  await expect(panel.locator('.hub-stack-chip')).toContainText(['python-calamine']);
  await expect(panel).toContainText(/API ligada · MCP ligado/);
  await expect(panel).toContainText(/v\d+\.\d+\.\d+/);
  await expect(panel.locator('a.primary-button')).toHaveAttribute('href', '/apps/inventory');
  await page.keyboard.press('Escape');
  await expect(panel).toBeHidden();
  await expect(card.locator('.app-card-open')).toBeFocused();
  // keyboard: the title is a button
  await page.keyboard.press('Enter');
  await expect(panel).toBeVisible();
  await panel.locator('[data-hub-info-close]').click();
  await expect(panel).toBeHidden();
  // the star keeps its own action and opens nothing
  const star = card.locator('.hub-star');
  const pressed = await star.getAttribute('aria-pressed');
  await star.click();
  await expect(star).not.toHaveAttribute('aria-pressed', pressed!);
  await expect(panel).toBeHidden();
  await star.click();
  await expect(star).toHaveAttribute('aria-pressed', pressed!);
});
