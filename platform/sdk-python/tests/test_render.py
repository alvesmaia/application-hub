from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from starlette.requests import Request

from hub_sdk.identity import Identity
from hub_sdk.render import (
    AppInfo,
    NavItem,
    NavSection,
    Renderer,
    busy,
    csv_field,
    csv_line,
    download_headers,
    money_cents,
    public_base,
    thousands,
)

APP = AppInfo(id="demo", name="Demo <App>", nav=(NavItem("dashboard", "Dashboard", "dashboard"),))


def req(user: str | None) -> Request:
    headers = [] if user is None else [(b"x-hub-user", Identity(user=user, roles=()).encode().encode())]
    return Request(
        {"type": "http", "method": "GET", "path": "/demo", "headers": headers, "query_string": b""}
    )


def test_workspace_uses_shell_classes_and_escapes(tmp_path: Path) -> None:
    (tmp_path / "page.html").write_text(
        '{% extends "workspace.html" %}{% block content %}<p>{{ msg }}</p>{% endblock %}', encoding="utf-8"
    )
    r = Renderer(APP, tmp_path)
    resp = r.page(req("<b>ana</b>"), "page.html", "dashboard", msg="<script>x</script>")
    body = bytes(resp.body).decode()
    for cls in (
        'class="app-sidebar"',
        'class="workspace-content demo-content"',
        "mobile-menu-button",
        "nav-item active",
    ):
        assert cls in body
    assert "<script>" not in body and "&lt;script&gt;" in body
    assert "&lt;b&gt;ana&lt;/b&gt;" in body
    assert "Demo &lt;App&gt;" in body
    assert resp.headers["cache-control"] == "no-store"
    guest = bytes(r.page(req(None), "page.html", "dashboard", msg="").body).decode()
    assert "convidado" in guest


def test_busy_is_429_with_retry_after() -> None:
    r = busy("A exportação", "Exportação em fila…")
    assert r.status_code == 429
    assert r.headers["retry-after"] == "10"
    assert 'data-hub-queued="Exportação em fila…"' in bytes(r.body).decode()


def test_formats_and_csv() -> None:
    assert thousands(2_000_000) == "2.000.000"
    assert money_cents(123_456) == "R$ 1.234,56"
    assert csv_field("a;b") == '"a;b"'
    assert csv_field('diz "oi"') == '"diz ""oi"""'
    assert csv_field("=HYPERLINK()") == "'=HYPERLINK()"
    assert csv_field("-12.5") == "-12.5"
    assert csv_field("\t=1+1") == "'\t=1+1"
    assert csv_field("\r+CMD()") == '"\'\r+CMD()"'
    assert csv_line(["a", "b"]) == "a;b\r\n"
    h = download_headers("text/csv", "contratos 2026.csv")
    assert h["content-disposition"] == 'attachment; filename="contratos_2026.csv"'
    assert h["x-content-type-options"] == "nosniff"


def with_base(value: str | None) -> Request:
    headers = [] if value is None else [(b"x-hub-base", value.encode())]
    return Request(
        {"type": "http", "method": "GET", "path": "/demo", "headers": headers, "query_string": b""}
    )


def test_public_base_follows_the_hub_header_and_refuses_odd_values() -> None:
    assert public_base(with_base("/apps/demo-alt"), "demo") == "/apps/demo-alt"
    assert public_base(with_base(None), "demo") == "/apps/demo"
    assert public_base(with_base("/staging/apps/demo"), "demo") == "/staging/apps/demo"  # staging's own URL
    for odd in ("/elsewhere", '/apps/x"><script>', "/apps/a b", "//evil.example/apps"):
        assert public_base(with_base(odd), "demo") == "/apps/demo", odd


def test_page_links_use_the_request_base(tmp_path: Path) -> None:
    (tmp_path / "page.html").write_text('<a href="{{ base }}/x">x</a>', encoding="utf-8")
    r = Renderer(APP, tmp_path)
    assert (
        'href="/apps/demo-alt/x"'
        in bytes(r.page(with_base("/apps/demo-alt"), "page.html", "d").body).decode()
    )
    assert 'href="/apps/demo/x"' in bytes(r.page(with_base(None), "page.html", "d").body).decode()


