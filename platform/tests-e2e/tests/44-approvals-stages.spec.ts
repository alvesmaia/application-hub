import { test, expect, type APIRequestContext } from '@playwright/test';
import { apiAs, CP, docker, gotoSafe, json, newRoleContext, openApp, stateFile, uniq } from './helpers';

// Two-stage approval with an attachment, end to end: the operator asks it on an open Service Desk ticket
// ("Pedir aprovação em 2 etapas": the app uploads the ticket summary through the broker and publishes
// stages = [role Administrador, user leitor@demo.local]); the admin sees "Etapa 1 de 2", downloads the file
// and approves; the reader approves stage 2; the requester sees the final result and the ticket moves to
// "Em atendimento". E-mails are best effort: without a mail connection the flow is the same.
test.use({ storageState: stateFile('admin') });
test.describe.configure({ mode: 'serial' });

const RUN = uniq();
const TITLE = `Aprovação 2 etapas ${RUN}`;

type Row = { id: string; title: string; status: string; stage: number; stage_count: number; can_decide: boolean };

async function rowOf(api: APIRequestContext, proto: string): Promise<Row | undefined> {
  const items = (await json(await api.get('/api/me/approvals'))).items as Row[];
  return items.find((i) => i.title.includes(proto));
}

/** Every app has a broker token now, but a container started before the upgrade only gets it on Apply. */
async function ensureBrokerToken(api: APIRequestContext) {
  const env = docker('inspect', '-f', '{{range .Config.Env}}{{println .}}{{end}}', `${CP}app-servicedesk`);
  if (/^HUB_STORAGE_TOKEN=.{16,}$/m.test(env)) return;
  const r = await api.post('/api/ops/runtime/servicedesk/apply', { data: {} });
  expect(r.status(), await r.text()).toBe(200);
}

test('aprovação em 2 etapas com anexo: operador pede, admin e leitor aprovam, chamado em atendimento', async ({ browser, page }) => {
  test.setTimeout(300_000);
  const admin = await apiAs('admin');
  await ensureBrokerToken(admin);

  // Operator: opens a ticket and asks for the two-stage approval from the row menu.
  const octx = await newRoleContext(browser, 'operador');
  const op = await octx.newPage();
  await openApp(op, '/apps/servicedesk/requests?new=1');
  const form = op.locator('#ticket-new form');
  await form.locator('[name="title"]').fill(TITLE);
  await form.locator('[name="category"]').selectOption('Tecnologia');
  await form.locator('button[type="submit"]').click();
  await expect(op.locator('#ticket-new')).toContainText('Chamado aberto');
  const proto = ((await op.locator('#ticket-new').innerText()).match(/SD-\d{4}-\d+/) || [])[0]!;
  expect(proto, 'protocolo do chamado').toBeTruthy();
  await openApp(op, `/apps/servicedesk/requests?protocolo=${proto}`);
  const ticket = op.locator('#app-root tr[id^="ticket-"]').filter({ hasText: proto });
  await ticket.locator('.hub-row-menu summary').click();
  await ticket.getByRole('button', { name: 'Pedir aprovação em 2 etapas' }).click();
  await expect(ticket).toContainText('Aprovação pedida', { timeout: 60_000 });
  await expect(ticket).toContainText('Aguardando');
  // The sidebar's "Aprovações" opens the app's own page (50-approvals-panel).
  await expect(op.locator('#app-root .app-sidebar a[href="/apps/servicedesk/approvals"]')).toBeVisible();

  // Stage 1 (role Administrador): listed with "Etapa 1 de 2".
  await expect.poll(async () => (await rowOf(admin, proto))?.can_decide, { timeout: 60_000 }).toBe(true);
  const id = (await rowOf(admin, proto))!.id;
  await gotoSafe(page, '/approvals');
  await expect(page.locator(`[data-approval="${id}"]`)).toContainText('Etapa 1 de 2');
  await expect(page.locator(`[data-approval="${id}"] [data-files="1"]`)).toBeVisible();
  await page.locator(`[data-approval="${id}"]`).click(); // the side panel, with the file and the stages
  await expect(page.locator('.hub-req-panel [data-stage-state]')).toHaveCount(2);

  // The attachment: the ticket summary, always a download, never sniffed.
  const file = `Chamado ${proto}.txt`;
  const link = page.locator('[data-attachment] a[download]').filter({ hasText: file });
  await expect(link).toBeVisible();
  const res = await page.request.get((await link.getAttribute('href'))!);
  expect(res.status()).toBe(200);
  expect(res.headers()['content-disposition']).toMatch(/^attachment;/);
  expect(res.headers()['x-content-type-options']).toBe('nosniff');
  expect(res.headers()['content-type']).toMatch(/^text\/plain/);
  const text = await res.text();
  expect(text).toContain(proto);
  expect(text).toContain(TITLE);
  const [dl] = await Promise.all([page.waitForEvent('download'), link.click()]);
  expect(dl.suggestedFilename()).toBe(file);

  await page.locator('[data-decide-comment]').fill('Etapa 1 ok');
  await page.locator('button[data-decide="approve"]').click();
  await expect.poll(async () => (await rowOf(admin, proto))?.stage, { timeout: 30_000 }).toBe(1);
  await gotoSafe(page, `/approvals/${id}`);
  await expect(page.locator('[data-stage-state="done"]')).toHaveCount(1);
  await expect(page.locator('[data-stage-state="current"]')).toHaveCount(1);
  await expect(page.locator('button[data-decide]')).toHaveCount(0); // stage 2 is someone else's

  // Stage 2 (leitor@demo.local, no approve permission needed): approves and closes the request.
  const lctx = await newRoleContext(browser, 'leitor');
  const lp = await lctx.newPage();
  await gotoSafe(lp, '/approvals');
  await expect(lp.locator(`[data-approval="${id}"]`)).toContainText('Etapa 2 de 2');
  await gotoSafe(lp, `/approvals/${id}`);
  await lp.locator('[data-decide-comment]').fill('Etapa 2 ok');
  await lp.locator('button[data-decide="approve"]').click();
  await expect(lp.locator('.hub-approval')).toHaveAttribute('data-status', 'approved', { timeout: 30_000 });

  // Requester: final result with both decisions; the ticket reflects it.
  await gotoSafe(op, `/approvals/${id}`);
  await expect(op.locator('.hub-approval')).toHaveAttribute('data-status', 'approved');
  await expect(op.locator('[data-stage-state="done"]')).toHaveCount(2);
  await expect(op.locator('button[data-decide]')).toHaveCount(0);
  await expect(async () => {
    await openApp(op, `/apps/servicedesk/requests?protocolo=${proto}`);
    await expect(ticket).toContainText('Em atendimento', { timeout: 2_000 });
  }).toPass({ timeout: 60_000 });
  await lctx.close();
  await octx.close();
});
