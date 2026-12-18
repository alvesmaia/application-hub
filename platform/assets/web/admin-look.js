/* admin-look.js - Settings › Appearance (/admin?tab=appearance): live preview, the "Código" box (one
 * `key: value` per line, two-way with the fields) and the brand files picked in the form. admin.js saves:
 * it adds `HubLook.fields()` to the settings PUT and then calls `HubLook.save(api)` (uploads/resets).
 * Only this page loads it. The server checks everything again (hub/admin/appearance.py). */
(function () {
  'use strict';
  const box = document.querySelector('[data-appearance]');
  const form = box && box.closest('form');
  if (!form) return;
  const $ = (s) => form.querySelector(s);

  // Same paths as TOGGLE_ICONS in hub/ux/look.py.
  const ICONS = {
    chevron: 'm9 6 6 6-6 6',
    arrow: 'M5 12h14M13 6l6 6-6 6',
    menu: 'M4 7h16M4 12h16M4 17h16',
    panel: 'M6 5h12a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2ZM10 5v14',
  };
  const FILES = {
    logo: [200 * 1024, /\.(svg|png)$/i, 'Use um SVG ou PNG de até 200 KB.'],
    favicon: [100 * 1024, /\.(svg|png|ico)$/i, 'Use um SVG, PNG ou ICO de até 100 KB.'],
    font: [1024 * 1024, /\.(woff2?|ttf|otf)$/i, 'Use um arquivo WOFF2, WOFF, TTF ou OTF de até 1 MB.'],
  };
  // "Código" keys -> [field id, type]
  const CODE = [['header', 'chrome_color', 'color'], ['brand', 'brand_color', 'color'], ['sidebar', 'sidebar_color', 'color'],
    ['selected', 'sidebar_accent', 'color'], ['toggle', 'toggle_color', 'color'], ['toggle-icon', 'toggle_icon', 'icon'],
    ['font', 'brand_font', 'font']];
  const FAMILY = /^[A-Za-z0-9 _-]{1,40}$/;
  const picked = {}; // kind -> File (to upload) | null (to reset)

  const inkOn = (hex) => {
    const lin = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
      .map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2] > 0.21 ? '#14213d' : '#ffffff';
  };
  const color = (id) => ($('#' + id + '_on').checked ? $('#' + id).value.toLowerCase() : '');
  const families = (v) => v.split(',').map((p) => p.trim().replace(/^["']|["']$/g, '').trim());
  const fontOk = (v) => !v.trim() || (families(v).length <= 6 && families(v).every((f) => FAMILY.test(f)));

  // ---- values sent with the settings PUT ---------------------------------------------------------
  function fields() {
    const sub = $('#brand_subtitle').value.trim();
    return {
      brand_subtitle: sub === box.dataset.defaultSubtitle ? null : sub,
      chrome_color: color('chrome_color'), sidebar_color: color('sidebar_color'),
      sidebar_accent: color('sidebar_accent'), toggle_color: color('toggle_color'),
      toggle_icon: $('#toggle_icon').value, font: $('#brand_font').value.trim(),
    };
  }
  const base64 = (file) => new Promise((ok, fail) => {
    const r = new FileReader();
    r.onload = () => ok(String(r.result).split(',')[1] || '');
    r.onerror = fail;
    r.readAsDataURL(file);
  });
  async function save(api) {
    for (const [kind, file] of Object.entries(picked)) {
      if (file) await api('PUT', `/brand/${kind}`, { data: await base64(file) });
      else await api('DELETE', `/brand/${kind}`);
    }
  }
  window.HubLook = { fields, save };

  // ---- brand files ----------------------------------------------------------------------------
  const urls = {};
  function note(input, text) {
    const field = input.closest('.form-field');
    let n = field.nextElementSibling && field.nextElementSibling.matches('.ap-note') ? field.nextElementSibling : null;
    if (!text) { if (n) n.remove(); return; }
    if (!n) { n = document.createElement('small'); n.className = 'ap-note'; n.setAttribute('role', 'alert'); field.after(n); }
    n.textContent = text;
  }
  function pick(input) {
    const kind = input.dataset.lookFile, f = input.files && input.files[0];
    if (!f) return;
    const [max, ext, msg] = FILES[kind];
    if (f.size > max || !ext.test(f.name)) { note(input, msg); input.value = ''; input.dispatchEvent(new Event('change')); return; }
    note(input, '');
    picked[kind] = f;
    if (urls[kind]) URL.revokeObjectURL(urls[kind]);
    urls[kind] = URL.createObjectURL(f);
  }
  // No isTrusted guard: our own re-dispatched `change` (reset, refused file) finds no file and only redraws.
  form.querySelectorAll('[data-look-file]').forEach((input) => input.addEventListener('change', () => { pick(input); preview(); }));
  form.querySelectorAll('[data-look-reset]').forEach((b) => b.addEventListener('click', () => {
    const kind = b.dataset.lookReset, input = form.querySelector(`[data-look-file="${kind}"]`);
    picked[kind] = null;
    input.value = '';
    input.dispatchEvent(new Event('change'));
    note(input, '');
    preview();
  }));
  // URL shown for a kind: the file just picked, the default after "Padrão", else the saved one.
  const shown = (kind, saved, dflt) => (picked[kind] ? urls[kind] : picked[kind] === null ? dflt : saved || dflt);

  // ---- live preview -----------------------------------------------------------------------------
  const pv = box.querySelector('.ap-preview');
  const css = (k, v) => (v ? pv.style.setProperty(k, v) : pv.style.removeProperty(k));
  function previewHeader(v) {
    const head = box.querySelector('[data-look-preview]');
    css('--pv-chrome', v.chrome_color); css('--pv-chrome-ink', v.chrome_color && inkOn(v.chrome_color));
    head.querySelector('img').src = shown('logo', box.dataset.logo, '/assets/logo.svg');
    head.querySelector('strong').textContent = $('#platform_name').value.trim() || box.dataset.defaultName;
    head.querySelector('small').textContent = $('#brand_subtitle').value.trim();
    box.querySelector('[data-look-thumb="logo"]').src = head.querySelector('img').src;
    box.querySelector('[data-look-thumb="favicon"]').src = shown('favicon', box.dataset.favicon, '/assets/logo.svg');
  }
  function previewSide(v, acc) {
    css('--pv-side', v.sidebar_color); css('--pv-side-ink', v.sidebar_color && inkOn(v.sidebar_color));
    css('--pv-side-border', v.sidebar_color && 'transparent');
    css('--pv-side-acc', v.sidebar_accent || acc);
    const tog = v.toggle_color || v.sidebar_color;
    css('--pv-tog', tog); css('--pv-tog-ink', tog && inkOn(tog));
    box.querySelector('.ap-mock-tog path').setAttribute('d', ICONS[v.toggle_icon] || ICONS.chevron);
  }
  function preview() {
    const v = fields(), brand = color('brand_color');
    const acc = brand || getComputedStyle(document.documentElement).getPropertyValue('--color-accent').trim();
    css('--pv-accent', acc); css('--pv-ink', /^#[0-9a-f]{6}$/i.test(acc) ? inkOn(acc) : '#ffffff');
    previewHeader(v);
    previewSide(v, acc);
    // A new font file shows after saving (the page CSP only loads fonts from the hub).
    const saved = box.dataset.fontFile && picked.font !== null ? ['"HubBrandFont"'] : [];
    const fam = fontOk(v.font) && v.font ? families(v.font).map((f) => `"${f}"`) : [];
    css('--pv-font', [...saved, ...fam, '"Nunito Sans"', 'system-ui', 'sans-serif'].join(','));
  }

  // ---- "Código": `key: value` per line ------------------------------------------------------------
  const ta = pv.querySelector('#look_code'), msg = pv.querySelector('[data-code-msg]');
  const codeText = () => CODE.map(([k, id, type]) => {
    if (type === 'color') return `${k}: ${color(id) || 'default'}`;
    return `${k}: ${$('#' + id).value.trim() || (type === 'icon' ? 'chevron' : 'default')}`;
  }).join('\n');
  function codeValue(type, raw) {
    const v = raw.trim().replace(/;$/, '').trim(), low = v.toLowerCase();
    if (low === 'default' || low === '') return { v: '' };
    if (type === 'color') {
      const m = low.match(/^#([0-9a-f]{6}|[0-9a-f]{3})$/);
      return m ? { v: m[1].length === 3 ? '#' + [...m[1]].map((c) => c + c).join('') : low } : null;
    }
    if (type === 'icon') return ICONS[low] ? { v: low } : null;
    return fontOk(v) ? { v } : null;
  }
  function parseCode(txt) {
    const out = {}, bad = [];
    txt.split('\n').map((l) => l.trim()).filter(Boolean).forEach((line) => {
      const m = line.match(/^([a-z-]+)\s*:\s*(.*)$/i);
      const key = m && CODE.find(([k]) => k === m[1].toLowerCase());
      const val = key && codeValue(key[2], m[2]);
      if (val) out[key[1]] = [key[2], val.v]; else bad.push(line);
    });
    return { out, bad };
  }
  function applyCode(out) {
    Object.entries(out).forEach(([id, [type, v]]) => {
      if (type === 'color') { $('#' + id + '_on').checked = !!v; if (v) $('#' + id).value = v; }
      else $('#' + id).value = v || (type === 'icon' ? 'chevron' : '');
    });
  }
  ta.value = codeText();
  ta.addEventListener('input', () => {
    const { out, bad } = parseCode(ta.value);
    applyCode(out);
    msg.textContent = bad.length ? `Linha não reconhecida: ${bad[0].slice(0, 40)}` : '';
    msg.hidden = !bad.length;
    preview();
  });
  const sync = (e) => { if (e.target !== ta) { ta.value = codeText(); preview(); } };
  form.addEventListener('input', sync);
  form.addEventListener('change', sync);
  preview();
})();
