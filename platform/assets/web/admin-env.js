/* admin-env.js - Variables page (/admin/env), kept apart from admin.js for size (loaded right after it).
 *
 *   - side panel: a row click (or Enter) opens the variable already in edit mode; internal variables
 *     (injected by the platform or kept by the hub) and users without `gerenciar_variaveis` get it read-only;
 *     "Nova variável" opens it empty; deleting asks for confirmation (HubConfirm). Like the modals, a click
 *     outside never closes it, and Esc does not close it once the form has changed (what was typed would be lost);
 *   - one floating card for the application counter (apps × environments) and the description, on hover,
 *     keyboard focus or tap - the table panel would clip anything inside it.
 * Filters, sort and paging are the table's own (`data-hub-colfilter`, `data-hub-page-size`).
 * Texts are pt-BR (hub-i18n.js translates them); user data enters through esc()/textContent. */
(function () {
  'use strict';
  const table = document.getElementById('env-table');
  const drawer = document.querySelector('[data-env-drawer]');
  if (!table || !drawer) return;
  const A = window.HubAdmin;
  const back = document.querySelector('[data-env-backdrop]');
  const $ = (s, r = document) => r.querySelector(s);
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
  const meta = JSON.parse($('[data-admin-meta]').dataset.adminMeta);
  const apps = meta.apps || [];
  const appName = (id) => (apps.find((a) => a.id === id) || {}).name || id;
  const ENVS = [['staging', 'Staging'], ['producao', 'Produção']];
  const envLabel = (e) => (e === 'producao' ? 'Produção' : 'Staging');
  const KIND = { publica: 'Public', secreta: 'Secret', connection_string: 'Connection string' };
  const perms = ` ${document.body.dataset.hubPerms || '*'} `;
  const canEdit = perms.includes(' * ') || perms.includes(' gerenciar_variaveis ');
  let current = null;
  let opener = null;

  // ---- side panel ---------------------------------------------------------------------------------------
  function open(item, row) {
    current = item; opener = row || document.activeElement;
    table.querySelectorAll('tr[aria-current]').forEach((r) => r.removeAttribute('aria-current'));
    if (row) row.setAttribute('aria-current', 'true');
    drawer.hidden = false; back.hidden = false; document.body.classList.add('ops-drawer-open');
    if (item && (item.internal || !canEdit)) view(item); else edit(item);
  }
  function close() {
    drawer.hidden = true; back.hidden = true; document.body.classList.remove('ops-drawer-open');
    delete drawer.dataset.dirty;
    table.querySelectorAll('tr[aria-current]').forEach((r) => r.removeAttribute('aria-current'));
    if (opener && opener.focus) opener.focus();
    current = null;
  }
  function head(title, item) {
    $('[data-env-title]', drawer).textContent = title;
    const pill = (txt, cls) => `<span class="status-pill ${cls}">${esc(txt)}</span>`;
    const real = item && item.kind !== 'publica' ? pill(KIND[item.kind], 'ops-pill-muted') : '';
    $('[data-env-meta]', drawer).innerHTML = !item ? '' : item.internal ? pill('Internal', 'ops-pill-info') + real : pill(KIND[item.kind], 'ops-pill-muted');
  }
  function appsText(v) {
    if (v.platform) return 'Todas, em Produção e Staging';
    const by = groupByApp(v.bindings);
    return Object.keys(by).map((id) => `${esc(appName(id))} · ${by[id].map(envLabel).join(' · ')}`).join('<br>') || 'Nenhuma aplicação';
  }
  function valueText(v) {
    if (v.per_app) return 'O id de cada aplicação';
    return v.kind === 'publica' ? `<code translate="no">${esc(v.value)}</code>` : 'Oculto';
  }
  function view(v) {
    head(v.name, v);
    const fact = (k, val) => `<div><dt>${k}</dt><dd>${val}</dd></div>`;
    $('[data-env-body]', drawer).innerHTML = '<dl class="ops-facts">' +
      fact('Descrição', `<span translate="no">${esc(v.description || '-')}</span>`) + fact('Valor', valueText(v)) +
      fact('Dentro do container', `<code translate="no">${esc(v.inject_as || v.name)}</code>`) +
      (v.internal ? fact('Origem', v.platform ? 'Injetada pela plataforma' : 'Mantida pelo hub') : '') +
      fact('Aplicações', appsText(v)) + '</dl>';
    $('[data-env-foot]', drawer).innerHTML = '<button type="button" class="secondary-button" data-env-cancel="">Fechar</button>';
    $('[data-env-cancel]', drawer).focus();
  }
  function bindingsGrid(v) {
    const has = (a, e) => v.bindings.some((b) => b.app === a && b.env === e);
    const row = (a) => `<tr><th scope="row">${esc(a.name || a.short)}</th>${ENVS.map(([e, l]) => `<td><input type="checkbox" data-env-bind="" data-app="${esc(a.id)}" data-env="${e}" aria-label="${esc(a.name || a.short)} · ${l}"${has(a.id, e) ? ' checked' : ''}/></td>`).join('')}</tr>`;
    return '<fieldset class="form-field binding-grid"><legend>Vínculos (aplicação × ambiente)</legend><table class="binding-table"><thead><tr><th scope="col">Aplicação</th>' +
      ENVS.map(([, l]) => `<th scope="col">${l}</th>`).join('') + `</tr></thead><tbody>${apps.map(row).join('')}</tbody></table></fieldset>`;
  }
  function formHtml(v, isNew) {
    const secret = v.kind !== 'publica';
    const kinds = [['publica', 'Public'], ['secreta', 'Secret (valor mascarado)'], ['connection_string', 'Connection string (secret)']];
    return '<form class="env-drawer-form" novalidate="">' +
      `<div class="form-field"><label for="ev-name">Nome da variável</label><input id="ev-name" value="${esc(v.name)}" placeholder="MINHA_VARIAVEL" pattern="[A-Z][A-Z0-9_]*"${isNew ? '' : ' disabled'}/></div>` +
      `<div class="form-field"><label for="ev-desc">Descrição</label><textarea id="ev-desc" rows="3" maxlength="500" placeholder="Para que serve esta variável">${esc(v.description)}</textarea><span class="hint">Até 500 caracteres.</span></div>` +
      `<div class="form-field"><label for="ev-kind">Tipo</label><select id="ev-kind">${kinds.map(([k, l]) => `<option value="${k}"${k === v.kind ? ' selected' : ''}>${l}</option>`).join('')}</select></div>` +
      `<div class="form-field"><label for="ev-value">Valor</label><input id="ev-value" value="${secret ? '' : esc(v.value)}" placeholder="${!isNew && secret ? 'Deixe em branco para manter o valor atual' : 'Valor da variável'}"/></div>` +
      `<div class="form-field"><label for="ev-inject">Nome dentro do container (opcional)</label><input id="ev-inject" value="${esc(v.inject_as || '')}" placeholder="ex.: HUB_DB_URL" pattern="[A-Z][A-Z0-9_]*"/></div>` +
      bindingsGrid(v) + '<p class="modal-error" role="alert" hidden=""></p></form>';
  }
  function edit(item) {
    const isNew = !item;
    const v = item || { name: '', kind: 'publica', value: '', inject_as: '', bindings: [], description: '' };
    head(isNew ? 'Nova variável' : v.name, item);
    $('[data-env-body]', drawer).innerHTML = formHtml(v, isNew);
    $('[data-env-foot]', drawer).innerHTML =
      `<button type="button" class="primary-button" data-env-save="">${isNew ? 'Criar variável' : 'Salvar'}</button>` +
      '<button type="button" class="secondary-button" data-env-cancel="">Cancelar</button>' +
      (isNew ? '' : '<span class="spacer"></span><button type="button" class="secondary-button danger" data-env-delete="">Excluir</button>');
    $(isNew ? '#ev-name' : '#ev-desc', drawer).focus();
  }
  function formValues() {
    const val = (id) => $(id, drawer).value.trim();
    const bindings = [...drawer.querySelectorAll('[data-env-bind]:checked')].map((c) => ({ app: c.dataset.app, env: c.dataset.env }));
    return { name: val('#ev-name'), description: val('#ev-desc'), kind: val('#ev-kind'), value: val('#ev-value'), inject_as: val('#ev-inject') || null, bindings };
  }
  async function save(btn) {
    const v = formValues();
    const err = $('.modal-error', drawer);
    btn.disabled = true;
    try {
      if (current) await A.api('PUT', `/env/${encodeURIComponent(current.name)}`, v);
      else await A.api('POST', '/env', v);
      A.reloadWithToast(current ? 'Variável atualizada.' : 'Variável criada com sucesso.');
    } catch (e) { err.textContent = e.message; err.hidden = false; btn.disabled = false; }
  }
  async function remove() {
    const name = current.name;
    const ok = await window.HubConfirm(`Excluir a variável ${name}? As aplicações deixam de recebê-la na próxima implantação ou reinício. Não dá para desfazer.`,
      { title: 'Excluir variável', ok: 'Excluir', danger: true });
    if (!ok) return;
    try { await A.api('DELETE', `/env/${encodeURIComponent(name)}`); A.reloadWithToast('Variável excluída.'); }
    catch (e) { A.toast(e.message, 'error'); }
  }

  // ---- floating card: applications and description ------------------------------------------------------
  function groupByApp(bindings) {
    const by = {};
    bindings.forEach((b) => { (by[b.app] = by[b.app] || []).push(b.env); });
    return by;
  }
  const card = document.createElement('div');
  card.className = 'env-count-pop'; card.id = 'env-count-pop'; card.setAttribute('role', 'tooltip');
  document.body.append(card);
  function cardHtml(cell) {
    const item = JSON.parse(cell.closest('tr').dataset.item);
    if (cell.matches('.env-desc-cell')) return item.description ? `<p translate="no">${esc(item.description)}</p>` : '';
    const by = groupByApp(item.bindings);
    return `<ul>${Object.keys(by).map((id) => `<li><span>${esc(appName(id))}</span><small>${by[id].map(envLabel).join(' · ')}</small></li>`).join('')}</ul>`;
  }
  function showCard(cell) {
    const html = cardHtml(cell);
    if (!html) { hideCard(); return; }
    card.innerHTML = html; card.classList.add('show');
    const r = cell.getBoundingClientRect(), h = card.offsetHeight;
    const below = r.bottom + 6 + h <= window.innerHeight;
    card.style.left = `${Math.max(8, Math.min(r.left, window.innerWidth - card.offsetWidth - 8))}px`;
    card.style.top = `${below ? r.bottom + 6 : r.top - 6 - h}px`;
  }
  const hideCard = () => card.classList.remove('show');
  const cardCell = (el) => el.closest && el.closest('#env-table .env-apps-cell:has(.env-count), #env-table .env-desc-cell:not(.empty)');

  // ---- events --------------------------------------------------------------------------------------------
  table.addEventListener('mouseover', (e) => { const c = cardCell(e.target); if (c) showCard(c); else hideCard(); });
  table.addEventListener('mouseleave', hideCard);
  table.addEventListener('focusin', (e) => { if (e.target.matches('[data-env-count]')) showCard(e.target.closest('td')); });
  table.addEventListener('focusout', hideCard);
  window.addEventListener('scroll', hideCard, true);
  table.addEventListener('click', (e) => {
    if (e.target.closest('[data-env-count]')) { showCard(e.target.closest('td')); return; } // tap shows the list, no panel
    const row = e.target.closest('tr[data-env-row]');
    if (row) open(JSON.parse(row.dataset.item), row);
  });
  table.addEventListener('keydown', (e) => {
    const row = e.target.matches('tr[data-env-row]') && e.target;
    if (row && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); open(JSON.parse(row.dataset.item), row); }
  });
  document.addEventListener('click', (e) => {
    if (e.target.closest('[data-env-new]')) { open(null, e.target.closest('[data-env-new]')); return; }
    if (e.target.closest('[data-env-close], [data-env-cancel]')) { close(); return; }
    const s = e.target.closest('[data-env-save]');
    if (s) { save(s); return; }
    if (e.target.closest('[data-env-delete]')) remove();
  });
  drawer.addEventListener('input', () => { drawer.dataset.dirty = '1'; });
  drawer.addEventListener('change', () => { drawer.dataset.dirty = '1'; });
  document.addEventListener('keydown', (e) => {
    if (e.key !== 'Escape') return;
    hideCard();
    if (!drawer.hidden && !drawer.dataset.dirty && !document.querySelector('.hub-confirm')) close();
  });
})();
