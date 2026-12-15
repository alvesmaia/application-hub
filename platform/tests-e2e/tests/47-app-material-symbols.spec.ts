import { test, expect } from '@playwright/test';
import { openApp, stateFile } from './helpers';

// Material Symbols in an app (CONTRATO-APP §31): the hub serves the full font, so any existing name is an icon -
// the case reported: `toggle_off` missing from the app's own cut of the font showed as text - and a name that does
// not exist (typo) draws a marker the size of an icon, never the name as text.
test.use({ storageState: stateFile('admin'), viewport: { width: 1366, height: 800 } });

test('ícone Material Symbols: nome existente vira ícone; inexistente vira marcador, nunca texto', async ({ page }) => {
  await openApp(page, '/apps/automations/processes');
  const widths = await page.evaluate(async () => {
    const root = document.querySelector('#app-root')!;
    const out: Record<string, number> = {};
    for (const [cls, name] of [['material-symbols-rounded', 'home'], ['material-symbols-outlined', 'toggle_off'],
      ['material-symbols-sharp', 'toggle_off'], ['material-symbols-rounded', 'toggel_off']]) {
      const s = document.createElement('span');
      s.className = cls;
      s.textContent = name;
      root.append(s);
      await document.fonts.load(`24px "${getComputedStyle(s).fontFamily.replace(/"/g, '')}"`, name);
      out[`${cls}:${name}`] = s.getBoundingClientRect().width;
    }
    return out;
  });
  for (const [key, w] of Object.entries(widths)) expect(w, key).toBeCloseTo(24, 0); // one icon wide, not a word
  const font = await page.evaluate(() => document.fonts.check('24px "Material Symbols Rounded"', 'home'));
  expect(font).toBe(true);
});