def test_sidebar_icons_cover_common_domains_and_accept_the_apps_own_svg() -> None:
    from markupsafe import Markup

    from hub_sdk.render import ICONS, icon

    for name in (
        "truck",
        "wrench",
        "user",
        "users",
        "calendar",
        "list",
        "box",
        "tag",
        "money",
        "map",
        "home",
    ):
        assert name in ICONS and ICONS[name] in str(icon(name))
    own = Markup('<path d="M3 16V8h11v8"/>')  # the app's own icon, kept when adapting an existing app
    assert '<path d="M3 16V8h11v8"/>' in str(icon(own))
    assert ICONS["file"] in str(icon("nao-existe"))


def test_sidebar_has_no_help_card_and_the_user_note_can_be_left_out(tmp_path: Path) -> None:
    (tmp_path / "page.html").write_text(
        '{% extends "workspace.html" %}{% block content %}x{% endblock %}', "utf-8"
    )
    full = bytes(Renderer(APP, tmp_path).page(req("ana"), "page.html", "dashboard").body).decode()
    # the help card's button promised a contact nobody made: gone; an app that needs one writes its own
    assert "help-card" not in full and "Precisa de ajuda?" not in full and "hub-user-note" in full
    lean = Renderer(replace(APP, help_card=False), tmp_path)  # an adapted app keeps its sidebar as it was
    body = bytes(lean.page(req("ana"), "page.html", "dashboard").body).decode()
    assert "help-card" not in body and "hub-user-note" not in body and "back-link" in body
    # the way back leads Home (same as the brand); collapsing is a round button with a chevron on the sidebar's edge
    assert '<a class="back-link" href="/">' in body
    toggle = body.split('class="app-nav-toggle"', 1)[1].split("</button>", 1)[0]
    assert '<path d="m9 6 6 6-6 6"></path>' in toggle


def test_an_app_can_open_its_sidebar_collapsed_by_default(tmp_path: Path) -> None:
    from dataclasses import replace

    (tmp_path / "page.html").write_text(
        '{% extends "workspace.html" %}{% block content %}x{% endblock %}', "utf-8"
    )
    plain = bytes(Renderer(APP, tmp_path).page(req("ana"), "page.html", "dashboard").body).decode()
    assert "data-hub-menu-default" not in plain
    rail = Renderer(
        replace(APP, nav_collapsed=True), tmp_path
    )  # an adapted app whose original opens as a rail
    body = bytes(rail.page(req("ana"), "page.html", "dashboard").body).decode()
    assert '<aside class="app-sidebar" data-hub-menu-default="collapsed"' in body


def test_the_apps_own_svg_can_be_a_plain_string() -> None:
    from hub_sdk.render import icon

    # an adapted app passes its SVG body as text: no `Markup(...)` in the app's code (ruff S704)
    assert '<path d="M3 16V8h11v8"/>' in str(icon('<path d="M3 16V8h11v8"/>'))


def test_sidebar_can_be_collapsed_on_the_desktop(tmp_path: Path) -> None:
    (tmp_path / "page.html").write_text(
        '{% extends "workspace.html" %}{% block content %}x{% endblock %}', "utf-8"
    )
    body = bytes(Renderer(APP, tmp_path).page(req("ana"), "page.html", "dashboard").body).decode()
    assert 'data-hub-menu="collapse"' in body and 'aria-expanded="true"' in body
    assert 'title="Dashboard"' in body  # the collapsed sidebar keeps a hint with each label


def test_sidebar_item_to_the_hub_approvals_page(tmp_path: Path) -> None:
    from dataclasses import replace

    from hub_sdk import locale
    from hub_sdk.render import approvals_nav

    item = approvals_nav("demo")
    assert item.href == "/approvals?app=demo" and item.label == "Aprovações"
    (tmp_path / "page.html").write_text(
        '{% extends "workspace.html" %}{% block content %}x{% endblock %}', "utf-8"
    )
    app = replace(APP, nav=(*APP.nav, item))
    body = bytes(Renderer(app, tmp_path).page(req("ana"), "page.html", "dashboard").body).decode()
    assert 'href="/approvals?app=demo"' in body and 'href="/apps/demo/dashboard"' in body
    tok = locale.use("en")
    try:
        assert locale.t("Aprovações") == "Approvals"
    finally:
        locale._current.reset(tok)
    with pytest.raises(ValueError, match="x y"):
        approvals_nav("x y")


