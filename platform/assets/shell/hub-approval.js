/* hub-approval.js - approval requests and Inbox items in a side panel, on the hub's pages and on the apps'.
 *
 *  - Rows with `data-panel="<url>"` (Inbox, Approvals): a click opens the item's panel, drawn by the hub.
 *  - `[data-hub-approvals]` in an app's page: the shell puts there the person's requests of that app, with the
 *    same list and panel (`/approvals/app/{app}/`: the page's CSP reaches only that prefix).
 *  - `?hub-approval=<approval_id>` on an app page opens that request over the app's screen; closing it drops the
 *    parameter. A request the person may not see opens nothing.
 *  - The decision goes to the hub (`data-decide-url`), never to the app. */
(function () {
  'use strict';
  if (typeof document === 'undefined') return;
  const PARAM = 'hub-approval';
  const shell = document.querySelector('script[data-hub-app]')?.dataset;
  const app = shell?.hubApp || '';
  const prefix = `/approvals/app/${encodeURIComponent(app)}/`;
  let overlay = null;
  let current = null; // { url, row, prev, decided, over }

  async function getHtml(url) {
    const r = await fetch(url, { credentials: 'same-origin', headers: { accept: 'text/html' } }).catch(() => null);
    if (r && r.redirected && new URL(r.url).pathname === '/login') { location.reload(); return null; }
    return r && r.ok ? r.text() : null;
  }
  const post = (url, body) => window.HubUx.api('POST', url, body);
  const panel = () => overlay?.querySelector('.hub-req-panel');

  // ---- panel ----
  async function open(url, opts) {
    const html = await getHtml(url);
    if (html === null) return false;
    if (!overlay) {
      overlay = document.createElement('div');
      overlay.className = 'hub-req-overlay';
      document.body.append(overlay);
      document.body.classList.add('hub-modal-open');
      current = { prev: document.activeElement, ...opts, url };
    }
    const again = !!panel();
    overlay.innerHTML = html; // the hub's own template (same origin); Trusted Types' default policy cleans it on app pages
    panel().classList.toggle('again', again);
    panel().focus();
    return true;
  }
  function close() {
    if (!overlay) return;
    const { row, prev, decided, over } = current;
    overlay.remove();
    overlay = current = null;
    document.body.classList.remove('hub-modal-open');
    row?.classList.remove('selected');
    if (over) { leaveParam(decided); }
    const back = row?.isConnected ? row.querySelector('.hub-inbox-title a, .hub-inbox-open') : prev?.isConnected ? prev : null;
    (back || document.getElementById('app-root'))?.focus();
  }
  function leaveParam(decided) {
    const u = new URL(location.href);
    u.searchParams.delete(PARAM);
    if (decided) location.replace(u); // the app's own screen shows the new state
    else history.replaceState(history.state, '', u);
  }
  function openRow(row) {
    row.classList.add('selected');
    open(row.dataset.panel, { row }).then((ok) => {
      if (!ok) { row.classList.remove('selected'); refresh(); return; }
      if (row.classList.contains('unread')) row.querySelector('[data-read]')?.click(); // ux.js marks it on the server
    });
  }

  // ---- decision ----
  function fail(box, msg) {
    let p = box.querySelector('.hub-approval-error');
    if (!p) {
      p = document.createElement('p');
      p.className = 'modal-error hub-approval-error';
      p.setAttribute('role', 'alert');
      (box.querySelector('.hub-req-foot') || box).prepend(p);
    }
    p.textContent = msg;
  }
  async function decide(b) {
    const box = b.closest('[data-decide-url]');
    const buttons = [...box.querySelectorAll('.hub-req-actions button')];
    buttons.forEach((x) => { x.disabled = true; });
    try {
      if (b.hasAttribute('data-revoke')) await post('/api/admin/grants/revoke', { item: box.dataset.item });
      else await post(box.dataset.decideUrl, { decision: b.dataset.decide, comment: box.querySelector('[data-decide-comment]')?.value || '' });
    } catch (err) {
      buttons.forEach((x) => { x.disabled = false; });
      fail(box, err.message);
      return;
    }
    if (!overlay) { location.reload(); return; } // the request's own page
    current.decided = true;
    if (!await open(current.url)) close();
    refresh();
  }

  // ---- lists ----
  async function refreshPage() { // the hub's list again, without losing the panel
    const html = await getHtml(location.href);
    const cur = document.querySelector('.hub-requests');
    const next = html && new DOMParser().parseFromString(html, 'text/html').querySelector('.hub-requests');
    if (!cur || !next) return;
    cur.replaceChildren(...[...next.childNodes].map((n) => document.importNode(n, true)));
    reselect();
  }
  function reselect() {
    if (!current?.row) return;
    current.row = [...document.querySelectorAll('[data-panel]')].find((r) => r.dataset.panel === current.url) || null;
    current.row?.classList.add('selected');
  }
  const mounts = () => (app ? [...document.querySelectorAll('[data-hub-approvals]')] : []);
  async function load(el, query) {
    const q = new URLSearchParams(query);
    if ((shell.hubBase || '').startsWith('/staging/')) q.set('env', 'staging');
    el.dataset.query = q.toString();
    el.setAttribute('aria-busy', 'true');
    const html = await getHtml(`${prefix}?${q}`);
    el.removeAttribute('aria-busy');
    if (html === null || el.dataset.query !== q.toString()) return; // an older hub keeps the page's own link
    el.innerHTML = html;
    reselect();
  }
  const refresh = () => (app ? mounts().forEach((el) => load(el, el.dataset.query)) : refreshPage());
  function mount() {
    mounts().filter((el) => el.dataset.query === undefined).forEach((el) => load(el, `filter=${el.dataset.hubApprovals || 'decide'}`));
  }

  // ---- events ----
  function onListClick(e) {
    const el = e.target.closest('[data-hub-approvals]');
    const page = el && e.target.closest('.hub-pager a[href]');
    if (page) { e.preventDefault(); e.stopPropagation(); load(el, new URL(page.href).search); return; }
    const row = e.target.closest('[data-panel]');
    if (!row || e.target.closest('.hub-inbox-act') || e.button || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey) return;
    if (String(window.getSelection())) return; // selecting the row's text
    e.preventDefault();
    e.stopPropagation(); // on an app page the title's link is not the app's navigation
    openRow(row);
  }
  document.addEventListener('click', (e) => {
    const b = e.target.closest('[data-decide-url] button[data-decide], [data-decide-url] button[data-revoke]');
    if (b) { decide(b); return; }
    if (!overlay) { onListClick(e); return; }
    const typed = overlay.querySelector('[data-decide-comment]')?.value.trim();
    if (e.target.closest('[data-hub-close]') || (e.target === overlay && !typed)) close(); // a typed comment is not lost
  }, true);
  document.addEventListener('change', (e) => {
    const el = e.target.closest('[data-hub-approvals]');
    const form = el && e.target.closest('form');
    if (form) load(el, new URLSearchParams(new FormData(form)).toString());
  });
  document.addEventListener('submit', (e) => { if (e.target.closest('[data-hub-approvals]')) { e.preventDefault(); e.stopPropagation(); } }, true);
  document.addEventListener('keydown', (e) => {
    if (!overlay) return;
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(); return; }
    if (e.key !== 'Tab') return;
    const f = [...panel().querySelectorAll('a[href], button:not(:disabled), textarea')];
    const edge = e.shiftKey ? f[0] : f[f.length - 1];
    if (document.activeElement !== edge && panel().contains(document.activeElement) && document.activeElement !== panel()) return;
    e.preventDefault();
    (e.shiftKey ? f[f.length - 1] : f[0])?.focus();
  }, true);
  document.addEventListener('hub:mount', mount);
  document.addEventListener('visibilitychange', () => { if (!document.hidden && !overlay) mounts().forEach((el) => load(el, el.dataset.query)); });
  mount();
  const asked = app && new URLSearchParams(location.search).get(PARAM);
  if (asked) open(`${prefix}${encodeURIComponent(asked)}/panel`, { over: true });
})();
