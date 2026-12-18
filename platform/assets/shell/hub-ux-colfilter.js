/* hub-ux-colfilter.js - kept apart from hub-ux.js for size; loaded right after the hub-ux part
 * files on the same pages.
 *
 * ---- Column filters, spreadsheet style (`data-hub-colfilter`; guide in docs/DESIGN-TOKENS.md) ----
 * <table data-hub-colfilter data-hub-colfilter-empty="Text">; each <th data-hub-col="key"
 * data-hub-col-label="Label" [data-hub-col-type="list|date"] [data-hub-col-options='[["v","Label"],…]']>
 * becomes a button (label, sort arrow, count of kept values, funnel) that opens one floating
 * menu (on a phone, a sheet from the bottom up): sort A→Z / Z→A, the column's values with search
 * and "Select all" (or a date range) and "Clear filter". Every change applies at once (Excel:
 * everything ticked = no filter). A cell's value comes from `data-hub-value` (dates in ms), from
 * `data-hub-values="a|b"` (+ `data-hub-labels="A|B"`; the row passes when any value is kept) or
 * from the text. State in the URL (`f.<key>=a,b`, `f.<key>=from..to`, `sort=<key>:asc|desc`) -
 * shareable. "Clear filters" (filters + sort, back to the original order) sits right above the
 * table, aligned right - inside the table's `.table-toolbar` when it has one. */