def test_the_apps_own_approvals_page(tmp_path: Path) -> None:
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    api = FastAPI()

    @api.get("/demo/{section}")
    def catch_all(section: str) -> str:
        return section

    info = replace(APP, nav=(*APP.nav, NavItem("approvals", "Aprovações", "check")))
    Renderer(info, tmp_path).install_approvals(api)
    body = TestClient(api).get("/demo/approvals").text  # ahead of the catch-all declared before it
    assert "data-hub-approvals" in body and '<h1 class="page-title">Aprovações</h1>' in body
    assert 'class="nav-item active" href="/apps/demo/approvals"' in body
    assert 'href="/approvals?app=demo"' in body  # what an older hub shows
    assert "/demo/approvals" not in api.openapi()["paths"]


def _sidebar(app: AppInfo, tmp_path: Path, active: str) -> str:
    (tmp_path / "page.html").write_text(
        '{% extends "workspace.html" %}{% block content %}x{% endblock %}', "utf-8"
    )
    body = bytes(Renderer(app, tmp_path).page(req("ana"), "page.html", active).body).decode()
    return body.split('<aside class="app-sidebar"', 1)[1].split("</aside>", 1)[0]


SECTIONED = AppInfo(
    id="demo",
    name="Demo",
    nav=(
        NavSection(
            "Operação",
            (
                NavItem("panel", "Painel", "dashboard"),
                NavItem(
                    "_seals",
                    "Lacres",
                    "box",
                    children=(NavItem("stock", "Em estoque"), NavItem("used", "Aplicados")),
                ),
            ),
        ),
        NavSection(
            "Administração",
            (NavItem("_access", "Acessos", "users", popup=True, children=(NavItem("users", "Usuários"),)),),
            collapsed=True,
        ),
    ),
)


def test_sidebar_sections_fold_and_open_the_one_holding_the_current_page(tmp_path: Path) -> None:
    side = _sidebar(SECTIONED, tmp_path, "panel")
    assert side.count('<details class="sidebar-group"') == 2
    assert '<summary class="sidebar-caption"><span>Operação</span>' in side
    assert 'data-hub-nav-group="demo:Operação" open>' in side
    assert 'data-hub-nav-group="demo:Administração">' in side  # collapsed=True: starts closed
    # ...unless it holds the current page
    assert 'data-hub-nav-group="demo:Administração" open>' in _sidebar(SECTIONED, tmp_path, "users")
    assert ">Navegação<" not in side  # the sections replace the single "Navegação" caption


def test_nested_pages_open_under_their_item_when_one_is_current(tmp_path: Path) -> None:
    closed = _sidebar(SECTIONED, tmp_path, "panel")
    assert '<details class="nav-tree">' in closed
    side = _sidebar(SECTIONED, tmp_path, "used")
    assert '<details class="nav-tree has-active" open>' in side
    assert '<div class="nav-children" role="group" aria-label="Lacres">' in side
    assert (
        '<a class="nav-item nav-child active" href="/apps/demo/used" title="Aplicados" aria-current="page">'
        in side
    )
    assert '<summary class="nav-item" title="Lacres">' in side  # the parent is a toggle, not a page


def test_popup_children_open_beside_the_item(tmp_path: Path) -> None:
    side = _sidebar(SECTIONED, tmp_path, "users")
    # always `open`: the shell's CSS shows the menu on hover/focus; a click does not fold it (hub-kit-mount.js)
    assert '<details class="nav-tree nav-popup has-active" open>' in side
    assert 'href="/apps/demo/users"' in side


def test_nav_mixes_sections_and_loose_items_never() -> None:
    with pytest.raises(ValueError, match="NavSection"):
        mixed: Any = (
            NavItem("a", "A"),
            NavSection("S", (NavItem("b", "B"),)),
        )  # ty rejects it too; Python apps may not run ty
        AppInfo(id="x", name="X", nav=mixed)


def test_has_section_sees_nested_pages() -> None:
    assert SECTIONED.has_section("used") and SECTIONED.has_section("users") and SECTIONED.has_section("panel")
    assert not SECTIONED.has_section("_seals")  # a parent with children is a toggle, not a page
    assert not SECTIONED.has_section("nope")


