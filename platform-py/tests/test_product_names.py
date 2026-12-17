"""Screen names kept in English in every language (owner's decision, 2026-12-17): sidebar item, page title and tabs."""

from __future__ import annotations

from pathlib import Path

import pytest
from admin_helper import make_hub
from fastapi.testclient import TestClient

# (page, sidebar href, sidebar label, page title)
NAMES = (
    ("/admin/users", "/admin/users", "Users and roles", "Users"),
    ("/admin/users?tab=roles", "/admin/users", "Users and roles", "Roles"),
    ("/admin/tasks", "/admin/tasks", "Tasks", "Tasks"),
    ("/admin/health", "/admin/health", "Health", "Health"),
    ("/admin/logs", "/admin/logs", "Logs and audit", "Logs"),
    ("/admin/audit", "/admin/logs", "Logs and audit", "Audit"),
)
TABS = {"/admin/users": ("Users", "Roles", "Database access"), "/admin/logs": ("Logs", "Audit")}


@pytest.fixture
def hub(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    return make_hub(tmp_path, monkeypatch)


@pytest.mark.parametrize("lang", ["pt-BR", "en"])
@pytest.mark.parametrize(("page", "href", "label", "title"), NAMES)
def test_sidebar_and_title_are_english_in_every_language(
    hub: TestClient, lang: str, page: str, href: str, label: str, title: str
) -> None:
    html = hub.get(page, headers={"accept-language": lang}).text
    assert f'<h1 class="page-title">{title}' in html, page
    rail = html.split(f'href="{href}"', 1)[1].split("</a>", 1)[0]
    assert f'aria-label="{label}"' in rail, page


@pytest.mark.parametrize("lang", ["pt-BR", "en"])
@pytest.mark.parametrize(("page", "labels"), list(TABS.items()))
def test_tabs_are_english_in_every_language(
    hub: TestClient, lang: str, page: str, labels: tuple[str, ...]
) -> None:
    html = hub.get(page, headers={"accept-language": lang}).text
    tabs = html.split('class="hub-tabbar"', 1)[1].split("</nav>", 1)[0]
    for label in labels:
        assert f">{label}<" in tabs, (page, label)
