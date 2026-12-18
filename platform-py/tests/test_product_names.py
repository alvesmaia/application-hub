"""Screen names are English in every language (owner's decision, 2026-12-17): sidebar, page title, eyebrow and tabs."""

from __future__ import annotations

import re
from collections.abc import Iterator

import pytest
from admin_helper import make_hub
from fastapi.testclient import TestClient

LANGS = ("pt-BR", "en")
# page -> (<title>, <h1>, eyebrow); h1 None = not a fixed name (the Home greeting)
PAGES = {
    "/": ("Home", None, "Home"),
    "/applications": ("Applications", "Applications", "Applications"),
    "/status": ("Status", "Application status", "Status"),
    "/inbox": ("Inbox", "Inbox", "Inbox"),
    "/approvals": ("Approvals", "Approvals", "Inbox"),
    "/account": ("My account", "My account", "Account"),
    "/admin": ("Settings", "Platform settings", "Governance"),
    "/admin/usage": ("Usage by user", "Usage by user", "Governance"),
    "/admin/users": ("Users", "Users", "Access"),
    "/admin/users?tab=roles": ("Roles", "Roles", "Access"),
    "/admin/users?tab=db": ("Database access", "Database access", "Access"),
    "/admin/deploys": ("Deployments", "Deployments", "Applications"),
    "/admin/runtime": ("Containers", "Containers", "Applications"),
    "/admin/env": ("App settings", "App settings", "Applications"),
    "/admin/connections": ("Connections", "Connections", "Applications"),
    "/admin/tasks": ("Tasks", "Tasks", "Operations"),
    "/admin/backups": ("Backups", "Backups and snapshots", "Operations"),
    "/admin/health": ("Health", "Health", "Operations"),
    "/admin/logs": ("Logs", "Logs", "Operations"),
    "/admin/audit": ("Audit", "Audit", "Governance"),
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
def test_title_and_eyebrow_are_english(hub: TestClient, lang: str, path: str) -> None:
    title, h1, eyebrow = PAGES[path]
    html = page(hub, path, lang)
    assert f"<title>{title} · " in html, path
    assert f'<div class="eyebrow">{eyebrow}</div>' in html, path
    if h1:
        assert re.search(rf'<h1 class="page-title">{re.escape(h1)}\s*<', html), path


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