ICON_SECTION = AppInfo(
    id="demo",
    name="Demo",
    nav=(
        NavSection("Operação", (NavItem("panel", "Painel", "dashboard"),)),
        NavSection(
            "Administração",
            (NavItem("_reg", "Cadastros", "box", max_visible=3, children=(NavItem("users", "Usuários"),)),),
            icon="settings",
            max_visible=5,
        ),
    ),
)


def test_section_icon_becomes_one_rail_entry(tmp_path: Path) -> None:
    side = _sidebar(ICON_SECTION, tmp_path, "panel")
    # the icon sits in the title (hidden while the sidebar is expanded, hub.css): in the collapsed rail the title
    # is the section's single entry and its list opens beside it
    assert '<details class="sidebar-group has-icon" data-hub-nav-group="demo:Administração" open>' in side
    assert '<summary class="sidebar-caption" title="Administração"><svg' in side
    assert '<details class="sidebar-group" data-hub-nav-group="demo:Operação" open>' in side


def test_max_visible_caps_the_list_with_a_scroll(tmp_path: Path) -> None:
    side = _sidebar(ICON_SECTION, tmp_path, "panel")
    assert '<nav class="sidebar-nav" aria-label="Administração" style="--nav-max:5">' in side
    assert '<div class="nav-children" role="group" aria-label="Cadastros" style="--nav-max:3">' in side
    assert '<nav class="sidebar-nav" aria-label="Operação">' in side  # no cap: no style


@pytest.mark.parametrize("bad", [-1, 1])
def test_max_visible_below_two_is_refused(bad: int) -> None:
    with pytest.raises(ValueError, match=f"max_visible={bad}"):
        NavSection("S", (NavItem("a", "A"),), max_visible=bad)
    with pytest.raises(ValueError, match=f"max_visible={bad}"):
        NavItem("a", "A", max_visible=bad)


def test_flat_nav_keeps_its_markup(tmp_path: Path) -> None:
    side = _sidebar(APP, tmp_path, "dashboard")
    assert '<div class="sidebar-caption">Navegação</div><nav class="sidebar-nav"' in side
    assert "<details" not in side


def test_nav_width_and_overflow_reach_the_sidebar_only_when_set(tmp_path: Path) -> None:
    plain = _sidebar(APP, tmp_path, "dashboard")
    assert "--app-nav-w" not in plain and "data-hub-nav-overflow" not in plain
    side = _sidebar(replace(APP, nav_width=300, nav_overflow="popup"), tmp_path, "dashboard")
    assert 'style="--app-nav-w:300px" data-hub-nav-overflow="popup"' in side


@pytest.mark.parametrize("bad", [-1, 203, 321])
def test_nav_width_outside_the_range_is_refused(bad: int) -> None:
    with pytest.raises(ValueError, match=rf"nav_width={bad}.*204 to 320"):
        AppInfo(id="x", name="X", nav_width=bad)


def test_unknown_nav_overflow_is_refused() -> None:
    bad: Any = "scroll"
    with pytest.raises(ValueError, match=r"nav_overflow='scroll'.*marquee, wrap, popup"):
        AppInfo(id="x", name="X", nav_overflow=bad)


def test_nested_page_shows_an_icon_only_when_given_one(tmp_path: Path) -> None:
    kids = (NavItem("rules", "Regras", "settings"), NavItem("projects", "Projetos"))
    app = AppInfo(id="demo", name="Demo", nav=(NavItem("_c", "Cadastros", children=kids), NavItem("x", "X")))
    side = _sidebar(app, tmp_path, "rules")
    assert 'title="Regras" aria-current="page"><svg' in side
    assert 'title="Projetos"><span>' in side
    assert 'title="X"><svg' in side  # a first-level item always has one (default: file)


def test_nav_reveal_reaches_the_sidebar_only_when_it_is_not_the_hubs_own(tmp_path: Path) -> None:
    assert "data-hub-nav-reveal" not in _sidebar(APP, tmp_path, "dashboard")
    for mode in ("overlay", "hidden", "click"):
        side = _sidebar(replace(APP, nav_reveal=mode), tmp_path, "dashboard")
        assert f'data-hub-nav-reveal="{mode}"' in side


def test_unknown_nav_reveal_is_refused() -> None:
    bad: Any = "hover"
    with pytest.raises(ValueError, match=r"nav_reveal='hover'.*edge, overlay, hidden, click"):
        AppInfo(id="x", name="X", nav_reveal=bad)
