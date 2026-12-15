import { test, expect, type APIRequestContext, type Page } from '@playwright/test';
import { apiAs, CP, docker, gotoSafe, json, newRoleContext, openApp, stateFile, uniq } from './helpers';

// The requester deciding their own approval, through the Service Desk sample app (admin = requester):
// - default (hub without HUB_APPROVALS_ALLOW_SELF): the admin's own two-stage request is not theirs to decide;
// - with HUB_APPROVALS_ALLOW_SELF=1 (run the instance with it and E2E_APPROVALS_ALLOW_SELF=1): the admin approves
//   stage 1 of their own request, the reader approves stage 2, the ticket moves to "Em atendimento" and the audit
//   trail marks the self-decision; a single-step request reaches the app, which keeps its own rule (requester does
//   not approve the ticket) and answers 403 - the hub shows "Falha ao avisar o app".
test.use({ storageState: stateFile('admin') });
test.describe.configure({ mode: 'serial' });

const SELF = process.env.E2E_APPROVALS_ALLOW_SELF === '1';
type Row = { id: string; title: string; status: string; stage: number; can_decide: boolean };

async function rowOf(api: APIRequestContext, proto: string): Promise<Row | undefined> {
  return ((await json(await api.get('/api/me/approvals'))).items as Row[]).find((i) => i.title.includes(proto));
}

async function ensureBrokerToken(api: APIRequestContext) {
  const env = docker('inspect', '-f', '{{range .Config.Env}}{{println .}}{{end}}', `${CP}app-servicedesk`);
  if (/^HUB_STORAGE_TOKEN=.{16,}$/m.test(env)) return;
  const r = await api.post('/api/ops/runtime/servicedesk/apply?env=producao', { data: {} });
  expect(r.status(), await r.text()).toBe(200);
}

async function openTicket(page: Page, title: string, approval: boolean): Promise<string> {
  await openApp(page, '/apps/servicedesk/requests?new=1');
  const form = page.locator('#ticket-new form');
  await form.locator('[name="title"]').fill(title);
  await form.locator('[name="category"]').selectOption('Tecnologia');
  if (approval) await form.locator('[name="approval"]').check();
  await form.locator('button[type="submit"]').click();
  await expect(page.locator('#ticket-new')).toContainText('Chamado aberto');
  return ((await page.locator('#ticket-new').innerText()).match(/SD-\d{4}-\d+/) || [])[0]!;
}

async function askTwoStages(page: Page, proto: string) {
  await openApp(page, `/apps/servicedesk/requests?protocolo=${proto}`);
  const ticket = page.locator('#app-root tr[id^="ticket-"]').filter({ hasText: proto });
  await ticket.locator('.hub-row-menu summary').click();
  await ticket.getByRole('button', { name: 'Pedir aprovação em 2 etapas' }).click();
  await expect(ticket).toContainText('Aprovação pedida', { timeout: 60_000 });
}

test('pedido em 2 etapas do próprio admin: travado por padrão; com a chave, fecha no app e audita', async ({ browser, page }) => {
  test.setTimeout(300_000);
  const admin = await apiAs('admin');
  await ensureBrokerToken(admin);
  const proto = await openTicket(page, `Auto-aprovação ${uniq()}`, false);
  await askTwoStages(page, proto);
  await expect.poll(async () => (await rowOf(admin, proto))?.status, { timeout: 60_000 }).toBe('pending');
  const id = (await rowOf(admin, proto))!.id;

  if (!SELF) {
    expect((await rowOf(admin, proto))!.can_decide).toBe(false);
    await gotoSafe(page, `/approvals/${id}`);
    await expect(page.locator('button[data-decide]')).toHaveCount(0);
    return;
  }
  // Stage 1 (role Administrador): the requester decides it.
  await expect.poll(async () => (await rowOf(admin, proto))?.can_decide, { timeout: 30_000 }).toBe(true);
  await gotoSafe(page, `/approvals/${id}`);
  await page.locator('[data-decide-comment]').fill('Própria, etapa 1');
  await page.locator('button[data-decide="approve"]').click();
  await expect.poll(async () => (await rowOf(admin, proto))?.stage, { timeout: 30_000 }).toBe(1);
  // Stage 2 (leitor@demo.local) closes it; the app receives the final result from the reader.
  const lctx = await newRoleContext(browser, 'leitor');
  const lp = await lctx.newPage();
  await gotoSafe(lp, `/approvals/${id}`);
  await lp.locator('button[data-decide="approve"]').click();
  await expect(lp.locator('.hub-approval')).toHaveAttribute('data-status', 'approved', { timeout: 30_000 });
  await lctx.close();
  await expect(async () => {
    await openApp(page, `/apps/servicedesk/requests?protocolo=${proto}`);
    await expect(page.locator('#app-root')).toContainText('Em atendimento', { timeout: 2_000 });
  }).toPass({ timeout: 60_000 });
  const audit = (await json(await admin.get('/api/admin/audit?limit=100'))) as { title: string; detail: string }[];
  expect(audit.some((e) => e.detail.endsWith('auto-aprovação (HUB_APPROVALS_ALLOW_SELF)'))).toBe(true);
});

test('pedido simples do próprio admin com a chave: o hub libera, a regra do app recusa (falha ao avisar)', async ({ page }) => {
  test.skip(!SELF, 'só com HUB_APPROVALS_ALLOW_SELF=1');
  test.setTimeout(180_000);
  const admin = await apiAs('admin');
  const proto = await openTicket(page, `Auto simples ${uniq()}`, true);
  await expect.poll(async () => (await rowOf(admin, proto))?.can_decide, { timeout: 60_000 }).toBe(true);
  const id = (await rowOf(admin, proto))!.id;
  await gotoSafe(page, `/approvals/${id}`);
  await page.locator('button[data-decide="approve"]').click();
  await expect.poll(async () => (await rowOf(admin, proto))?.status, { timeout: 30_000 }).toBe('error');
});