(function () {
  'use strict';
  if (typeof document === 'undefined') return;
  const body = document.body;
  if (!body) return;
  let T = {};
  try { T = JSON.parse(body.dataset.hubI18n || '{}'); } catch (_) { T = {}; }
  const t = (k, d) => T[k] || d;
  const L = {
    filter: t('js.cf_filter', 'Filtrar'), asc: t('js.cf_asc', 'Ordenar A → Z'), desc: t('js.cf_desc', 'Ordenar Z → A'),
    search: t('js.cf_search', 'Buscar valores'), all: t('js.cf_all', 'Selecionar todos'), clear: t('js.cf_clear', 'Limpar filtro'),
    from: t('js.cf_from', 'De'), to: t('js.cf_to', 'Até'), reset: t('js.cf_reset', 'Limpar filtros'), filters: t('js.cf_filters', 'Filtros'),
    empty: t('js.cf_empty', 'Nenhum resultado com estes filtros.'), close: t('js.cf_close', 'Fechar'),
  };
  const FUNNEL = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5h16l-6 7.5V19l-4 1.5v-8Z"/></svg>';
  const RESET = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 12a9 9 0 1 0 3-6.7"/><path d="M3 4v5h5"/></svg>';
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
  const button = (cls, text) => { const b = el('button', cls, text); b.type = 'button'; return b; };
  const dayMs = (s, end) => { if (!s) return null; const d = new Date(s + 'T00:00:00'); return d.getTime() + (end ? 86399999 : 0); };
  const cellText = (td) => (td ? td.textContent.trim().replace(/\s+/g, ' ') : '');
  // [[value, label], …] of one cell: data-hub-values (+ labels) > data-hub-value > text
  function cellOpts(td) {
    if (!td) return [];
    if (td.dataset.hubValues != null) {
      const labels = (td.dataset.hubLabels || '').split('|');
      return td.dataset.hubValues.split('|').map((v, j) => [v, labels[j] || v]).filter(([v]) => v !== '');
    }
    const v = td.dataset.hubValue != null ? td.dataset.hubValue : td.textContent.trim();
    return v === '' ? [] : [[v, cellText(td)]];
  }
  function readState(cols) {
    const state = { f: {}, sort: null };
    const url = new URL(location.href);
    for (const c of cols) {
      const v = url.searchParams.get('f.' + c.key);
      if (v != null) state.f[c.key] = c.type === 'date' ? v : v.split(',').filter(Boolean);
    }
    const sp = (url.searchParams.get('sort') || '').split(':');
    if (cols.some((c) => c.key === sp[0])) state.sort = { key: sp[0], dir: sp[1] === 'desc' ? 'desc' : 'asc' };
    return state;
  }
  function writeState(state) {
    const u = new URL(location.href);
    [...u.searchParams.keys()].filter((k) => k.startsWith('f.') || k === 'sort').forEach((k) => u.searchParams.delete(k));
    for (const [k, v] of Object.entries(state.f)) u.searchParams.set('f.' + k, Array.isArray(v) ? v.join(',') : v);
    if (state.sort) u.searchParams.set('sort', state.sort.key + ':' + state.sort.dir);
    history.replaceState(history.state, '', u.pathname + u.search + u.hash);
  }
  function passes(c, f, td) {
    if (c.type !== 'date') return cellOpts(td).some(([v]) => f.includes(v));
    const [a, b] = String(f).split('..');
    const n = Number(td ? td.dataset.hubValue : NaN); const lo = dayMs(a, false); const hi = dayMs(b, true);
    return (lo == null || n >= lo) && (hi == null || n <= hi);
  }
  function headButton(c) {
    const b = button('hub-cf-btn');
    b.setAttribute('aria-label', c.label + ': ' + L.filter.toLowerCase());
    b.setAttribute('aria-haspopup', 'dialog');
    b.setAttribute('aria-expanded', 'false');
    b.setAttribute('data-hub-cf-col', c.key);
    const lab = el('span', 'hub-cf-label');
    while (c.th.firstChild) lab.append(c.th.firstChild);
    const count = el('span', 'hub-cf-count'); count.hidden = true;
    b.append(lab, el('span', 'hub-cf-sort-mark'), count);
    b.insertAdjacentHTML('beforeend', FUNNEL);
    c.th.append(b);
    return b;
  }
  // The popover lives on <body> (never clipped by the table): below the button, or above when it fits better.
  function place(pop, btn) {
    const r = btn.getBoundingClientRect();
    const vw = document.documentElement.clientWidth; const vh = window.innerHeight;
    const w = pop.offsetWidth; const h = pop.offsetHeight;
    const up = r.bottom + 4 + h > vh && r.top - 4 - h > 0;
    pop.style.top = Math.round((up ? r.top - 4 - h : r.bottom + 4) + window.scrollY) + 'px';
    pop.style.left = Math.round(Math.max(8, Math.min(r.left, vw - w - 8)) + window.scrollX) + 'px';
  }

  function setup(table) {
    if (table.dataset.hubCfReady) return; // an app fragment can be mounted again
    table.dataset.hubCfReady = '1';
    const heads = [...table.querySelectorAll('thead th')];
    const cols = heads.map((th, i) => ({ th, i, key: th.dataset.hubCol, label: th.dataset.hubColLabel || th.textContent.trim(), type: th.dataset.hubColType || 'list' })).filter((c) => c.key);
    if (!cols.length || !table.tBodies[0]) return;
    const tbody = table.tBodies[0];
    const rows = [...tbody.rows]; // original order: "Clear filters" goes back to it
    const state = readState(cols);
    const { mobileBtn, reset, emptyRow } = chrome(table);

    function options(c) {
      try { if (c.th.dataset.hubColOptions) return JSON.parse(c.th.dataset.hubColOptions); } catch (_) { /* rows below */ }
      const m = new Map();
      for (const r of rows) for (const [v, l] of cellOpts(r.cells[c.i])) if (!m.has(v)) m.set(v, l);
      return [...m].sort((p, q) => p[1].localeCompare(q[1]));
    }
    function sortKey(r, c) {
      const td = r.cells[c.i]; const v = td && td.dataset.hubValue != null ? td.dataset.hubValue : '';
      const n = Number(v);
      if (v !== '' && !isNaN(n)) return n;
      return (td && td.dataset.hubValues != null ? cellOpts(td).map((o) => o[1]).join(', ') : cellText(td)).toLowerCase();
    }
    function order() {
      if (!state.sort) return rows;
      const c = cols.find((x) => x.key === state.sort.key); const s = state.sort.dir === 'desc' ? -1 : 1;
      return [...rows].sort((a, b) => { const x = sortKey(a, c), y = sortKey(b, c); return s * (x < y ? -1 : x > y ? 1 : 0); });
    }
    function paintHead(c) {
      const f = state.f[c.key]; const sorted = state.sort && state.sort.key === c.key;
      c.btn.classList.toggle('on', !!f);
      c.th.setAttribute('aria-sort', sorted ? (state.sort.dir === 'asc' ? 'ascending' : 'descending') : 'none');
      c.btn.querySelector('.hub-cf-sort-mark').textContent = sorted ? (state.sort.dir === 'asc' ? '↑' : '↓') : '';
      const count = c.btn.querySelector('.hub-cf-count');
      count.hidden = !Array.isArray(f);
      count.textContent = Array.isArray(f) ? String(f.length) : '';
    }
    function apply() {
      let shown = 0;
      for (const r of rows) {
        const ok = cols.every((c) => !state.f[c.key] || passes(c, state.f[c.key], r.cells[c.i]));
        r.hidden = !ok; r.toggleAttribute('data-hub-colfiltered', !ok); if (ok) shown++;
      }
      order().forEach((r) => tbody.appendChild(r));
      emptyRow.hidden = shown > 0 || rows.length === 0;
      if (window.HubKit && table.hasAttribute('data-hub-page-size')) window.HubKit.paginate(table, 1); // data-hub-table
      cols.forEach(paintHead);
      reset.disabled = !Object.keys(state.f).length && !state.sort;
      mobileBtn.classList.toggle('on', Object.keys(state.f).length > 0);
    }
    function commit() { writeState(state); apply(); }
    function setFilter(c, v) { if (v == null) delete state.f[c.key]; else state.f[c.key] = v; commit(); }

    let open = null;
    function close(focus) {
      if (!open) return;
      const { pop, back, btn } = open;
      pop.remove(); if (back) back.remove();
      btn.setAttribute('aria-expanded', 'false');
      open = null;
      if (focus) btn.focus();
    }
    function sheetHead(pop, title) {
      const head = el('div', 'hub-cf-head');
      head.append(el('strong', null, title));
      const x = button('hub-cf-close', '✕'); x.setAttribute('aria-label', L.close);
      x.addEventListener('click', () => close(true));
      head.append(x);
      pop.append(head);
    }
    function sortButtons(pop, c) {
      for (const [dir, lab] of [['asc', L.asc], ['desc', L.desc]]) {
        const on = state.sort && state.sort.key === c.key && state.sort.dir === dir;
        const b = button('hub-cf-sort' + (on ? ' active' : ''), lab);
        b.addEventListener('click', () => { state.sort = { key: c.key, dir }; commit(); close(true); });
        pop.append(b);
      }
    }
    function dateRange(pop, c, sync) {
      const [a, b] = String(state.f[c.key] || '').split('..');
      const wrap = el('div', 'hub-cf-dates');
      const mk = (lab, v) => { const l = el('label', 'hub-cf-date'); const i = el('input'); i.type = 'date'; i.value = v || ''; l.append(el('span', null, lab), i); wrap.append(l); return i; };
      const ia = mk(L.from, a); const ib = mk(L.to, b);
      wrap.addEventListener('change', () => { setFilter(c, ia.value || ib.value ? ia.value + '..' + ib.value : null); sync(); });
      pop.append(wrap);
      return () => { ia.value = ''; ib.value = ''; };
    }
    function valueList(pop, c, sync) {
      const opts = options(c); const cur = state.f[c.key];
      const list = el('div', 'hub-cf-list');
      const allL = el('label', 'hub-cf-opt hub-cf-all'); const allC = el('input'); allC.type = 'checkbox';
      allL.append(allC, el('span', null, L.all));
      if (opts.length > 8) pop.append(searchBox(list));
      const boxes = opts.map(([v, l]) => {
        const lb = el('label', 'hub-cf-opt'); const cb = el('input'); cb.type = 'checkbox'; cb.value = v;
        cb.checked = !cur || cur.includes(v);
        lb.append(cb, el('span', null, l)); list.append(lb);
        return cb;
      });
      const tri = () => { const n = boxes.filter((b) => b.checked).length; allC.checked = n === boxes.length; allC.indeterminate = n > 0 && n < boxes.length; };
      const changed = () => { const kept = boxes.filter((b) => b.checked).map((b) => b.value); setFilter(c, kept.length === boxes.length ? null : kept); tri(); sync(); };
      list.addEventListener('change', changed);
      allC.addEventListener('change', () => { boxes.forEach((b) => { if (!b.closest('label').hidden) b.checked = allC.checked; }); changed(); });
      tri();
      pop.append(allL, list);
      return () => { boxes.forEach((b) => { b.checked = true; }); tri(); };
    }
    function searchBox(list) {
      const s = el('input', 'hub-cf-search'); s.type = 'search'; s.placeholder = L.search; s.setAttribute('aria-label', L.search);
      s.addEventListener('input', () => { const q = s.value.toLowerCase(); list.querySelectorAll('label').forEach((lb) => { lb.hidden = !lb.textContent.toLowerCase().includes(q); }); });
      return s;
    }
    function clearButton(pop, c, reload) {
      const clr = button('hub-cf-clear', L.clear);
      clr.addEventListener('click', () => { setFilter(c, null); reload(); sync(); });
      const sync = () => { clr.disabled = !state.f[c.key]; };
      return { clr, sync };
    }
    function openPop(pop, btn, sheet) {
      let back = null;
      if (sheet) { back = el('div', 'hub-cf-backdrop'); back.addEventListener('click', () => close(true)); document.body.append(back); }
      document.body.append(pop);
      if (!sheet) place(pop, btn);
      btn.setAttribute('aria-expanded', 'true');
      open = { pop, back, btn };
      const first = pop.querySelector('input,button.hub-cf-sort,button.hub-cf-colpick');
      if (first) first.focus({ preventScroll: true });
    }
    function panel(c, btn) {
      close(false);
      const sheet = window.matchMedia('(max-width: 767px)').matches;
      const pop = el('div', 'hub-cf-pop' + (sheet ? ' hub-cf-sheet' : ''));
      pop.setAttribute('role', 'dialog');
      pop.setAttribute('aria-label', c.label);
      pop.setAttribute('data-hub-cf-pop', c.key);
      if (sheet) sheetHead(pop, c.label);
      sortButtons(pop, c);
      let reload = () => {};
      const { clr, sync } = clearButton(pop, c, () => reload());
      reload = (c.type === 'date' ? dateRange : valueList)(pop, c, sync);
      sync();
      pop.append(clr);
      openPop(pop, btn, sheet);
    }
    mobileBtn.addEventListener('click', () => {
      close(false);
      const pop = el('div', 'hub-cf-pop hub-cf-sheet');
      pop.setAttribute('role', 'dialog'); pop.setAttribute('aria-label', L.filters);
      sheetHead(pop, L.filters);
      for (const c of cols) {
        const b = button('hub-cf-colpick' + (state.f[c.key] ? ' on' : ''), c.label);
        b.addEventListener('click', () => panel(c, mobileBtn));
        pop.append(b);
      }
      openPop(pop, mobileBtn, true);
    });
    reset.addEventListener('click', () => { close(false); state.f = {}; state.sort = null; commit(); });
    for (const c of cols) {
      c.btn = headButton(c);
      c.btn.addEventListener('click', () => { if (open && open.btn === c.btn) close(true); else panel(c, c.btn); });
    }
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && open) close(true); });
    document.addEventListener('click', (e) => { if (open && !open.back && !open.pop.contains(e.target) && !open.btn.contains(e.target)) close(false); });
    window.addEventListener('scroll', (e) => { if (open && !open.back && !open.pop.contains(e.target)) close(false); }, true);
    apply();
  }
  // ---- Tables without sideways scroll (>=768px; cells cut with "…" in hub.css) ----
  // An auto-layout table gets proportional column widths once: natural width of each header clamped to
  // 48-360px (64px when the column holds a row menu), as %, then a fixed layout at 100%. A column of
  // action buttons keeps its natural width in px (a button is never cut). A table with a fixed layout of
  // its own is refitted only if it still overflows. A cut cell gets its full text as a tooltip right away
  // (and on hover, for rows added later). Runs once per page (this file is loaded twice on app pages).
  const TABLES = ':is(.data-table,.app2-table,.app3-table)';
  const overflows = (t) => t.offsetWidth > t.parentElement.clientWidth + 1;
  const skipFit = (t) => t.closest('.dev-doc') || !t.getClientRects().length || (getComputedStyle(t).tableLayout === 'fixed' && !overflows(t));
  const ACTS = '.ops-actions,.row-actions,.acct-actions,.ops-ct-actions,.col-act';
  const hintCut = (c) => { if (!c.title && c.scrollWidth > c.clientWidth + 1) c.title = c.textContent.trim().replace(/\s+/g, ' '); };
  function fitTable(t) {
    const heads = [...(t.tHead?.rows[0]?.cells || [])];
    if (!heads.length || heads.some((h) => h.colSpan > 1)) return;
    const cell = (i, sel) => t.querySelector(`tbody td:nth-child(${i + 1}):is(${sel}), tbody td:nth-child(${i + 1}) :is(${sel})`)?.closest('td');
    const acts = heads.map((_, i) => cell(i, ACTS)?.offsetWidth || 0);
    const nat = heads.map((h, i) => (acts[i] ? 0 : Math.min(Math.max(h.offsetWidth, cell(i, 'details,[popover]') ? 64 : 48), 360)));
    const sum = nat.reduce((a, b) => a + b, 0) || 1;
    t.dataset.hubFit = '1';
    heads.forEach((h, i) => { h.style.width = acts[i] ? `${acts[i]}px` : `${(nat[i] / sum) * 100}%`; });
    t.style.tableLayout = 'fixed';
    t.style.width = '100%';
    t.querySelectorAll('th, td').forEach(hintCut);
  }
  function fitTables() {
    if (innerWidth < 768) return;
    document.querySelectorAll(`${TABLES}:not([data-hub-fit])`).forEach((t) => { if (!skipFit(t)) fitTable(t); });
  }
  function tableFit() {
    let queued = false;
    const queue = () => { if (!queued) { queued = true; requestAnimationFrame(() => { queued = false; fitTables(); }); } };
    new MutationObserver(queue).observe(body, { childList: true, subtree: true }); // page swaps, app fragments
    window.addEventListener('resize', queue);
    queue();
    document.addEventListener('pointerover', (e) => {
      const c = e.target instanceof Element ? e.target.closest(`${TABLES} :is(td,th)`) : null;
      if (c && !c.title && c.scrollWidth > c.clientWidth) c.title = c.textContent.trim().replace(/\s+/g, ' ');
    });
  }
  // Around the table: "Filters" (phone) and "Clear filters" in a bar right above it (its .table-toolbar
  // when it has one), and the empty line right after it.
  function chrome(table) {
    const mobileBtn = button('secondary-button hub-cf-mobile');
    mobileBtn.innerHTML = FUNNEL;
    mobileBtn.append(' ' + L.filters);
    mobileBtn.setAttribute('aria-haspopup', 'dialog');
    mobileBtn.setAttribute('aria-expanded', 'false');
    const reset = button('secondary-button hub-cf-reset');
    reset.innerHTML = RESET;
    reset.append(L.reset);
    reset.setAttribute('data-hub-cf-reset', '');
    const prev = table.previousElementSibling;
    const bar = prev && prev.classList.contains('table-toolbar') ? prev : el('div', 'hub-cf-top');
    if (bar !== prev) table.parentNode.insertBefore(bar, table);
    bar.classList.add('hub-cf-bar');
    bar.append(mobileBtn, reset);
    const emptyRow = el('div', 'hub-cf-empty', table.dataset.hubColfilterEmpty || L.empty);
    emptyRow.hidden = true;
    table.parentNode.insertBefore(emptyRow, table.nextSibling);
    return { mobileBtn, reset, emptyRow };
  }
  document.querySelectorAll('table[data-hub-colfilter]').forEach(setup);
  if (!window.HubColFilter) tableFit();
  window.HubColFilter = Object.freeze({ setup }); // app fragments arrive later: HubKit.mount calls it
})();
