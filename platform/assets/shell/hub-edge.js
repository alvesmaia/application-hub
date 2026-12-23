/* hub-edge.js - a collapsed sidebar opens while the mouse is on its edge (the hub's rail, hub-ux-rail.js, and the
 * apps' sidebar, hub-kit-sidebar.js):
 *
 *   edge      its left side and, unless `leftOnly`, its right one (the seam with the page, which glows around the mouse);
 *             an icon is never the edge: there the person wants the option's name.
 *   wait      crossing the seam on the way to an icon must not open it: only staying there does.
 *   closing   the mouse away from it, Esc or a resized window; what the person chose with the button is not touched. */
(function () {
  'use strict';
  if (window.HubEdge) return; // app pages may load it twice (the kit's and the hub's scripts)
  const DEPTH = 8; // px of the sidebar on each side that open it
  const BEYOND = 6; // px of the page next to the seam, easier to hit
  const LEFT_ONLY = 12; // px from the window's edge when there is no sidebar to point at
  const [OPEN_MS, CLOSE_MS, OUT_MS] = [150, 300, 800]; // OUT_MS: the mouse overshot the window's left edge
  const NOT_EDGE = 'a,button,summary,.nav-children,.rail-group-items,details.has-icon>.sidebar-nav';

  function makeGlow() {
    const glow = document.createElement('i'); // not a <div>: the collapsed sidebar hides text blocks (hub.css)
    glow.className = 'hub-edge-glow';
    glow.setAttribute('aria-hidden', 'true');
    return glow;
  }

  // Nothing (a modal, its backdrop) lies over the sidebar at that height.
  const uncovered = (side, box, y) => side.contains(document.elementFromPoint(Math.max(box.left, box.right - 2), y));

  /** o: side() → element or null; ready() → collapsed and allowed to open; leftOnly(); open(); close(). */
  function watch(o) {
    const glow = makeGlow();
    let peeking = false;
    let muted = false; // just collapsed with the button: the mouse must leave the edge before it opens again
    let opening = 0;
    let closing = 0;
    const cancelOpen = () => { clearTimeout(opening); opening = 0; glow.classList.remove('on'); };
    const cancelClose = () => { clearTimeout(closing); closing = 0; };

    function close() {
      cancelOpen(); cancelClose();
      if (!peeking) return;
      peeking = false;
      o.close();
    }
    function open() {
      cancelOpen();
      if (!o.ready()) return;
      peeking = true;
      o.open();
    }
    function away(ms) {
      cancelOpen();
      if (peeking && !closing) closing = setTimeout(close, ms);
    }

    function edgeAt(e, side, box) {
      if (e.clientY < box.top || e.clientY > box.bottom) return '';
      if (o.leftOnly()) return e.clientX <= LEFT_ONLY && e.target.closest('.workspace') ? 'left' : '';
      const left = e.clientX <= box.left + DEPTH;
      const right = e.clientX >= box.right - DEPTH && e.clientX <= box.right + BEYOND;
      if ((!left && !right) || !uncovered(side, box, e.clientY)) return '';
      return right ? 'right' : 'left';
    }
    function light(side, box, y) {
      if (glow.parentNode !== side) side.append(glow);
      glow.style.left = `${box.right}px`;
      glow.style.top = `${box.top}px`;
      glow.style.height = `${box.height}px`;
      glow.style.setProperty('--glow-y', `${y - box.top}px`);
    }

    function onMove(e) {
      if (e.pointerType !== 'mouse' || !(e.target instanceof Element)) return;
      if (!peeking && !o.ready()) { cancelOpen(); return; }
      const side = o.side();
      if (!side) { close(); return; }
      const box = side.getBoundingClientRect();
      if (peeking) {
        const near = e.clientX <= box.right + 14 && e.clientY >= box.top && e.clientY <= box.bottom;
        if (near || side.contains(e.target)) cancelClose(); else away(CLOSE_MS);
        return;
      }
      const at = edgeAt(e, side, box);
      if (!at) muted = false;
      if (!at || muted || e.buttons || e.target.closest(NOT_EDGE)) { cancelOpen(); return; }
      if (at === 'right') light(side, box, e.clientY);
      glow.classList.toggle('on', at === 'right');
      if (!opening) opening = setTimeout(open, OPEN_MS);
    }
    document.addEventListener('pointermove', onMove, { passive: true });
    document.documentElement.addEventListener('pointerleave', (e) => away(e.clientX <= 2 ? OUT_MS : CLOSE_MS));
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') close(); });
    window.addEventListener('resize', close);

    return {
      peeking: () => peeking,
      /** The person used the button (or Ctrl+B): it decides from here on. */
      drop() { cancelOpen(); cancelClose(); peeking = false; muted = true; },
    };
  }

  window.HubEdge = { watch };
})();
