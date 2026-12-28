import { test, expect } from '@playwright/test';
import { apiAs, json, newRoleContext, openApp, stateFile, uniq } from './helpers';

// The request as a side panel over the app's own screen: `?hub-approval=<approval_id>` on an app page opens the hub's
// card (the Service Desk sends its e-mails there with `open_in_app`); Esc closes it and drops the parameter,
// approving shows the new status and closing then reloads the app's page; someone outside the request gets no
// panel. Card, link and CSP: tests/test_approval_modal.py.
test.use({ storageState: stateFile('admin') });

const RUN = uniq();

test('aprovação em painel sobre a tela do app', async ({ browser, page }) => {
  test.setTimeout(180_000);
  const title = `Aprovação painel ${RUN}`;
  const octx = await newRoleContext(browser, 'operador');
  const op = await octx.newPage();
  await openApp(op, '/apps/servicedesk/requests?new=1');
  const form = op.locator('#ticket-new form');
  await form.locator('[name="title"]').fill(title);
  await form.locator('[name="category"]').selectOption('Acessos');
  await form.locator('[name="approval"]').check();
  await form.locator('button[type="submit"]').click();
  await expect(op.locator('#ticket-new')).toContainText('aguardando aprovação na Inbox');
  const proto = ((await op.locator('#ticket-new').innerText()).match(/SD-\d{4}-\d+/) || [])[0]!;
  const ext = `sd-${Number(proto.split('-')[2])}`;
  const admin = await apiAs('admin');
  await expect
    .poll(async () => ((await json(await admin.get('/api/me/approvals'))).items as Array<Record<string, any>>)
      .some((i) => i.title.includes(proto) && i.can_decide), { timeout: 60_000 })
    .toBe(true);

  const url = `/apps/servicedesk/requests?protocolo=${proto}&hub-approval=${ext}`;
  await openApp(page, url);
  const panel = page.locator('.hub-req-overlay [role="dialog"]');
  await expect(panel).toBeVisible();
  await expect(panel).toContainText(proto);
  await page.keyboard.press('Escape');
  await expect(panel).toHaveCount(0);
  expect(page.url()).not.toContain('hub-approval');

  await openApp(page, url);
  await panel.locator('[data-decide-comment]').fill('Aprovado no painel');
  await panel.locator('button[data-decide="approve"]').click();
  await expect(panel.locator('.hub-approval')).toHaveAttribute('data-status', 'approved', { timeout: 30_000 });
  await expect(panel.locator('button[data-decide]')).toHaveCount(0);
  await panel.locator('[data-hub-close]').click();
  await expect(page).not.toHaveURL(/hub-approval/);
  await expect(page.locator('.hub-req-overlay')).toHaveCount(0);

  // Someone outside the request: the app's page opens, no panel.
  const lctx = await newRoleContext(browser, 'leitor');
  const lp = await lctx.newPage();
  await openApp(lp, url);
  await expect(lp.locator('.hub-req-overlay')).toHaveCount(0);
  await Promise.all([octx.close(), lctx.close()]);
});

test('página de aprovações do próprio app: lista e painel do hub, só com os pedidos do app', async ({ browser, page }) => {
  test.setTimeout(180_000);
  const title = `Aprovação no app ${uniq()}`;
  const octx = await newRoleContext(browser, 'operador');
  const op = await octx.newPage();
  await openApp(op, '/apps/servicedesk/requests?new=1');
  const form = op.locator('#ticket-new form');
  await form.locator('[name="title"]').fill(title);
  await form.locator('[name="category"]').selectOption('Acessos');
  await form.locator('[name="approval"]').check();
  await form.locator('button[type="submit"]').click();
  await expect(op.locator('#ticket-new')).toContainText('aguardando aprovação na Inbox');
  const admin = await apiAs('admin');
  await expect
    .poll(async () => ((await json(await admin.get('/api/me/approvals'))).items as Array<Record<string, any>>)
      .some((i) => i.body.includes(title) && i.can_decide), { timeout: 60_000 })
    .toBe(true);

  await openApp(page, '/apps/servicedesk/dashboard');
  await page.locator('.app-sidebar a[href="/apps/servicedesk/approvals"]').click(); // app navigation, no page load
  const list = page.locator('[data-hub-approvals]');
  const row = list.locator('.hub-inbox-item').filter({ hasText: title });
  await expect(row).toBeVisible();
  await row.click();
  const panel = page.locator('.hub-req-panel');
  await expect(panel).toContainText(title);
  expect(page.url()).toMatch(/\/apps\/servicedesk\/approvals$/);
  await panel.locator('[data-decide-comment]').fill('Aprovado na página do app');
  await panel.locator('button[data-decide="approve"]').click();
  await expect(panel.locator('.hub-approval')).toHaveAttribute('data-status', 'approved', { timeout: 30_000 });
  await panel.locator('[data-hub-close]').click();
  await expect(row).toHaveCount(0); // no longer "Para decidir"
  await list.locator('select[name="filter"]').selectOption('decided');
  await expect(row).toContainText('Aprovado');

  // The requester follows it on the same page and decides nothing.
  await openApp(op, '/apps/servicedesk/approvals');
  await op.locator('[data-hub-approvals] select[name="filter"]').selectOption('requested');
  await op.locator('[data-hub-approvals] .hub-inbox-item').filter({ hasText: title }).click();
  await expect(op.locator('.hub-req-panel')).toContainText('Aprovado na página do app');
  await expect(op.locator('.hub-req-panel button[data-decide]')).toHaveCount(0);
  await octx.close();
});
