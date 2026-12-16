import { test, expect } from '@playwright/test';
import { apiAs, json, newRoleContext, openApp, stateFile, uniq } from './helpers';

// The request as a modal over the app's own screen: `?hub-approval=<approval_id>` on an app page opens the hub's
// card (the Service Desk sends its e-mails there with `open_in_app`); Esc closes it and drops the parameter,
// approving shows the new status and closing then reloads the app's page; someone outside the request gets no
// modal. Card, link and CSP: tests/test_approval_modal.py.
test.use({ storageState: stateFile('admin') });

const RUN = uniq();

test('aprovação em modal sobre a tela do app', async ({ browser, page }) => {
  test.setTimeout(180_000);
  const title = `Aprovação modal ${RUN}`;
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
  const modal = page.locator('.hub-approval-overlay [role="dialog"]');
  await expect(modal).toBeVisible();
  await expect(modal).toContainText(proto);
  await page.keyboard.press('Escape');
  await expect(modal).toHaveCount(0);
  expect(page.url()).not.toContain('hub-approval');

  await openApp(page, url);
  await modal.locator('[data-decide-comment]').fill('Aprovado no modal');
  await modal.locator('button[data-decide="approve"]').click();
  await expect(modal.locator('.hub-approval')).toHaveAttribute('data-status', 'approved', { timeout: 30_000 });
  await expect(modal.locator('button[data-decide]')).toHaveCount(0);
  await modal.locator('[data-hub-close]').click();
  await expect(page).not.toHaveURL(/hub-approval/);
  await expect(page.locator('.hub-approval-overlay')).toHaveCount(0);

  // Someone outside the request: the app's page opens, no modal.
  const lctx = await newRoleContext(browser, 'leitor');
  const lp = await lctx.newPage();
  await openApp(lp, url);
  await expect(lp.locator('.hub-approval-overlay')).toHaveCount(0);
  await Promise.all([octx.close(), lctx.close()]);
});
