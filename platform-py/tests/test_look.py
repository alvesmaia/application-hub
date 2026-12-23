"""Settings › Appearance: validation of the saved values and recognition of the uploaded brand files (pure)."""

from __future__ import annotations

from pathlib import Path

import pytest

from hub.admin.store import AdminStore
from hub.ux.look import TOGGLE_ICONS, Look, check_asset, font_families, look_of, sniff

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 32
SVG = b'<?xml version="1.0"?>\n<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 8 8"></svg>'


def test_font_families_accepts_presets_and_quoted_lists() -> None:
    assert font_families("") == ()
    assert font_families("Inter") == ("Inter",)
    assert font_families(" \"Segoe UI\" , Arial,'My_Font-2'") == ("Segoe UI", "Arial", "My_Font-2")


@pytest.mark.parametrize(
    "bad",
    [
        "Inter; } body{display:none",
        'Arial"), url(http://x/y',
        "a\\62 c",
        "Inter,,Arial",
        "x" * 41,
        "Font<script>",
        "A,B,C,D,E,F,G",
    ],
)
def test_font_families_rejects_anything_that_could_escape_css(bad: str) -> None:
    with pytest.raises(ValueError, match="Fonte inválida"):
        font_families(bad)


def test_font_error_shows_the_bad_value() -> None:
    with pytest.raises(ValueError, match=r"Inter;"):
        font_families("Inter;")


def test_look_of_defaults_and_drops_invalid_saved_values() -> None:
    assert look_of({}) == Look()
    got = look_of({"brand_color": "#ABCDEF", "chrome_color": "red", "toggle_icon": "x", "font": "a;b",
                   "brand_assets": {"logo": "0123456789ab", "favicon": "../etc"}})  # fmt: skip
    assert got.brand == "#abcdef" and got.chrome == "" and got.toggle_icon == "chevron" and got.fonts == ()
    assert got.logo == "0123456789ab" and got.favicon == ""


def test_look_of_subtitle_unset_empty_or_text() -> None:
    assert look_of({}).subtitle is None
    assert look_of({"brand_subtitle": ""}).subtitle == ""
    assert look_of({"brand_subtitle": "Portal"}).subtitle == "Portal"


def test_toggle_icons_are_single_paths() -> None:
    assert set(TOGGLE_ICONS) == {"chevron", "arrow", "menu", "panel"}
    assert TOGGLE_ICONS["chevron"] == "m9 6 6 6-6 6"


@pytest.mark.parametrize(
    ("data", "mime"),
    [
        (PNG, "image/png"),
        (SVG, "image/svg+xml"),
        (b"\xef\xbb\xbf  <svg viewBox='0 0 1 1'/>", "image/svg+xml"),
        (b"\0\0\1\0" + b"\0" * 20, "image/x-icon"),
        (b"wOF2" + b"\0" * 20, "font/woff2"),
        (b"wOFF" + b"\0" * 20, "font/woff"),
        (b"\0\1\0\0" + b"\0" * 20, "font/ttf"),
        (b"OTTO" + b"\0" * 20, "font/otf"),
        (b"GIF89a....", ""),
        (b"<html><script>alert(1)</script></html>", ""),
    ],
)
def test_sniff_by_magic_bytes(data: bytes, mime: str) -> None:
    assert sniff(data) == mime


def test_check_asset_limits_size_and_type_per_kind() -> None:
    assert check_asset("logo", SVG) == "image/svg+xml"
    assert check_asset("favicon", b"\0\0\1\0" + b"\0" * 20) == "image/x-icon"
    with pytest.raises(ValueError, match="200 KB"):
        check_asset("logo", PNG + b"\0" * 200 * 1024)
    with pytest.raises(ValueError, match="SVG ou PNG"):
        check_asset("logo", b"\0\0\1\0" + b"\0" * 20)  # an ICO is not a logo
    with pytest.raises(ValueError, match="WOFF2"):
        check_asset("font", PNG)


def test_toggle_icon_paths_match_the_javascript_maps() -> None:
    from pathlib import Path

    assets = Path(__file__).resolve().parents[2] / "platform/assets"
    for js in ("shell/hub-kit-sidebar.js", "web/admin-look.js"):
        src = (assets / js).read_text(encoding="utf-8")
        for name, d in TOGGLE_ICONS.items():
            assert f"{name}: '{d}'" in src, (js, name)


def test_admin_store_completes_a_partial_file(tmp_path: Path) -> None:
    """`hub dev` writes only the look on its first run; the hub used to stop with KeyError: 'env'."""
    (tmp_path / "admin.json").write_text('{"settings": {"font": "Arial"}}', encoding="utf-8")
    d = AdminStore(tmp_path)._read()
    assert d["settings"] == {"font": "Arial"} and d["env"] == [] and d["audit"] == [] and d["roles"]
