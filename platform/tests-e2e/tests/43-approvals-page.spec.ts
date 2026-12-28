import { test, expect, type APIRequestContext } from '@playwright/test';
import { apiAs, json, newRoleContext, openApp, stateFile, uniq } from './helpers';

// Approvals pages (/approvals, /approvals/{id}): a Service Desk request (outbox → hub) is listed under
// "Para decidir", opened in the side panel and approved from its page; the Inbox item links to that page and the requester
// follows it under "Solicitadas por mim". Two stages with an attachment: 44-approvals-stages; the e-mails:
// integration tests (tests/test_approval_pages.py).
test.use({ storageState: stateFile('admin') });
test.describe.configure({ mode: 'serial' });

const RUN = uniq();

async function approvals(api: APIRequestContext) {
  return (await json(await api.get('/api/me/approvals'))).items as Array<Record<string, any>>;
}

test('aprovações: lista, detalhe e aprovação pela página do pedido', async ({ browser, page }) => {
  test.setTimeout(180_000);
  const title = `Aprovação página ${RUN}`;
  const octx = await newRoleContext(browser, 'operador');
  const op = await octx.newPage();
  await openApp(op, '/apps/servicedesk/requests?new=1');
  const form = op.locator('#ticket-new form');
  await form.locator('[name="title"]').fill(title);
  await form.locator('[name="category"]').selectOption('Acessos');
  await form.locator('[name="approval"]').check();
  await form.locator('button[type="submit"]').click();
  await expect(op.locator('#ticket-new')).toContainText('aguardando aprovação na Inbox');
  const proto = ((await op.locator('#ticket-new').innerText()).match(/SD-\d{4}-\d+/) || [])[0];
  expect(proto, 'protocolo do chamado').toBeTruthy();

  const admin = await apiAs('admin');
  await expect
    .poll(async () => (await approvals(admin)).find((i) => i.title.includes(proto!) && i.can_decide)?.id, { timeout: 60_000 })
    .toBeTruthy();
  const id = (await approvals(admin)).find((i) => i.title.includes(proto!))!.id as string;

  // The Inbox item opens the request's page.
  await page.goto('/inbox?filter=approvals');
  await expect(page.locator('.hub-inbox-item').filter({ hasText: proto! }).locator('.hub-inbox-title a')).toHaveAttribute('href', `/approvals/${id}`);

  // List: "Para decidir" (default), the Inbox | Aprovações tabs and the app filter.
  await page.goto('/approvals');
  await expect(page.locator('.hub-tabbar a[aria-current="page"]')).toHaveAttribute('href', '/approvals');
  const row = page.locator(`[data-approval="${id}"]`);
  await expect(row).toContainText(proto!);
  await page.goto('/approvals?app=servicedesk');
  await expect(page.locator('h1.page-title')).toContainText('Central de Serviços');
  await expect(page.locator(`[data-approval="${id}"]`)).toBeVisible();

  // The row opens the side panel; Esc closes it and gives the focus back to the row.
  await page.locator(`[data-approval="${id}"] .hub-inbox-title a`).click();
  const panel = page.locator('.hub-req-panel');
  await expect(panel).toContainText(title);
  await expect(panel.locator('button[data-decide]')).toHaveCount(2);
  await page.keyboard.press('Escape');
  await expect(panel).toHaveCount(0);
  await expect(page.locator(`[data-approval="${id}"] .hub-inbox-title a`)).toBeFocused();

  // The request's own page (the e-mails' link): approve with a comment.
  await page.goto(`/approvals/${id}`);
  await expect(page).toHaveURL(new RegExp(`/approvals/${id}$`));
  await expect(page.locator('h1.page-title')).toContainText(proto!);
  await expect(page.getByRole('link', { name: 'Abrir na aplicação' })).toHaveAttribute('href', /\/apps\/servicedesk\/requests/);
  await page.locator('[data-decide-comment]').fill('Aprovado pela página');
  await page.locator('button[data-decide="approve"]').click();
  await expect(page.locator('.hub-approval')).toHaveAttribute('data-status', 'approved', { timeout: 30_000 });
  await expect(page.locator('button[data-decide]')).toHaveCount(0);

  // It moved to "Decididas"; the requester follows it under "Solicitadas por mim".
  await page.goto('/approvals?filter=decided');
  await expect(page.locator(`[data-approval="${id}"]`)).toBeVisible();
  await op.goto('/approvals?filter=requested');
  await expect(op.locator(`[data-approval="${id}"]`)).toContainText(proto!);
  await op.goto(`/approvals/${id}`);
  await expect(op.locator('button[data-decide]')).toHaveCount(0); // nobody decides their own request

  // Someone outside the request gets 404.
  const lctx = await newRoleContext(browser, 'leitor');
  const r = await (await lctx.newPage()).goto(`/approvals/${id}`);
  expect(r?.status()).toBe(404);
  await lctx.close();
  await octx.close();
});
