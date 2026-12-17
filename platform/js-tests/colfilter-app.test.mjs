// Column filters (`data-hub-colfilter`), spreadsheet style: each change applies at once (no Apply), a per-column
// "Clear filter", one "Clear filters" outside the table (filters + sort), multi-valued cells and options declared
// on the header. An adapted app keeps the same filter without JS of its own: HubKit.mount sets the table up once.
// Real Chromium via tests-e2e Playwright.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const platform = path.resolve(here, '..');
const assets = path.join(platform, 'assets/shell');
const ORIGIN = 'http://hub.test';

async function browser() {
  try {
    const pw = createRequire(path.join(platform, 'tests-e2e', 'package.json'))('playwright');
    return await pw.chromium.launch();
  } catch (_) { return null; }
}

// One page per case: a real origin, so history.replaceState (URL state) works.
async function withPage(t, html, run, qs = '') {
  const b = await browser();
  if (!b) { t.skip('Playwright/Chromium indisponível'); return; }
  try {
    const page = await b.newPage();
    await page.route(`${ORIGIN}/**`, (r) => r.fulfill({ contentType: 'text/html; charset=utf-8',
      body: `<!doctype html><html><body data-hub-i18n="{}"><main id="app-root" style="height:3000px">${html.table}</main></body></html>` }));
    await page.goto(`${ORIGIN}/t${qs}`);
    await page.addStyleTag({ content: fs.readFileSync(path.join(assets, 'hub.css'), 'utf8') });
    for (const f of html.files || ['hub-ux-colfilter.js']) await page.addScriptTag({ content: fs.readFileSync(path.join(assets, f), 'utf8') });
    await run(page);
  } finally { await b.close(); }
}

const TABLE = `<table data-hub-colfilter><thead><tr><th data-hub-col="st" data-hub-col-label="Status">Status</th><th>#</th></tr></thead>
<tbody><tr><td>Open</td><td>1</td></tr><tr><td>Done</td><td>2</td></tr><tr><td>Open</td><td>3</td></tr></tbody></table>`;
const TOOLBAR = '<div class="table-toolbar"><span>3 itens</span></div>';
const shown = (page) => page.$$eval('tbody tr', (rs) => rs.filter((r) => !r.hidden).map((r) => r.cells[1].textContent));
const box = (page, v) => page.locator(`[data-hub-cf-pop] input[value="${v}"]`);

test('app fragment: HubKit.mount gives the columns their filter, once', async (t) => {
  await withPage(t, { table: '', files: ['hub-safe.js', 'hub-kit.js', 'hub-kit-mount.js', 'hub-ux-colfilter.js'] }, async (page) => {
    const funnels = await page.evaluate((html) => {
      const root = document.getElementById('app-root');
      root.innerHTML = html;
      window.HubKit.mount(root);
      window.HubKit.mount(root);
      return root.querySelectorAll('[data-hub-cf-col]').length;
    }, TABLE);
    assert.equal(funnels, 1);
  });
});

test('the header is the button; unticking a value applies at once, ticking it back clears the filter', async (t) => {
  await withPage(t, { table: TABLE }, async (page) => {
    const btn = page.locator('[data-hub-cf-col="st"]');
    assert.equal(await btn.getAttribute('aria-label'), 'Status: filtrar');
    assert.match(await btn.textContent(), /Status/);
    await btn.click();
    assert.equal(await btn.getAttribute('aria-expanded'), 'true');
    const pop = page.locator('[data-hub-cf-pop="st"]');
    assert.equal(await pop.getByRole('button', { name: 'Aplicar' }).count(), 0);
    assert.equal(await pop.getByRole('button', { name: 'Limpar filtro' }).isDisabled(), true);
    await box(page, 'Done').uncheck();
    assert.deepEqual(await shown(page), ['1', '3']);
    assert.match(page.url(), /f\.st=Open/);
    assert.match(await btn.getAttribute('class'), /\bon\b/);
    assert.equal(await page.locator('[data-hub-cf-col="st"] .hub-cf-count').textContent(), '1');
    assert.equal(await pop.getByRole('button', { name: 'Limpar filtro' }).isDisabled(), false);
    assert.equal(await page.locator('[data-hub-cf-reset]').isDisabled(), false);
    await box(page, 'Done').check();
    assert.deepEqual(await shown(page), ['1', '2', '3']);
    assert.doesNotMatch(page.url(), /f\.st/);
    assert.equal(await page.locator('[data-hub-cf-col="st"] .hub-cf-count').isHidden(), true);
  });
});

