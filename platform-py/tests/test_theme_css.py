"""theme.css generated from Settings › Appearance (pure function, one option at a time)."""

from __future__ import annotations

import re

from hub.ux.look import Look
from hub.ux.theme_css import ink_on, theme_css


def test_ink_on_picks_the_readable_text_color() -> None:
    assert ink_on("#ffffff") == "#14213d" and ink_on("#ffcc00") == "#14213d"
    assert ink_on("#000000") == "#ffffff" and ink_on("#0a2848") == "#ffffff"


def test_ink_on_mid_light_color_takes_dark_ink() -> None:
    # luminance ~0.39 (the dark-theme accent): white is 2.4:1, dark ink passes AA
    assert ink_on("#8fa3ff") == "#14213d"
    assert ink_on("#3a4fd8") == "#ffffff"


def test_default_look_adds_nothing() -> None:
    assert theme_css(Look()) == ""


def test_brand_color_derives_the_palette_and_keeps_dark_accent() -> None:
    css = theme_css(Look(brand="#d40511"))
    for token in ("--color-accent:#d40511", "--am-primary:#d40511", "--app-primary:#d40511", "--c-blue-31:#d40511",
                  "--am-tint:color-mix(in srgb,#d40511 9%,transparent)",
                  "--am-tint-border:color-mix(in srgb,#d40511 32%,transparent)",
                  "--am-hover:color-mix(in srgb,#808080 9%,transparent)",
                  "--c-blue-93-4:color-mix(in srgb,#d40511 10%,transparent)", "--color-on-accent:#ffffff"):  # fmt: skip
        assert token in css, token
    assert ".primary-button" in css and "background:#d40511" in css
    assert ':root[data-theme="dark"]' in css and "color-mix(in srgb,#d40511 45%,#ffffff)" in css
    assert "prefers-color-scheme: dark" in css


def test_header_color_sets_ink_by_contrast_and_drops_the_bottom_border() -> None:
    light = theme_css(Look(chrome="#ffcc00"))
    assert ".platform-header{" in light and "background:#ffcc00" in light and "color:#14213d" in light
    assert ".platform-header .dev-theme" in light and ".platform-header .secondary-button" in light
    assert "border-bottom:0" in light
    assert "color:#ffffff" in theme_css(Look(chrome="#0a2848"))


def test_header_or_brand_color_makes_the_sidebar_neutral() -> None:
    for look in (Look(chrome="#ffcc00"), Look(brand="#d40511")):
        assert "--color-chrome:var(--color-surface)" in theme_css(look)
    assert "--color-chrome:var(--color-surface)" not in theme_css(Look(toggle="#000000"))


def test_custom_sidebar_and_selected_item() -> None:
    css = theme_css(Look(sidebar="#1f2933", selected="#ffcc00"))
    assert "--color-chrome:#1f2933" in css and "--color-chrome-text:#ffffff" in css
    assert "--color-chrome-active-bar:#ffcc00" in css
    assert ".app-sidebar .sidebar-app .app-icon" in css and ".dev-nav{" in css and "--dd-text:#ffffff" in css


def test_toggle_button_color() -> None:
    css = theme_css(Look(toggle="#ffcc00"))
    assert ".rail-toggle" in css and ".app-nav-toggle" in css and "background:#ffcc00" in css
    assert "color:#14213d" in css


def test_font_stack_quotes_each_family_and_adds_the_uploaded_file() -> None:
    css = theme_css(Look(fonts=("Segoe UI", "Arial")))
    stack = '"Segoe UI","Arial","Nunito Sans",system-ui,sans-serif'
    for var in ("--font-ui", "--font-body", "--font-display", "--app-font", "--dd-sans"):
        assert f"{var}:{stack}" in css, var
    assert "body:has(.dev-docs)" in css and "@font-face" not in css
    up = theme_css(Look(font_file="0123456789ab"))
    assert '@font-face{font-family:"HubBrandFont";src:url("/assets/brand/font?v=0123456789ab")' in up
    assert '--font-ui:"HubBrandFont","Nunito Sans"' in up


def test_wide_logo_rules_only_with_an_uploaded_logo() -> None:
    assert "max-width:180px" in theme_css(Look(logo="0123456789ab"))
    assert "max-width:180px" not in theme_css(Look(brand="#d40511"))


def test_apps_keep_their_own_tokens_the_hub_palette_is_only_their_default() -> None:
    """An app's `:root{--app-primary:…}` must win inside its pages: the hub never forces `--app-*` nor touches
    an app page's content (`body.in-app`); header and rail (document root) always follow the hub theme."""
    css = theme_css(Look(brand="#d40511", fonts=("Inter",)))
    assert not re.search(r"--app-[a-z-]+:[^;}]*!important", css)  # never forced
    assert ":where(:root){--app-primary:#d40511;" in css
    hub_rule = next(x for x in css.splitlines() if "--color-accent:#d40511!important" in x)
    assert hub_rule.startswith(":root,:root[data-theme],body:not(.in-app) :is(#app-root,[data-hub-layer]){")
    assert "body.in-app" not in css and "body:not(.in-app) :is(.primary-button" in css


def test_dev_portal_sidebar_background_beats_devdocs_transparent() -> None:
    # Regression: theme.css loads before devdocs.css, whose `.dev-nav{background:transparent}` (same specificity)
    # won the cascade and left white text on the light page; the custom background must be !important.
    css = theme_css(Look(sidebar="#1f2933", selected="#f59e0b"))
    assert ".dev-nav{background:#1f2933!important;" in css
