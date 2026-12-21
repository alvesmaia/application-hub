"""`/assets/theme.css` from Settings › Appearance (pure): brand palette, header bar, sidebars, collapse button,
font and wide logo. Inputs come from `look_of` (colors `#rrggbb`, plain font names): nothing else reaches the CSS.
`!important` on the hub tokens so the layer wins over the light/dark ones; the apps' `--app-*` stay overridable."""

from __future__ import annotations

from hub.ux.look import Look

_DARK_INK = "#14213d"
_HOVER = "color-mix(in srgb,#808080 9%,transparent)"
_SIDES = ":is(.platform-rail,.rail-restore-button,.sidebar-skeleton,.app-sidebar)"
_TOGGLE = ":is(#workspace .app-nav-toggle,.platform-rail>.rail-toggle)"
# Hub tokens: forced on the document root (header, rail) and on the hub screens' content; never on an app's page
# (`body.in-app`), whose content re-reads them from `--app-*` (tokens.css `:where(#app-root)`).
_HUB = "body:not(.in-app) :is(#app-root,[data-hub-layer])"
_ROOTS = f":root,:root[data-theme],{_HUB}"
_DARK_ROOTS = f':root[data-theme="dark"],:root[data-theme="dark"] {_HUB}'
_AUTO_ROOTS = f':root[data-theme="auto"],:root[data-theme="auto"] {_HUB}'
# `--app-*` are only defaults (specificity 0, no !important): an app that declares its own (`:root{--app-primary:…}`)
# keeps its identity inside its pages; hub screens read them through tokens.css `:where(#app-root)`.
_APP_DEFAULTS = ":where(:root)"


