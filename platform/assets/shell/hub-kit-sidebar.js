/* hub-kit-sidebar.js - the app sidebar's behaviors (part of hub-kit.js, loaded after hub-kit-menu-drag.js and
 * before hub-kit-mount.js, which calls P.sidebar.mount on every new fragment; markup: hub_sdk/templates/_nav.html,
 * look: hub.css):
 *
 *   collapse      data-hub-menu="collapse": icons only on the desktop, one choice for every app (localStorage,
 *                 applied on <html> before the fragment arrives); data-hub-menu-default="collapsed" = the app's
 *                 default until the person chooses.
 *   reveal        collapsed, it opens while the mouse is on its edge (hub-edge.js); data-hub-nav-reveal on the <aside>:
 *                 none = beside the page, as the hub's rail; "overlay" = over the page; "hidden" = no icons, only a line on
 *                 the window's edge, over the page; "click" = only with the button.
 *   sections      details[data-hub-nav-group]: the person's folding is kept per app and section; the one holding
 *                 the current page stays open.
 *   menus beside  a `popup` item, every item with subpages in the collapsed sidebar and a section with an icon
 *                 there: shown by hub.css on hover/focus, placed here with position:fixed (--pop-x/--pop-y), so the
 *                 sidebar keeps its own scroll and the menu never leaves the window. A click on their title folds
 *                 nothing.
 *   icon names    collapsed, an icon shows its option's name beside it on hover/keyboard focus.
 *   long labels   one that does not fit slides to its end and back only while the mouse is over it or, with
 *                 data-hub-nav-overflow="popup", shows its full name beside it on hover/keyboard focus ("wrap" is only CSS). */
