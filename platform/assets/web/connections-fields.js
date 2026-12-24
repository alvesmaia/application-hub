/* connections-fields.js - checkbox lists of the Connections forms (loaded before connections.js): one line per
 * application or operation, in a box that scrolls; with many applications, a search above it.
 * `window.ConnFields({ t, esc, apps })` → { ops, bindings, anon }, each returning the field's HTML. */
(function () {
  'use strict';
  const SEARCH_FROM = 9; // applications: fewer than this fit the box almost whole
  const OPS = ['upload', 'download', 'list', 'delete', 'move', 'share_link'];

  window.ConnFields = function ({ t, esc, apps }) {
    const cell = (attrs, on, label) => `<td><label title="${esc(label)}"><input type="checkbox" ${attrs} aria-label="${esc(label)}" ${on ? 'checked' : ''}/></label></td>`;
    const row = (name, cells) => `<tr><th scope="row">${esc(name)}</th>${cells.join('')}</tr>`;
    const box = (heads, rows) => `<div class="conn-pick" tabindex="0"><table><thead><tr>${heads.map((h) => `<th scope="col">${esc(h)}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
    const search = () => (apps.length < SEARCH_FROM ? '' : `<input type="search" class="conn-pick-search" data-conn-search placeholder="${esc(t('app_search'))}" aria-label="${esc(t('app_search'))}"/>`);
    const field = (legend, body, attrs = '', hidden = false) => `<fieldset class="form-field conn-fieldset" ${attrs}><legend${hidden ? ' class="visually-hidden"' : ''}>${esc(legend)}</legend>${body}</fieldset>`;
    // the chosen ones first, then by name
    const sorted = (on) => [...apps].sort((a, b) => on(b) - on(a) || a.short.localeCompare(b.short));

    function ops(selected) {
      return field(t('ops'), box([t('op'), t('allow')], OPS.map((o) => row(t('op_' + o), [cell(`data-op value="${o}"`, selected.includes(o), t('op_' + o))]))));
    }
    /** `alone`: the window's title already says what the list is. */
    function bindings(value, alone) {
      const has = (app, env) => value.some((b) => b.app === app && b.env === env);
      const envs = [['producao', t('prod')], ['staging', t('staging')]];
      const rows = sorted((a) => value.some((b) => b.app === a.id))
        .map((a) => row(a.short, envs.map(([e, l]) => cell(`data-binding data-app="${esc(a.id)}" data-env="${e}"`, has(a.id, e), `${a.short} · ${l}`))));
      return field(t('bindings_title'), search() + box([t('app'), ...envs.map(([, l]) => l)], rows), '', alone);
    }
    function anon(value) {
      const on = (a) => (value || []).includes(a.id);
      const rows = sorted(on).map((a) => row(a.short, [cell(`data-anon-app value="${esc(a.id)}"`, on(a), a.short)]));
      return field(t('anon_apps'), `<p class="form-hint">${esc(t('anon_apps_hint'))}</p>${search()}${box([t('app'), t('allow')], rows)}`, 'data-wrap="anonymous_link_apps"');
    }
    return { ops, bindings, anon };
  };

  document.addEventListener('input', (e) => {
    if (!e.target.matches('[data-conn-search]')) return;
    const q = e.target.value.trim().toLowerCase();
    e.target.closest('fieldset').querySelectorAll('tbody tr').forEach((r) => { r.hidden = !r.cells[0].textContent.toLowerCase().includes(q); });
  });
  // Enter in the search must not save the form.
  document.addEventListener('keydown', (e) => { if (e.key === 'Enter' && e.target.matches('[data-conn-search]')) e.preventDefault(); });
})();
