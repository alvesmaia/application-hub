import { test, expect } from '@playwright/test';
import { apiAs, json, newRoleContext, openApp, stateFile, uniq } from './helpers';

// A refused action must say so on the screen, at once: an app's own error answer (a 503 with its row and message, or a 503 page)
// is shown without the automatic new attempts meant for the gateway's "app unavailable" page, and a decision the
// hub refuses shows its message on the approval page.
test.use({ storageState: stateFile('admin') });

const RUN = uniq();

test('erro do próprio app (503) aparece na hora, sem repetir o envio', async ({ page }) => {
  let posts = 0;
  await page.route('**/_frag/servicedesk/requests/*/approval', async (route) => {
    posts += 1;
    const id = new URL(route.request().url()).pathname.split('/').at(-2);
    await route.fulfill({
      status: 503,
      contentType: 'text/html',
      body: `<tr id="ticket-${id}"><td><div class="hub-row-msg">Anexos indisponíveis (teste)</div></td></tr>`,
    });
  });
  await openApp(page, '/apps/servicedesk/requests?new=1');
  const form = page.locator('#ticket-new form');
  await form.locator('[name="title"]').fill(`Erro 503 ${RUN}`);
  await form.locator('[name="category"]').selectOption('Acessos');
  await form.locator('button[type="submit"]').click();
  await expect(page.locator('#ticket-new')).toContainText(/SD-\d{4}-\d+/);
  const proto = ((await page.locator('#ticket-new').innerText()).match(/SD-\d{4}-\d+/) || [])[0]!;
  await openApp(page, `/apps/servicedesk/requests?protocolo=${proto}`);
  const row = page.locator('tr[id^="ticket-"]').filter({ has: page.locator('form[action$="/approval"]') }).first();
  await row.locator('summary').click();
  await row.locator('form[action$="/approval"] button').click();
  await expect(page.locator('.hub-row-msg')).toContainText('Anexos indisponíveis (teste)', { timeout: 3_000 });
  expect(posts).toBe(1);
});

test('página do app que responde 503 mostra a mensagem do app, não "reiniciando"', async ({ page }) => {
  await openApp(page, '/apps/servicedesk/requests');
  let gets = 0;
  await page.route('**/_frag/servicedesk/reports**', async (route) => {
    if (route.request().method() !== 'GET') return route.continue();
    gets += 1;
    await route.fulfill({
      status: 503,
      contentType: 'text/html',
      body: '<div class="workspace-content"><p class="hub-row-msg">Banco de relatórios indisponível (teste)</p></div>',
    });
  });
  await page.locator('#app-root a[href$="/servicedesk/reports"]').first().click();
  await expect(page.locator('#app-root')).toContainText('Banco de relatórios indisponível (teste)', { timeout: 5_000 });
  await expect(page.locator('#app-root .hub-retry')).toHaveCount(0);
  expect(gets).toBe(1);
});

test('decisão recusada pelo hub mostra a mensagem na página do pedido', async ({ browser, page }) => {
  test.setTimeout(120_000);
  const octx = await newRoleContext(browser, 'operador');
  const op = await octx.newPage();
  await openApp(op, '/apps/servicedesk/requests?new=1');
  const form = op.locator('#ticket-new form');
  await form.locator('[name="title"]').fill(`Erro visível ${RUN}`);
  await form.locator('[name="category"]').selectOption('Acessos');
  await form.locator('[name="approval"]').check();
  await form.locator('button[type="submit"]').click();
  await expect(op.locator('#ticket-new')).toContainText('aguardando aprovação na Inbox');
  const proto = ((await op.locator('#ticket-new').innerText()).match(/SD-\d{4}-\d+/) || [])[0]!;
  await octx.close();
  const admin = await apiAs('admin');
  let item = '';
  await expect.poll(async () => {
    const hit = ((await json(await admin.get('/api/me/approvals'))).items as Array<Record<string, any>>)
      .find((i) => i.title.includes(proto) && i.can_decide);
    item = hit ? String(hit.id) : '';
    return item;
  }, { timeout: 60_000 }).not.toBe('');

  await page.route('**/api/me/inbox/*/decide', (route) =>
    route.fulfill({ status: 403, contentType: 'text/plain', body: 'Acesso negado: origem não permitida.' }));
  await page.goto(`/approvals/${encodeURIComponent(item)}`);
  await page.locator('button[data-decide="approve"]').click();
  await expect(page.locator('.hub-approval-error')).toContainText('origem não permitida', { timeout: 3_000 });
});
