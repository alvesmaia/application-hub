"""Installation appearance (white label, Settings › Appearance): the saved values read back safely, the font
list parsed for CSS and the uploaded brand files (logo, favicon, font) recognized by their first bytes."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

COLOR = re.compile(r"^#[0-9a-f]{6}$")
_FAMILY = re.compile(r"^[A-Za-z0-9 _-]{1,40}$")
_HASH = re.compile(r"^[0-9a-f]{12}$")
_MAX_FAMILIES = 6
# Collapse button of the sidebars: one SVG path each (the rail in base.html; the apps' in hub-kit-sidebar.js).
TOGGLE_ICONS = {
    "chevron": "m9 6 6 6-6 6",
    "arrow": "M5 12h14M13 6l6 6-6 6",
    "menu": "M4 7h16M4 12h16M4 17h16",
    "panel": "M6 5h12a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2ZM10 5v14",
}
FONT_PRESETS = ("Inter", "Segoe UI", "Verdana", "Arial", "Georgia")
COLOR_KEYS = ("chrome_color", "brand_color", "sidebar_color", "sidebar_accent", "toggle_color")
_KB = 1024
# kind -> (max bytes, accepted types, message when refused)
ASSETS: dict[str, tuple[int, tuple[str, ...], str]] = {
    "logo": (200 * _KB, ("image/svg+xml", "image/png"), "Use um SVG ou PNG de até 200 KB."),
    "favicon": (100 * _KB, ("image/svg+xml", "image/png", "image/x-icon"), "Use um SVG, PNG ou ICO de até 100 KB."),
    "font": (_KB * _KB, ("font/woff2", "font/woff", "font/ttf", "font/otf"),
             "Use um arquivo WOFF2, WOFF, TTF ou OTF de até 1 MB."),
}  # fmt: skip
_MAGIC = (
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\x00\x00\x01\x00", "image/x-icon"),
    (b"wOF2", "font/woff2"),
    (b"wOFF", "font/woff"),
    (b"\x00\x01\x00\x00", "font/ttf"),
    (b"true", "font/ttf"),
    (b"OTTO", "font/otf"),
)


@dataclass(frozen=True)
class Look:
    """What the theme layer and the page headers need; every field already safe to put in CSS/HTML."""

    brand: str = ""
    chrome: str = ""
    sidebar: str = ""
    selected: str = ""
    toggle: str = ""
    toggle_icon: str = "chevron"
    fonts: tuple[str, ...] = ()
    name: str = ""
    subtitle: str | None = None  # None = the default text; "" = hidden
    logo: str = ""  # content hashes of the uploaded files ("" = default)
    favicon: str = ""
    font_file: str = ""


def font_families(raw: str) -> tuple[str, ...]:
    """`Inter` or `"Segoe UI", Arial` → family names; the CSS re-quotes each, so only plain names pass."""
    if not raw.strip():
        return ()
    parts = [p.strip().strip("\"'").strip() for p in raw.split(",")]
    shape = 'nomes como Inter ou "Segoe UI", separados por vírgula'
    if len(parts) > _MAX_FAMILIES:
        raise ValueError(f"Fonte inválida: {raw[:60]} (até {_MAX_FAMILIES} {shape}).")
    if (bad := next((p for p in parts if not _FAMILY.match(p)), None)) is not None:
        raise ValueError(f"Fonte inválida: {bad[:60] or raw[:60]} (use {shape}).")
    return tuple(parts)


def _color(s: dict[str, Any], key: str) -> str:
    v = str(s.get(key) or "").strip().lower()
    return v if COLOR.match(v) else ""


def _fonts(raw: object) -> tuple[str, ...]:
    try:
        return font_families(str(raw or ""))
    except ValueError:
        return ()


def _hashes(s: dict[str, Any]) -> dict[str, str]:
    got = s.get("brand_assets")
    got = got if isinstance(got, dict) else {}
    return {k: v for k in ASSETS if isinstance(v := got.get(k), str) and _HASH.match(v)}


def look_of(s: dict[str, Any]) -> Look:
    """The saved settings (`admin.json`) checked again: a hand-edited file never reaches the CSS unchecked."""
    h, icon, sub = _hashes(s), s.get("toggle_icon"), s.get("brand_subtitle")
    return Look(
        brand=_color(s, "brand_color"),
        chrome=_color(s, "chrome_color"),
        sidebar=_color(s, "sidebar_color"),
        selected=_color(s, "sidebar_accent"),
        toggle=_color(s, "toggle_color"),
        toggle_icon=icon if isinstance(icon, str) and icon in TOGGLE_ICONS else "chevron",
        fonts=_fonts(s.get("font")),
        name=str(s.get("platform_name") or ""),
        subtitle=sub[:30] if isinstance(sub, str) else None,
        logo=h.get("logo", ""),
        favicon=h.get("favicon", ""),
        font_file=h.get("font", ""),
    )


def look_fields(lk: Look) -> dict[str, Any]:
    """The look as settings fields: GET /settings and the public `/assets/look.json` that `hub dev` copies."""
    return {
        "platform_name": lk.name,
        "brand_color": lk.brand,
        "brand_subtitle": lk.subtitle,
        "chrome_color": lk.chrome,
        "sidebar_color": lk.sidebar,
        "sidebar_accent": lk.selected,
        "toggle_color": lk.toggle,
        "toggle_icon": lk.toggle_icon,
        "font": ", ".join(lk.fonts),
        "brand_assets": {"logo": lk.logo, "favicon": lk.favicon, "font": lk.font_file},
    }


def brand_path(data_dir: Path, kind: str) -> Path:
    """Where an uploaded brand file lives (outside admin.json; only its hash is a setting)."""
    return data_dir / "brand" / kind


def sniff(data: bytes) -> str:
    """Type by the first bytes (never the name or the declared type); "" = not an accepted file."""
    for magic, mime in _MAGIC:
        if data.startswith(magic):
            return mime
    head = data[:4096].lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    return "image/svg+xml" if head.startswith(b"<") and b"<svg" in head else ""


def check_asset(kind: str, data: bytes) -> str:
    """The file's type when it fits the kind (size and type); ValueError with the accepted shape otherwise."""
    limit, types, msg = ASSETS[kind]
    mime = sniff(data)
    if len(data) > limit or mime not in types:
        raise ValueError(msg)
    return mime