def ink_on(hex_color: str) -> str:
    """Text color readable on the background (WCAG relative luminance)."""
    rgb = [int(hex_color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    lum = 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
    # 0.21: where white and the dark ink give the same contrast; above it the dark ink reads better
    return _DARK_INK if lum > 0.21 else "#ffffff"


def _mix(color: str, pct: int, other: str = "transparent") -> str:
    return f"color-mix(in srgb,{color} {pct}%,{other})"


def _decl(tokens: dict[str, str]) -> str:
    return ";".join(f"{k}:{v}!important" for k, v in tokens.items())


def _hub_palette(c: str) -> dict[str, str]:
    ink, hover, soft = ink_on(c), _mix(c, 82, "#000"), _mix(c, 70, "#fff")
    return {
        "--am-primary": c, "--am-primary-hover": hover, "--am-accent": c, "--am-accent-soft": soft,
        "--am-on-primary": ink, "--am-fill": c, "--am-tint": _mix(c, 9), "--am-tint-border": _mix(c, 32),
        "--am-chrome-icon": "currentColor", "--am-hover": _HOVER, "--color-accent": c, "--color-on-accent": ink,
        "--color-accent-fill": c, "--color-accent-fill-hover": hover, "--c-blue-31": c, "--c-blue-27": c,
        "--c-blue-60": c, "--c-blue-69": soft, "--c-blue-93-4": _mix(c, 10),
    }  # fmt: skip


def _app_defaults(c: str) -> str:
    ink, hover, soft = ink_on(c), _mix(c, 82, "#000"), _mix(c, 70, "#fff")
    tokens = {
        "--app-primary": c, "--app-primary-hover": hover, "--app-accent": c, "--app-accent-soft": soft,
        "--app-on-primary": ink, "--app-fill": c, "--app-tint": _mix(c, 9), "--app-tint-border": _mix(c, 32),
        "--app-hover": _HOVER,
    }  # fmt: skip
    return ";".join(f"{k}:{v}" for k, v in tokens.items())


def brand_css(c: str) -> str:
    """Whole palette from the brand color; dark theme keeps a lighter accent for links and text (contrast).
    Hub screens only for the buttons: inside an app its own identity applies (CONTRATO-APP §29)."""
    ink, hover, light = ink_on(c), _mix(c, 82, "#000"), _mix(c, 45, "#ffffff")
    dark = _decl({k: light for k in ("--color-accent", "--am-accent", "--c-blue-31")})
    btn = "body:not(.in-app) :is(.primary-button,.auth-submit)"
    app_dark = f"{{--app-accent:{light}}}"
    return (
        f"{_ROOTS}{{{_decl(_hub_palette(c))}}}\n"
        f"{_APP_DEFAULTS}{{{_app_defaults(c)}}}\n"
        f'{_DARK_ROOTS}{{{dark}}}\n:where(:root[data-theme="dark"]){app_dark}\n'
        f'@media (prefers-color-scheme: dark){{{_AUTO_ROOTS}{{{dark}}}:where(:root[data-theme="auto"]){app_dark}}}\n'
        f"{btn}{{background:{c}!important;border-color:{c}!important;color:{ink}!important}}\n"
        f"{btn}:hover{{background:{hover}!important;border-color:{hover}!important}}\n"
        f":is(a.auth-link,.auth-note a){{color:{c}}}\n"
    )


def chrome_css(c: str) -> str:
    """Header bar color; text and icons by contrast (developer portal's theme and back buttons included)."""
    ink, wash, h = ink_on(c), _mix(ink_on(c), 10), ".platform-header"
    return "\n".join((
        f"{h}{{--color-chrome:{c};--color-chrome-text:{ink};--color-chrome-raised:{wash}!important;"
        f"--color-chrome-icon:{ink}!important;background:{c};color:{ink};border-bottom:0!important;box-shadow:none!important}}",
        f"{h} :is(.brand-name,.user-copy,.user-copy strong,.icon-button,summary,.chevron,.hub-app-crumb)"
        f"{{color:{ink}!important}}",
        f"{h} .brand-subtitle{{color:{_mix(ink, 70)}!important;opacity:1}}",
        f"{h} .hub-app-search input{{background:{_mix(ink, 8)}!important;border-color:{_mix(ink, 25)}!important;"
        f"color:{ink}!important}}",
        f"{h} .hub-app-search :is(input::placeholder,svg){{color:{_mix(ink, 65)}!important}}",
        f"{h} :is(.icon-button,summary.icon-button,.user-button):is(:hover,[aria-expanded=\"true\"]),"
        f"{h} details[open]>summary.icon-button{{background:{wash}!important;border-color:transparent!important;"
        f"color:{ink}!important}}",
        f"{h} .dev-theme{{color:{ink}!important;border-color:transparent!important}}",
        f"{h} .dev-theme:hover{{background:{wash}!important}}",
        f"{h} .secondary-button{{background:#fff!important;color:var(--color-accent)!important;"
        f"border-color:transparent!important}}",
        f"{h} .secondary-button:hover{{background:{_mix('var(--color-accent)', 8, '#fff')}!important}}",
    )) + "\n"  # fmt: skip


def neutral_sides_css(brand: str) -> str:
    """With a header or brand color the sidebars follow the light/dark surface; only the selected item is colored."""
    acc = brand or "var(--color-accent)"
    return (
        f"{_SIDES}{{--color-chrome:var(--color-surface);--color-chrome-raised:var(--color-bg);"
        f"--color-chrome-text:var(--color-text);--color-chrome-icon:var(--color-text);"
        f"--color-chrome-text-2:{_mix('var(--color-text)', 80)};--color-chrome-active-bg:{_mix(acc, 12)};"
        f"--color-chrome-active-bar:{acc}}}\n"
        ".platform-rail{border-right-color:var(--color-border)}\n"
        ".platform-header{border-bottom:0!important;box-shadow:none!important}\n"
        f":is(.rail-item,.rail-subitem,.nav-item).active{{color:{acc}!important;font-weight:600}}\n"
    )


def sidebar_css(bg: str, acc: str) -> str:
    """Custom sidebar (hub rail, apps' sidebar, developer portal nav): text by contrast, selected item in `acc`."""
    ink, items = ink_on(bg), f"{_SIDES} :is(.rail-item,.rail-subitem,.nav-item)"
    return "\n".join((
        f"{_SIDES}{{--color-chrome:{bg}!important;--color-chrome-raised:{_mix(ink, 6, bg)}!important;"
        f"--color-chrome-text:{ink}!important;--color-chrome-icon:{ink}!important;"
        f"--color-chrome-text-2:{_mix(ink, 72)}!important;--color-chrome-active-bg:{_mix(acc, 16)}!important;"
        f"--color-chrome-active-bar:{acc}!important;background:{bg}!important;color:{ink}}}",
        ".platform-rail{border-right-color:transparent!important}",
        f"#workspace .app-sidebar .sidebar-app .app-icon{{background:{_mix(ink, 10)}!important;color:{acc}!important}}",
        f".dev-nav{{background:{bg}!important;border-right-color:transparent!important;--dd-text:{ink};--dd-muted:{_mix(ink, 72)};"
        f"--dd-active:{_mix(ink, 10)};--dd-border:{_mix(ink, 16)};--dd-box:{_mix(ink, 6)};--dd-control:{_mix(ink, 28)}}}",
        f".dev-nav .dev-nav-link[aria-current=\"page\"]{{background:{_mix(acc, 16)}!important;color:{acc}!important;"
        f"box-shadow:inset 3px 0 0 {acc}}}",
        f"{_SIDES} :is(.rail-item,.rail-subitem,.rail-control,.nav-item,.rail-section,.rail-group-label,summary)"
        f"{{color:{_mix(ink, 88)}}}",
        f"{_SIDES} :is(.rail-item,.rail-subitem,.rail-control,.nav-item):hover{{background:{_mix(ink, 10)}!important;"
        f"color:{ink}!important}}",
        f"{items}.active{{background:{_mix(acc, 16)}!important;color:{acc}!important;box-shadow:inset 3px 0 0 {acc}!important}}",
        f"{items}.active :is(svg,.material-symbols-outlined){{color:{acc}!important}}",
    )) + "\n"  # fmt: skip


def toggle_css(c: str) -> str:
    ink = ink_on(c)
    return (
        f"{_TOGGLE}{{background:{c}!important;color:{ink}!important;border-color:{_mix(ink, 25)}!important}}\n"
        f"{_TOGGLE}:hover{{background:{_mix(c, 85, ink)}!important}}\n"
    )


def font_css(fonts: tuple[str, ...], font_file: str) -> str:
    """Uploaded font (`HubBrandFont`) ahead of the chosen families; Nunito Sans and the system as fallback."""
    names = (["HubBrandFont"] if font_file else []) + list(fonts) + ["Nunito Sans"]
    stack = ",".join(f'"{n}"' for n in names) + ",system-ui,sans-serif"
    face = (
        f'@font-face{{font-family:"HubBrandFont";src:url("/assets/brand/font?v={font_file}");'
        "font-weight:100 900;font-display:swap}\n"
        if font_file
        else ""
    )
    hub = _decl({v: stack for v in ("--font-ui", "--font-body", "--font-display")})
    dev = f"body:has(.dev-docs){{--dd-sans:{stack}!important}}"
    return f"{face}{_ROOTS}{{{hub}}}\n{_APP_DEFAULTS}{{--app-font:{stack}}}\n{dev}\n"


# An uploaded logo may be wide: fixed height, free width up to 180px.
LOGO_CSS = (
    ".platform-header .brand-mark,.platform-header .brand-mark img{width:auto!important;min-width:0!important;"
    "max-width:180px;height:28px!important;background:none!important;border-radius:0!important}\n"
)


def theme_css(look: Look) -> str:
    parts = [
        chrome_css(look.chrome) if look.chrome else "",
        brand_css(look.brand) if look.brand else "",
        neutral_sides_css(look.selected or look.brand) if look.chrome or look.brand else "",
        sidebar_css(look.sidebar, look.selected or look.brand or "var(--color-accent)")
        if look.sidebar
        else "",
        toggle_css(look.toggle) if look.toggle else "",
        font_css(look.fonts, look.font_file) if look.fonts or look.font_file else "",
        LOGO_CSS if look.logo else "",
    ]
    return "".join(parts)