test('unticking every value shows no row and survives a reload', async (t) => {
  await withPage(t, { table: TABLE }, async (page) => {
    await page.locator('[data-hub-cf-col="st"]').click();
    await page.locator('[data-hub-cf-pop] .hub-cf-all input').uncheck();
    assert.deepEqual(await shown(page), []);
    assert.equal(await page.locator('.hub-cf-empty').isVisible(), true);
  });
  await withPage(t, { table: TABLE }, async (page) => {
    assert.deepEqual(await shown(page), []);
  }, '?f.st=');
});

test('"Clear filter" clears only its column', async (t) => {
  const two = `<table data-hub-colfilter><thead><tr><th data-hub-col="a">A</th><th data-hub-col="n">N</th></tr></thead>
<tbody><tr><td>x</td><td>1</td></tr><tr><td>y</td><td>2</td></tr><tr><td>x</td><td>3</td></tr></tbody></table>`;
  await withPage(t, { table: two }, async (page) => {
    assert.deepEqual(await shown(page), ['3']);
    await page.locator('[data-hub-cf-col="n"]').click();
    await page.locator('[data-hub-cf-pop] .hub-cf-clear').click();
    assert.deepEqual(await shown(page), ['1', '3']);
    assert.doesNotMatch(page.url(), /f\.n=/);
    assert.match(page.url(), /f\.a=x/);
    assert.equal(await page.locator('[data-hub-cf-pop] .hub-cf-clear').isDisabled(), true);
  }, '?f.a=x&f.n=3');
});

test('"Select all" acts on the values visible under the search and is tri-state', async (t) => {
  const rows = Array.from({ length: 10 }, (_, i) => `<tr><td>${i < 5 ? 'alpha' : 'beta'}${i}</td><td>${i}</td></tr>`).join('');
  await withPage(t, { table: `<table data-hub-colfilter><thead><tr><th data-hub-col="k">K</th><th>N</th></tr></thead><tbody>${rows}</tbody></table>` }, async (page) => {
    await page.locator('[data-hub-cf-col="k"]').click();
    await page.locator('[data-hub-cf-pop] .hub-cf-search').fill('beta');
    await page.locator('[data-hub-cf-pop] .hub-cf-all input').uncheck();
    assert.deepEqual(await shown(page), ['0', '1', '2', '3', '4']);
    const all = page.locator('[data-hub-cf-pop] .hub-cf-all input');
    assert.equal(await all.evaluate((i) => i.indeterminate), true);
  });
});

test('multi-valued cells: options are the union, a row passes when any value is kept', async (t) => {
  const multi = `<table data-hub-colfilter><thead><tr><th data-hub-col="app" data-hub-col-label="Aplicação">Aplicação</th><th>#</th></tr></thead><tbody>
<tr><td data-hub-values="inv|crm" data-hub-labels="Inventário|CRM">2 aplicações</td><td>1</td></tr>
<tr><td data-hub-values="crm" data-hub-labels="CRM">CRM</td><td>2</td></tr>
<tr><td data-hub-values="">-</td><td>3</td></tr></tbody></table>`;
  await withPage(t, { table: multi }, async (page) => {
    await page.locator('[data-hub-cf-col="app"]').click();
    const labels = await page.$$eval('[data-hub-cf-pop] .hub-cf-list label', (ls) => ls.map((l) => l.textContent));
    assert.deepEqual(labels, ['CRM', 'Inventário']);
    await box(page, 'crm').uncheck();
    assert.deepEqual(await shown(page), ['1']);
  });
});

test('options declared on the header keep their order and include values no row has', async (t) => {
  const typed = `<table data-hub-colfilter><thead><tr><th data-hub-col="kind" data-hub-col-options='[["pub","Pública"],["sec","Secreta"],["int","Interna"]]'>Tipo</th><th>#</th></tr></thead><tbody>
<tr><td data-hub-value="sec">Secreta</td><td>1</td></tr><tr><td data-hub-value="pub">Pública</td><td>2</td></tr></tbody></table>`;
  await withPage(t, { table: typed }, async (page) => {
    await page.locator('[data-hub-cf-col="kind"]').click();
    const labels = await page.$$eval('[data-hub-cf-pop] .hub-cf-list label', (ls) => ls.map((l) => l.textContent));
    assert.deepEqual(labels, ['Pública', 'Secreta', 'Interna']);
    await box(page, 'pub').uncheck();
    assert.deepEqual(await shown(page), ['1']);
  });
});