(function () {
  'use strict';
  const P = window.__hubKitParts;
  if (!P) return;
  const NAV_KEY = 'hub-app-nav';
  const GROUPS_KEY = 'hub-app-nav-groups';
  const collapsed = () => document.documentElement.classList.contains('app-nav-collapsed');
  const desktop = () => matchMedia('(min-width:1024px)').matches;
  // Collapse button icon chosen in Settings › Appearance (<html data-hub-toggle-icon>); same paths as
  // TOGGLE_ICONS in hub/ux/look.py. hub.css turns it the same way whatever the shape.
  const TOGGLE_ICONS = {
    chevron: 'm9 6 6 6-6 6',
    arrow: 'M5 12h14M13 6l6 6-6 6',
    menu: 'M4 7h16M4 12h16M4 17h16',
    panel: 'M6 5h12a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2ZM10 5v14',
  };
  const toggleD = () => TOGGLE_ICONS[document.documentElement.getAttribute('data-hub-toggle-icon')] || TOGGLE_ICONS.chevron;

  function setNav(isCollapsed, persist) {
    const root = document.documentElement;
    // While switching, the menus beside the sidebar skip their closing grace (hub.css): else, for that grace,
    // every one of them would show at once.
    root.classList.add('app-nav-switching');
    requestAnimationFrame(() => requestAnimationFrame(() => root.classList.remove('app-nav-switching')));
    root.classList.toggle('app-nav-collapsed', isCollapsed);
    document.querySelectorAll('[data-hub-menu="collapse"]').forEach((b) => b.setAttribute('aria-expanded', String(!isCollapsed)));
    if (!persist) return;
    try { localStorage.setItem(NAV_KEY, isCollapsed ? 'collapsed' : 'expanded'); } catch (_) { /* no storage */ }
  }
  try { setNav(localStorage.getItem(NAV_KEY) === 'collapsed', false); } catch (_) { /* no storage */ }

  function addToggle(side) {
    if (side.querySelector('[data-hub-menu="collapse"]')) return;
    const label = P.t('js.app_nav_collapse', 'Recolher menu');
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'app-nav-toggle';
    b.setAttribute('data-hub-menu', 'collapse');
    const NS = 'http://www.w3.org/2000/svg';
    const svg = document.createElementNS(NS, 'svg'); svg.setAttribute('viewBox', '0 0 24 24'); svg.setAttribute('aria-hidden', 'true');
    const path = document.createElementNS(NS, 'path'); path.setAttribute('d', toggleD());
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

  // The label shown in full now: { item, title, tip, move }; its `title` hint is put away meanwhile (one name, not two).
  let shown = null;

  function hideLabel() {
    if (!shown) return;
    shown.item.classList.remove('nav-marquee');
    shown.item.title = shown.title;
    if (shown.tip) shown.tip.remove();
    if (shown.move) shown.move.replaceWith(...shown.move.childNodes);
    shown = null;
  }

  function tipOf(item, text) {
    const side = item.closest('.app-sidebar');
    const row = item.getBoundingClientRect();
    const above = !!popOf(item.parentElement); // its menu opens on the same spot
    const tip = document.createElement('i'); // not a <div>: the collapsed sidebar hides text blocks (hub.css)
    tip.className = above ? 'nav-tip above' : 'nav-tip';
    tip.setAttribute('aria-hidden', 'true'); // the item already carries the full name
    tip.textContent = text;
    tip.style.setProperty('--tip-x', `${Math.max(side.getBoundingClientRect().right, row.right) + 8}px`);
    tip.style.setProperty('--tip-y', `${above ? row.top - 10 : row.top + row.height / 2}px`);
    side.append(tip);
    return tip;
  }

  // To the end of the name, a wait, back to its start, a wait, again and again. `transform` on a layer of its own moves
  // the text already drawn: animating `text-indent` drew it again at every frame, and the letters flickered.
  function slide(label, over) {
    const move = document.createElement('span');
    move.className = 'nav-move';
    move.append(...label.childNodes);
    label.append(move);
    const [go, wait] = [over / 0.045, 4000]; // 45 px/s; 4 s to read each end
    const total = 2 * (go + wait);
    const at = (x, ms) => ({ transform: `translate3d(${x}px,0,0)`, offset: ms / total });
    move.animate([at(0, 0), at(-over, go), at(-over, go + wait), at(0, 2 * go + wait), at(0, total)],
      { duration: total, delay: 350, iterations: Infinity });
    return move;
  }

  function nameIcon(item, text) {
    if (popOf(item.parentElement)) return; // the menu beside it opens with the name
    shown = { item, title: item.title, tip: tipOf(item, text) };
    item.removeAttribute('title');
  }

  function showLabel(item, byKeyboard) {
    if (shown && shown.item === item) return;
    hideLabel();
    const label = item && item.querySelector(':scope>span:not(.nav-chevron)');
    if (!label) return;
    if (collapsed() && desktop() && label.clientWidth < 2) { nameIcon(item, label.textContent); return; }
    const over = label.scrollWidth - label.clientWidth;
    if (over < 2 || label.clientWidth < 2) return; // it fits
    const side = item.closest('.app-sidebar');
    const still = matchMedia('(prefers-reduced-motion:reduce)').matches;
    const popup = side.getAttribute('data-hub-nav-overflow') === 'popup' || still;
    if (byKeyboard && !popup) return; // the name slides only under the mouse
    if (popup && !desktop()) return; // the drawer fills the window: no room beside it, the `title` stays
    shown = { item, title: item.title, tip: popup ? tipOf(item, label.textContent) : null };
    item.removeAttribute('title');
    if (popup) return;
    shown.move = slide(label, over);
    item.classList.add('nav-marquee');
  }

  const itemAt = (el) => (el && el.closest ? el.closest('#workspace .app-sidebar .nav-item') : null);
  document.addEventListener('pointerover', (e) => { if (e.pointerType !== 'touch') showLabel(itemAt(e.target)); });
  document.documentElement.addEventListener('pointerleave', hideLabel); // left the window
  document.addEventListener('focusin', (e) => { const it = itemAt(e.target); if (it && it.matches(':focus-visible')) showLabel(it, true); });
  document.addEventListener('focusout', () => { if (shown && !shown.item.matches(':hover')) hideLabel(); });

  function mount(side) {
    // No choice of the person's yet: the app's default (e.g. an adapted app whose original opens as a rail).
    let saved = null;
    try { saved = localStorage.getItem(NAV_KEY); } catch (_) { /* no storage */ }
    if (!saved && !edge?.peeking()) setNav(side.getAttribute('data-hub-menu-default') === 'collapsed', false);
    side.querySelectorAll('.nav-item').forEach((it) => { if (!it.title) it.title = (it.textContent || '').trim(); });
    keepGroups(side);
    bindPops(side);
    addToggle(side);
    trackWidth(side);
    side.querySelectorAll('[data-hub-menu="collapse"] svg').forEach(oneChevron);
    // no hover tip on the round button (older SDKs set one); its name stays in the hidden text
    side.querySelectorAll('[data-hub-menu="collapse"][title]').forEach((b) => b.removeAttribute('title'));
  }

  // The round button shows one chevron (hub.css turns it); apps built with an older SDK sent a double one.
  function oneChevron(svg) {
    const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    path.setAttribute('d', toggleD());
    svg.replaceChildren(path);
  }

  // The round collapse button sits on the sidebar's right edge with position:fixed (hub.css): it follows the width.
  let widthWatch = null;
  function trackWidth(side) {
    const put = () => document.documentElement.style.setProperty('--app-side-w', `${side.getBoundingClientRect().width}px`);
    put();
    if (typeof ResizeObserver === 'undefined') return;
    if (widthWatch) widthWatch.disconnect();
    widthWatch = new ResizeObserver(put);
    widthWatch.observe(side);
  }

  const sideNow = () => document.querySelector('#workspace .app-sidebar');
  const reveal = () => sideNow()?.getAttribute('data-hub-nav-reveal') || 'edge';
  function peek(on) {
    document.documentElement.classList.toggle('app-nav-over', on && ['overlay', 'hidden'].includes(reveal()));
    hideLabel();
    setNav(!on, false);
  }
  const edge = window.HubEdge?.watch({
    side: sideNow,
    ready: () => collapsed() && desktop() && reveal() !== 'click',
    leftOnly: () => reveal() === 'hidden',
    open: () => peek(true),
    close: () => peek(false),
  });
  function toggle() {
    const pin = edge?.peeking() || collapsed(); // open by the mouse: the button keeps it open
    edge?.drop();
    document.documentElement.classList.remove('app-nav-over');
    hideLabel();
    setNav(!pin, true);
  }
  // Ctrl+B (outside text fields): the app's sidebar is the only one on an app page.
  document.addEventListener('keydown', (e) => {
    if (!(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey || (e.key || '').toLowerCase() !== 'b') return;
    const el = e.target;
    if (el && (el.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName))) return;
    if (!document.querySelector('#workspace .app-sidebar [data-hub-menu="collapse"]')) return;
    e.preventDefault();
    toggle();
  });

  P.sidebar = { mount, collapsed, toggle };
})();
