"""Settings › Appearance (white label): saved values, uploaded brand files, theme.css and the page headers."""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any

import pytest
from admin_helper import make_hub
from fastapi.testclient import TestClient

BASE: dict[str, Any] = {
    "platform_name": "",
    "brand_color": "",
    "language": "",
    "timezone": "America/Sao_Paulo",
}
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 64
SVG = b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 8 8"><script>alert(1)</script></svg>'
WOFF2 = b"wOF2" + b"\0" * 64


@pytest.fixture
def hub(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    return make_hub(tmp_path, monkeypatch)


def _b64(data: bytes) -> dict[str, str]:
    return {"data": base64.b64encode(data).decode()}


def test_appearance_fields_round_trip(hub: TestClient) -> None:
    look = {"brand_subtitle": "Portal", "chrome_color": "#FFCC00", "sidebar_color": "#1f2933",
            "sidebar_accent": "#d40511", "toggle_color": "#000000", "toggle_icon": "panel",
            "font": '"Segoe UI", Arial'}  # fmt: skip
    r = hub.put("/api/admin/settings", json=BASE | look)
    assert r.status_code == 200, r.text
    got = hub.get("/api/admin/settings").json()
    assert (
        got["chrome_color"] == "#ffcc00"
        and got["toggle_icon"] == "panel"
        and got["brand_subtitle"] == "Portal"
    )
    assert got["font"] == "Segoe UI, Arial" and got["brand_assets"] == {"logo": "", "favicon": "", "font": ""}


def test_settings_without_appearance_fields_keep_the_saved_ones(hub: TestClient) -> None:
    hub.put("/api/admin/settings", json=BASE | {"chrome_color": "#ffcc00", "brand_subtitle": ""})
    assert hub.put("/api/admin/settings", json=BASE | {"platform_name": "X"}).status_code == 200
    got = hub.get("/api/admin/settings").json()
    assert got["chrome_color"] == "#ffcc00" and got["brand_subtitle"] == ""
    hub.put("/api/admin/settings", json=BASE | {"brand_subtitle": None})
    assert hub.get("/api/admin/settings").json()["brand_subtitle"] is None  # back to the default text


@pytest.mark.parametrize(
    ("bad", "says"),
    [
        ({"chrome_color": "red"}, "red"),
        ({"toggle_color": "#12345"}, "#12345"),
        ({"toggle_icon": "star"}, "star"),
        ({"font": "Inter; } body{display:none"}, "Inter;"),
        ({"brand_subtitle": "x" * 31}, "30"),
    ],
)
def test_invalid_appearance_values_are_refused_with_the_value(
    hub: TestClient, bad: dict[str, str], says: str
) -> None:
    r = hub.put("/api/admin/settings", json=BASE | bad)
    assert r.status_code == 400 and says in r.json()["error"], r.text


def test_upload_serve_and_reset_a_logo(hub: TestClient) -> None:
    r = hub.put("/api/admin/brand/logo", json=_b64(SVG))
    assert r.status_code == 200, r.text
    h = r.json()["hash"]
    assert hub.get("/api/admin/settings").json()["brand_assets"]["logo"] == h
    got = hub.get(f"/assets/brand/logo?v={h}")
    assert got.status_code == 200 and got.content == SVG
    assert got.headers["content-type"].startswith("image/svg+xml")
    assert got.headers["x-content-type-options"] == "nosniff"
    assert "sandbox" in got.headers["content-security-policy"]
    assert "immutable" in got.headers["cache-control"]
    assert "immutable" not in hub.get("/assets/brand/logo?v=old").headers["cache-control"]
    assert (
        hub.delete("/api/admin/brand/logo", headers={"content-type": "application/json"}).status_code == 200
    )
    assert hub.get("/assets/brand/logo").status_code == 404
    assert hub.get("/api/admin/settings").json()["brand_assets"]["logo"] == ""


def test_uploads_are_audited(hub: TestClient) -> None:
    hub.put("/api/admin/brand/favicon", json=_b64(PNG))
    audit = hub.get("/api/admin/audit").text
    assert "Arquivo de marca atualizado" in audit


@pytest.mark.parametrize(
    ("kind", "data", "status"),
    [
        ("logo", PNG + b"\0" * 200 * 1024, 400),  # too big
        ("logo", b"GIF89a" + b"\0" * 10, 400),  # not SVG/PNG by its bytes
        ("favicon", WOFF2, 400),
        ("font", PNG, 400),
        ("other", PNG, 404),
    ],
    ids=["too-big", "gif", "font-as-favicon", "png-as-font", "unknown-kind"],
)
def test_refused_uploads(hub: TestClient, kind: str, data: bytes, status: int) -> None:
    assert hub.put(f"/api/admin/brand/{kind}", json=_b64(data)).status_code == status


def test_upload_rejects_bad_base64(hub: TestClient) -> None:
    assert hub.put("/api/admin/brand/logo", json={"data": "@@not-base64@@"}).status_code == 400


def test_reader_cannot_upload(hub: TestClient) -> None:
    from admin_helper import add_user

    reader = add_user(hub, "leitor", ["User"])
    assert reader.put("/api/admin/brand/logo", json=_b64(PNG)).status_code == 403


def test_theme_css_carries_the_appearance(hub: TestClient) -> None:
    hub.put("/api/admin/settings", json=BASE | {"chrome_color": "#ffcc00", "font": "Inter"})
    h = hub.put("/api/admin/brand/font", json=_b64(WOFF2)).json()["hash"]
    css = hub.get("/assets/theme.css").text
    assert "background:#ffcc00" in css and f"/assets/brand/font?v={h}" in css and '"Inter"' in css
    font = hub.get(f"/assets/brand/font?v={h}")
    assert font.headers["content-type"] == "font/woff2"


def test_pages_use_the_uploaded_logo_favicon_and_subtitle(hub: TestClient) -> None:
    hub.put("/api/admin/settings", json=BASE | {"brand_subtitle": "Portal", "toggle_icon": "menu"})
    logo = hub.put("/api/admin/brand/logo", json=_b64(PNG)).json()["hash"]
    fav = hub.put("/api/admin/brand/favicon", json=_b64(SVG)).json()["hash"]
    for path in ("/applications", "/developers"):
        page = hub.get(path).text
        assert f'src="/assets/brand/logo?v={logo}"' in page, path
        assert f'href="/assets/brand/favicon?v={fav}"' in page, path
        assert '<span class="brand-subtitle">Portal</span>' in page, path
    page = hub.get("/applications").text
    assert 'data-hub-toggle-icon="menu"' in page and 'd="M4 7h16M4 12h16M4 17h16"' in page
    login = TestClient(hub.app).get("/login").text
    assert f"/assets/brand/logo?v={logo}" in login and f"/assets/brand/favicon?v={fav}" in login


def test_empty_subtitle_hides_it_and_unset_shows_the_default(hub: TestClient) -> None:
    page = hub.get("/applications").text
    assert 'class="brand-subtitle">Workspace<' in page and 'src="/assets/logo.svg"' in page
    hub.put("/api/admin/settings", json=BASE | {"brand_subtitle": ""})
    assert "brand-subtitle" not in hub.get("/applications").text.split("</header>")[0]


def test_settings_tabs_have_english_keys_and_accept_the_old_ones(hub: TestClient) -> None:
    page = hub.get("/admin").text
    tabs = page.split('data-ptabs=""', 1)[1].split("</div>", 1)[0]
    assert tabs.index('data-ptab="appearance"') < tabs.index('data-ptab="language"')  # first = default tab
    for key, old in (("appearance", ""), ("language", "geral"), ("applications", "apps"),
                     ("security", "chaves"), ("usage", "uso")):  # fmt: skip
        assert f'data-ptab="{key}"' in tabs, key
        if old:
            assert f'data-ptab-alias="{old}"' in tabs, old
    assert "admin-look.js" in page


def test_look_json_is_public_and_carries_only_the_appearance(hub: TestClient) -> None:
    """`hub dev` copies it: no login (the login page already shows all of it), no other setting."""
    hub.put("/api/admin/settings", json=BASE | {"platform_name": "Acme", "chrome_color": "#ffcc00"})
    digest = hub.put("/api/admin/brand/logo", json=_b64(PNG)).json()["hash"]
    hub.cookies.clear()
    r = hub.get("/assets/look.json")
    assert r.status_code == 200 and r.headers["cache-control"] == "no-cache"
    got = r.json()
    assert got["platform_name"] == "Acme" and got["chrome_color"] == "#ffcc00"
    assert got["brand_assets"] == {"logo": digest, "favicon": "", "font": ""}
    assert set(got) == {"version", "platform_name", "brand_color", "brand_subtitle", "chrome_color",
                        "sidebar_color", "sidebar_accent", "toggle_color", "toggle_icon", "font",
                        "brand_assets"}  # fmt: skip