test('sort applies at once; "Clear filters" resets filters and sort to the original order', async (t) => {
  await withPage(t, { table: TABLE }, async (page) => {
    const reset = page.locator('[data-hub-cf-reset]');
    assert.equal(await reset.count(), 1);
    assert.equal(await reset.isDisabled(), true);
    await page.locator('[data-hub-cf-col="st"]').click();
    await page.locator('[data-hub-cf-pop]').getByRole('button', { name: 'Ordenar A → Z' }).click();
    assert.equal(await page.locator('[data-hub-cf-pop]').count(), 0);
    assert.deepEqual(await shown(page), ['2', '1', '3']);
    assert.equal(await page.locator('th[data-hub-col="st"]').getAttribute('aria-sort'), 'ascending');
    assert.equal(await page.locator('[data-hub-cf-col="st"] .hub-cf-sort-mark').textContent(), '↑');
    assert.match(page.url(), /sort=st%3Aasc|sort=st:asc/);
    assert.equal(await reset.isDisabled(), false);
    await reset.click();
    assert.deepEqual(await shown(page), ['1', '2', '3']);
    assert.equal(await reset.isDisabled(), true);
    assert.doesNotMatch(page.url(), /sort=/);
  });
});

test('"Clear filters" sits right above the table: in its .table-toolbar when it has one', async (t) => {
  await withPage(t, { table: TABLE }, async (page) => {
    assert.equal(await page.$eval('table', (tb) => tb.previousElementSibling.querySelector('[data-hub-cf-reset]') != null), true);
  });
  await withPage(t, { table: TOOLBAR + TABLE }, async (page) => {
    assert.equal(await page.locator('.table-toolbar [data-hub-cf-reset]').count(), 1);
    assert.equal(await page.locator('[data-hub-cf-reset]').count(), 1);
  });
});

test('Esc closes and gives focus back; another column closes the first; page scroll closes', async (t) => {
  const two = `<table data-hub-colfilter><thead><tr><th data-hub-col="a">A</th><th data-hub-col="n">N</th></tr></thead>
<tbody><tr><td>x</td><td>1</td></tr></tbody></table>`;
  await withPage(t, { table: two }, async (page) => {
    await page.locator('[data-hub-cf-col="a"]').click();
    assert.equal(await page.$eval('[data-hub-cf-pop]', (p) => p.parentElement === document.body), true);
    await page.keyboard.press('Escape');
    assert.equal(await page.locator('[data-hub-cf-pop]').count(), 0);
    assert.equal(await page.evaluate(() => document.activeElement.dataset.hubCfCol), 'a');
    await page.locator('[data-hub-cf-col="a"]').click();
    await page.locator('[data-hub-cf-col="n"]').click();
    assert.deepEqual(await page.$$eval('[data-hub-cf-pop]', (ps) => ps.map((p) => p.dataset.hubCfPop)), ['n']);
    await page.evaluate(() => { window.scrollBy(0, 200); });
    await page.waitForFunction(() => !document.querySelector('[data-hub-cf-pop]'));
  });
});

test('HubKit pager: the server pager look, page sizes, and hidden when the filtered rows fit one page', async (t) => {
  const rows = Array.from({ length: 7 }, (_, i) => `<tr><td>${i < 4 ? 'a' : 'b'}</td><td>${i}</td></tr>`).join('');
  const table = `<table data-hub-colfilter data-hub-page-size="3" data-hub-page-sizes="3,5"><thead><tr><th data-hub-col="k">K</th><th>N</th></tr></thead><tbody>${rows}</tbody></table>`;
  await withPage(t, { table, files: ['hub-safe.js', 'hub-kit.js', 'hub-kit-mount.js', 'hub-ux-colfilter.js'] }, async (page) => {
    const nav = page.locator('nav.hub-pager');
    const text = async () => [await nav.locator('.hub-pager-info').textContent(), await nav.locator('.hub-pager-pos').textContent()];
    assert.deepEqual(await text(), ['1–3 de 7', 'Página 1 de 3']);
    assert.equal(await nav.getByRole('button', { name: 'Anterior' }).isDisabled(), true);
    await nav.getByRole('button', { name: 'Próxima' }).click();
    assert.deepEqual(await text(), ['4–6 de 7', 'Página 2 de 3']);
    assert.deepEqual(await shown(page), ['3', '4', '5']);
    await nav.getByLabel('Itens por página').selectOption('5');
    assert.deepEqual(await text(), ['1–5 de 7', 'Página 1 de 2']);
    await page.locator('[data-hub-cf-col="k"]').click();
    await box(page, 'a').uncheck();
    assert.equal(await nav.isHidden(), true);
    assert.deepEqual(await shown(page), ['4', '5', '6']);
  });
});
