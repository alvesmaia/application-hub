"""Screen names are English in every language (owner's decision, 2026-12-17): sidebar, page title and tabs."""

from __future__ import annotations

import re
from collections.abc import Iterator

import pytest
from admin_helper import make_hub
from fastapi.testclient import TestClient

LANGS = ("pt-BR", "en")
# page -> (<title>, <h1>); h1 None = not a fixed name (the Home greeting)
PAGES = {
    "/": ("Home", None),
    "/applications": ("Applications", "Applications"),
    "/status": ("Status", "Application status"),
    "/inbox": ("Inbox", "Inbox"),
    "/approvals": ("Approvals", "Approvals"),
    "/account": ("My account", "My account"),
    "/admin": ("Settings", "Platform settings"),
    "/admin/usage": ("Usage by user", "Usage by user"),
    "/admin/users": ("Users", "Users"),
    "/admin/users?tab=roles": ("Roles", "Roles"),
    "/admin/users?tab=db": ("Database access", "Database access"),
    "/admin/deploys": ("Deployments", "Deployments"),
    "/admin/runtime": ("Containers", "Containers"),
    "/admin/env": ("App settings", "App settings"),
    "/admin/connections": ("Connections", "Connections"),
    "/admin/tasks": ("Tasks", "Tasks"),
    "/admin/backups": ("Backups", "Backups and snapshots"),
    "/admin/health": ("Health", "Health"),
    "/admin/logs": ("Logs", "Logs"),
    "/admin/audit": ("Audit", "Audit"),
}
GROUPS = ["Access", "Applications", "Operations", "Governance"]
ITEMS = {
    "/": "Home",
    "/applications": "Applications",
    "/status": "Status",
    "/admin/users": "Users and roles",
    "/admin/deploys": "Deployments",
    "/admin/runtime": "Containers",
    "/admin/env": "App settings",
    "/admin/tasks": "Tasks",
    "/admin/backups": "Backups",
    "/admin/health": "Health",
    "/admin/logs": "Logs and audit",
    "/admin": "Settings",
}
TABS = {
    "/admin/users": ["Users", "Roles", "Database access"],
    "/admin/logs": ["Logs", "Audit"],
    "/admin/env": ["Variables", "Connections"],
    "/inbox": ["Inbox", "Approvals"],
    "/account": ["Profile", "Security", "Access"],
}


@pytest.fixture(scope="module")
def hub(tmp_path_factory: pytest.TempPathFactory) -> Iterator[TestClient]:
    mp = pytest.MonkeyPatch()
    yield make_hub(tmp_path_factory.mktemp("names"), mp)
    mp.undo()


def page(hub: TestClient, path: str, lang: str) -> str:
    return str(hub.get(path, headers={"accept-language": lang}).text)


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("path", list(PAGES))
def test_titles_are_english(hub: TestClient, lang: str, path: str) -> None:
    title, h1 = PAGES[path]
    html = page(hub, path, lang)
    assert f"<title>{title} · " in html, path
    if h1:  # the title is the button that opens the page info panel
        assert re.search(rf'<h1 class="page-title">(?:<button [^>]*>)?{re.escape(h1)}\s*<', html), path


@pytest.mark.parametrize("lang", LANGS)
def test_sidebar_groups_and_items_are_english(hub: TestClient, lang: str) -> None:
    html = page(hub, "/admin/users", lang)
    assert re.findall(r'<span class="rail-group-name">([^<]+)<', html) == GROUPS
    for href, label in ITEMS.items():
        found = re.findall(
            rf'<a (?![^>]*class="brand")[^>]*href="{re.escape(href)}"[^>]*aria-label="([^"]+)"', html
        )
        assert found and set(found) == {label}, (href, found)


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("path", list(TABS))
def test_tabs_are_english(hub: TestClient, lang: str, path: str) -> None:
    bar = page(hub, path, lang).split('class="hub-tabbar"', 1)[1].split("</nav>", 1)[0]
    assert re.findall(r">([^<]+)</a>", bar) == TABS[path], path


def test_password_page_title_is_english(hub: TestClient) -> None:
    for lang in LANGS:
        assert "<title>Change password · " in page(hub, "/account/password", lang)


# in-page tabs (role="tab"), English in every language too
PAGE_TABS = {
    "/admin": ["Appearance", "Language and region", "Applications", "Security and keys", "Usage"],
    "/admin/health": ["Services", "SLOs", "Observability"],
    "/admin/backups": ["Policies", "History", "Pre-restore copies"],
    "/admin/deploys": ["History", "Import package", "Pipeline and CI"],
    "/admin/runtime": ["Overview", "Linked variables", "Logs", "Inspect"],
}


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("path", list(PAGE_TABS))
def test_in_page_tabs_are_english(hub: TestClient, lang: str, path: str) -> None:
    tabs = re.findall(r'role="tab"[^>]*>([^<]+)<', page(hub, path, lang))
    assert tabs == PAGE_TABS[path], path
