/* hub-approval.js - `?hub-approval=<approval_id>` on an app page opens that request as a modal over the app's
 * screen: the card is the hub's own (`/approvals/app/{app}/{id}/card`, same as the request's page) and the
 * decision goes to the hub (`/approvals/app/{app}/{id}/decide`: the page's CSP reaches only that app's prefix),
 * never to the app. A request the user may not see (or an unknown id) opens nothing. Closing it (Esc, ×, click outside) drops the parameter from the address. */
(function () {
  'use strict';
  if (typeof document === 'undefined') return;
  const params = new URLSearchParams(location.search);
  const id = params.get('hub-approval');
  const app = document.querySelector('script[data-hub-app]')?.dataset.hubApp;
  if (!id || !app) return;
  const cardUrl = `/approvals/app/${encodeURIComponent(app)}/${encodeURIComponent(id)}/card`;
  let host = null;
  let prev = null;
  let decided = false; // closing after a decision reloads the app's page: its own list shows the new state

  function close() {
    if (!host) return;
    host.remove();
    host = null;
    document.removeEventListener('keydown', onKey, true);
    params.delete('hub-approval');
    const q = params.toString();
    const url = location.pathname + (q ? `?${q}` : '') + location.hash;
    if (decided) {
      location.replace(url);
      return;
    }
    history.replaceState(history.state, '', url);
    if (prev && prev.focus) prev.focus();
  }

  function onKey(e) {
    if (e.key !== 'Escape') return;
    e.preventDefault();
    e.stopPropagation();
    close();
  }

  function open() {
    prev = document.activeElement;
    host = document.createElement('div');
    host.className = 'overlay hub-approval-overlay';
    host.addEventListener('click', onClick);
    document.addEventListener('keydown', onKey, true);
    document.body.append(host);
  }

  async function load() {
    const r = await fetch(cardUrl, { credentials: 'same-origin', headers: { accept: 'text/html' } });
    if (!r.ok) return;
    const html = await r.text();
    if (!host) open();
    host.innerHTML = html; // the hub's own template (same origin); Trusted Types' default policy still cleans it
    const first = host.querySelector('[data-decide-comment]') || host.querySelector('[data-hub-close]');
    if (first) first.focus();
  }

  function fail(b, msg) {
    b.disabled = false;
    const card = b.closest('[data-item]');
    let p = card.querySelector('.hub-approval-error');
    if (!p) {
      p = document.createElement('p');
      p.className = 'modal-error hub-approval-error';
      p.setAttribute('role', 'alert');
      card.append(p);
    }
    p.textContent = msg;
  }

  async function decide(b) {
    const comment = host.querySelector('[data-decide-comment]')?.value || '';
    b.disabled = true;
    const r = await fetch(`/approvals/app/${encodeURIComponent(app)}/${encodeURIComponent(id)}/decide`, {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'content-type': 'application/json', accept: 'application/json' },
      body: JSON.stringify({ decision: b.dataset.decide, comment }),
    }).catch(() => null);
    if (r && r.ok) {
      decided = true;
      return load(); // the card again, with the new status
    }
    const j = r ? await r.json().catch(() => ({})) : {};
    fail(b, j.error || (window.HubUx ? window.HubUx.t('js.error') : 'Erro'));
  }

  function onClick(e) {
    if (e.target === host || e.target.closest('[data-hub-close]')) {
      close();
      return;
    }
    const b = e.target.closest('button[data-decide]');
    if (b) decide(b);
  }

  load();
})();
