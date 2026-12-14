import { test, expect } from '@playwright/test';
import { openApp, stateFile } from './helpers';

// A <select> inside an app's .form-field: the shell's fixed 32px height plus the form's 10px padding left 12px
// for 13px text, so the chosen option showed cut in half (Automations' run filters, any app's filter form).
test.use({ storageState: stateFile('admin') });

test('select num .form-field mostra o texto inteiro e acompanha o campo de texto', async ({ page }) => {
  await openApp(page, '/apps/automations/runs');
  const sizes = await page.locator('#app-root .form-field select').evaluateAll((els) =>
    els.map((el) => {
      const cs = getComputedStyle(el);
      const room = el.clientHeight - parseFloat(cs.paddingTop) - parseFloat(cs.paddingBottom);
      return { id: el.id, room, text: parseFloat(cs.fontSize) * 1.2 };
    }),
  );
  expect(sizes.length).toBeGreaterThan(0);
  for (const s of sizes) expect(s.room, `${s.id}: altura útil do select`).toBeGreaterThanOrEqual(s.text);
});
