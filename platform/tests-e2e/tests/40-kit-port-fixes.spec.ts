// Kit fixes found by porting an existing app: one submit per autosubmit change, column filters that keep the
// table's paging, and the app's X-Hub-Toast header reaching the browser through the gateway.
import { test, expect, type Page } from '@playwright/test';
import { openApp, stateFile } from './helpers';

test.use({ storageState: stateFile('admin') });

const APP = '/apps/inventory/dashboard';

async function inject(page: Page, html: string) {
  await page.evaluate((h) => {
    // through the kit, like an app fragment: sanitized as the app's own content, then mounted
    const kit = (window as unknown as { HubKit: { insert: (t: Element, h: string, s: string) => void } }).HubKit;
    kit.insert(document.querySelector('#app-root') as HTMLElement, h, 'innerHTML');
  }, html);
}

test('a column filter keeps the paging of data-hub-table', async ({ page }) => {
  await openApp(page, APP);
  const rows = Array.from({ length: 12 }, (_, i) => `<tr><td>${i % 2 ? 'b' : 'a'}</td><td>${i}</td></tr>`).join('');
  await inject(page, `<table id="t" data-hub-page-size="3" data-hub-colfilter><thead><tr>
    <th data-hub-col="k">K</th><th>N</th></tr></thead><tbody>${rows}</tbody></table>`);
  const visible = () => page.locator('#t tbody tr:not([hidden])');
  await expect(visible()).toHaveCount(3);
  await expect(page.locator('nav.hub-pager .hub-pager-pos')).toHaveText('Página 1 de 4');
  await page.evaluate(() => {
    const t = document.querySelector('#t') as HTMLTableElement;
    [...t.tBodies[0].rows].forEach((r) => r.toggleAttribute('data-hub-colfiltered', r.cells[0].textContent !== 'a'));
    (window as unknown as { HubKit: { paginate: (t: Element, p: number) => void } }).HubKit.paginate(t, 1);
  });
  await expect(visible()).toHaveCount(3);
  await expect(page.locator('nav.hub-pager')).toHaveCount(1);
  await expect(page.locator('nav.hub-pager .hub-pager-pos')).toHaveText('Página 1 de 2');
  await expect(page.locator('nav.hub-pager .hub-pager-info')).toHaveText('1–3 de 6');
  await page.locator('nav.hub-pager').getByRole('button', { name: 'Próxima' }).click();
  await expect(visible()).toHaveCount(3);
  await expect(visible().first().locator('td').first()).toHaveText('a');
});

test('an autosubmit select inside an app submits once', async ({ page }) => {
  await openApp(page, APP);
  const here = await page.evaluate(() => location.pathname);
  await inject(page, `<form method="get" action="${here}"><label>Items
    <select name="size" data-hub-autosubmit><option>10</option><option>25</option></select></label></form>`);
  const sent: string[] = [];
  page.on('request', (r) => { if (r.url().includes('size=25')) sent.push(r.url()); });
  await page.locator('#app-root select[name="size"]').selectOption('25');
  await expect.poll(() => sent.length).toBeGreaterThan(0);
  await page.waitForTimeout(800);
  expect(sent).toHaveLength(1);
});

test('the X-Hub-Toast header of the app reaches the browser', async ({ page }) => {
  await openApp(page, APP);
  await page.route('**/_frag/inventory/dashboard?toast=1', async (route) => {
    const res = await route.fetch();
    await route.fulfill({ response: res, headers: { ...res.headers(), 'x-hub-toast': encodeURIComponent('Salvo!') } });
  });
  await inject(page, '<a id="go" href="/apps/inventory/dashboard?toast=1">go</a>');
  await page.locator('#go').click();
  await expect(page.getByText('Salvo!')).toBeVisible();
});

test('an autosubmit select on a hub screen submits once', async ({ page }) => {
  await page.goto('/admin/audit');
  const sel = page.locator('select[data-hub-autosubmit]').first();
  const name = (await sel.getAttribute('name')) || '';
  const value = await sel.locator('option').nth(1).getAttribute('value');
  const sent: string[] = [];
  page.on('request', (r) => { if (r.url().includes(`${name}=${encodeURIComponent(value || '')}`)) sent.push(r.url()); });
  await sel.selectOption(value || '');
  await expect.poll(() => sent.length).toBeGreaterThan(0);
  await page.waitForTimeout(800);
  expect(sent).toHaveLength(1);
});

test("the shell's font does not override an app's own buttons and fields", async ({ page }) => {
  await openApp(page, APP);
  await inject(page, '<div id="own"><button type="button">Próxima</button><input name="q"></div>');
  const fonts = await page.evaluate(() => {
    const own = document.querySelector('#own') as HTMLElement;
    own.style.fontFamily = '"Courier New", monospace'; // the ported app's own face (its CSS, not the hub's)
    return [...own.querySelectorAll('button, input')].map((e) => getComputedStyle(e).fontFamily);
  });
  for (const f of fonts) expect(f).toContain('Courier New');
});
