/* hub-kit-sidebar.js - the app sidebar's behaviors (part of hub-kit.js, loaded after hub-kit-menu-drag.js and
 * before hub-kit-mount.js, which calls P.sidebar.mount on every new fragment; markup: hub_sdk/templates/_nav.html,
 * look: hub.css):
 *
 *   collapse      data-hub-menu="collapse": icons only on the desktop, one choice for every app (localStorage,
 *                 applied on <html> before the fragment arrives); data-hub-menu-default="collapsed" = the app's
 *                 default until the person chooses.
 *   sections      details[data-hub-nav-group]: the person's folding is kept per app and section; the one holding
 *                 the current page stays open.
 *   menus beside  a `popup` item, every item with subpages in the collapsed sidebar and a section with an icon
 *                 there: shown by hub.css on hover/focus, placed here with position:fixed (--pop-x/--pop-y), so the
 *                 sidebar keeps its own scroll and the menu never leaves the window. A click on their title folds
 *                 nothing. */
(function () {
  'use strict';
  const P = window.__hubKitParts;
  if (!P) return;
  const NAV_KEY = 'hub-app-nav';
  const GROUPS_KEY = 'hub-app-nav-groups';
  const collapsed = () => document.documentElement.classList.contains('app-nav-collapsed');
  const desktop = () => matchMedia('(min-width:1024px)').matches;

  function setNav(isCollapsed, persist) {
    document.documentElement.classList.toggle('app-nav-collapsed', isCollapsed);
    document.querySelectorAll('[data-hub-menu="collapse"]').forEach((b) => b.setAttribute('aria-expanded', String(!isCollapsed)));
    if (!persist) return;
    try { localStorage.setItem(NAV_KEY, isCollapsed ? 'collapsed' : 'expanded'); } catch (_) { /* no storage */ }
  }
  try { setNav(localStorage.getItem(NAV_KEY) === 'collapsed', false); } catch (_) { /* no storage */ }

  function addToggle(side) {
    if (side.querySelector('[data-hub-menu="collapse"]')) return;
    const label = P.t('js.app_nav_collapse', 'Recolher menu');
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'app-nav-toggle'; b.title = label;
    b.setAttribute('data-hub-menu', 'collapse');
    const NS = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(NS, 'svg'); svg.setAttribute('viewBox', '0 0 24 24'); svg.setAttribute('aria-hidden', 'true');
    const path = document.createElementNS(NS, 'path'); path.setAttribute('d', 'm11 17-5-5 5-5M18 17l-5-5 5-5');
    svg.append(path);
    const span = document.createElement('span'); span.textContent = label;
    b.append(svg, span);
    const bottom = side.querySelector('.sidebar-bottom');
    if (bottom) bottom.prepend(b); else side.append(b);
  }

  function keepGroups(side) {
    let closed = {};
    try { closed = JSON.parse(localStorage.getItem(GROUPS_KEY) || '{}') || {}; } catch (_) { /* no storage */ }
    side.querySelectorAll('details[data-hub-nav-group]').forEach((d) => {
      const k = d.getAttribute('data-hub-nav-group');
      if (k in closed && !d.querySelector('.nav-item.active')) d.open = !closed[k];
      d.addEventListener('toggle', () => {
        if (collapsed() && desktop()) return; // the rail shows every section; its folding is not a choice
        closed[k] = !d.open;
        try { localStorage.setItem(GROUPS_KEY, JSON.stringify(closed)); } catch (_) { /* no storage */ }
      });
    });
  }

  // The element shown beside a trigger, when it is one now (null: an inline list).
  function popOf(d) {
    if (!desktop()) return null;
    if (collapsed() && d.closest('.has-icon') && d.matches('.nav-tree')) return null; // listed inside the section's menu
    if (d.matches('.nav-popup') || (collapsed() && d.matches('.nav-tree'))) return d.querySelector(':scope>.nav-children');
    if (collapsed() && d.matches('.sidebar-group.has-icon')) return d.querySelector(':scope>.sidebar-nav');
    return null;
  }

  // Beside the sidebar, level with the trigger, inside the window; `--nav-max` caps it at that many items.
  function place(d) {
    const pop = popOf(d);
    if (!pop) return;
    const side = d.closest('.app-sidebar').getBoundingClientRect();
    const head = d.querySelector(':scope>summary').getBoundingClientRect();
    const x = side.right + 8;
    d.style.setProperty('--pop-x', x + 'px');
    d.style.setProperty('--pop-bridge', Math.max(0, x - head.right + 2) + 'px');
    pop.style.maxHeight = '';
    d.style.setProperty('--pop-y', '8px'); // measured at the top: the whole window is its room
    const max = parseInt(getComputedStyle(pop).getPropertyValue('--nav-max'), 10);
    const items = pop.querySelectorAll('a.nav-item');
    if (max > 0 && items.length > max) {
      const last = items[max - 1];
      pop.style.maxHeight = Math.min(last.offsetTop + last.offsetHeight + 6, innerHeight - 16) + 'px';
    }
    // as low as the trigger, raised just enough to fit; the CSS caps a taller menu at the window (it scrolls)
    const h = Math.min(pop.offsetHeight, innerHeight - 16);
    d.style.setProperty('--pop-y', Math.max(8, Math.min(head.top - 6, innerHeight - 8 - h)) + 'px');
  }

  function bindPops(side) {
    side.querySelectorAll('details.nav-tree, details.sidebar-group.has-icon').forEach((d) => {
      d.addEventListener('pointerenter', () => place(d));
      d.addEventListener('focusin', () => place(d));
      d.querySelector(':scope>summary').addEventListener('click', (e) => { if (popOf(d)) e.preventDefault(); });
    });
  }

  function mount(side) {
    // No choice of the person's yet: the app's default (e.g. an adapted app whose original opens as a rail).
    let saved = null;
    try { saved = localStorage.getItem(NAV_KEY); } catch (_) { /* no storage */ }
    if (!saved) setNav(side.getAttribute('data-hub-menu-default') === 'collapsed', false);
    side.querySelectorAll('.nav-item').forEach((it) => { if (!it.title) it.title = (it.textContent || '').trim(); });
    keepGroups(side);
    bindPops(side);
    addToggle(side);
  }

  P.sidebar = { mount, collapsed, toggle: () => setNav(!collapsed(), true) };
})();
