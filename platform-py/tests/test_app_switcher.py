"""Inside an app only the app's own sidebar shows: no hub rail and no rail button. The header's apps menu (9 dots)
lists Home, the apps the person can open and "all applications"; the app's name follows the brand; whoever manages
deployments gets "Gerenciar este app" in the user menu."""

from __future__ import annotations

from pathlib import Path

import pytest
from admin_helper import add_role, add_user, make_hub
from fastapi.testclient import TestClient


@pytest.fixture
def hub(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    return make_hub(tmp_path, monkeypatch)


def menu(page: str) -> str:
    return page.split('data-hub-apps=""', 1)[1].split("</details>", 1)[0]


def test_an_app_page_has_no_hub_rail_and_the_apps_menu_instead(hub: TestClient) -> None:
    page = hub.get("/apps/inventory", cookies={"hub_rail_app": "expanded"}).text
    assert 'id="hub-rail"' not in page and "data-hub-rail-toggle" not in page
    assert "data-hub-drawer-toggle" not in page
    assert 'class="rail-hidden' in page  # a choice saved by an older version does not bring the rail back
    apps = menu(page)
    assert 'href="/"' in apps and 'href="/applications"' in apps
    for a in ("inventory", "collector", "suppliers", "servicedesk"):
        assert f'href="/apps/{a}"' in apps
    assert 'href="/apps/inventory" aria-current="page"' in apps
    assert '<span class="hub-app-crumb">App Inventory</span>' in page


def test_hub_pages_keep_their_rail(hub: TestClient) -> None:
    page = hub.get("/").text
    assert 'id="hub-rail"' in page and "data-hub-rail-toggle" in page and 'data-hub-apps=""' not in page


def test_the_menu_lists_only_the_apps_the_person_can_open(hub: TestClient) -> None:
    add_role(hub, "Estoque", (1, 0, 0, 0, 0, 0))
    assert (
        hub.put("/api/admin/roles/Estoque/apps", json={"apps": ["inventory", "collector"]}).status_code == 200
    )
    person = add_user(hub, "ana", ["Estoque"])
    apps = menu(person.get("/apps/inventory").text)
    assert 'href="/apps/inventory"' in apps and 'href="/apps/collector"' in apps
    assert 'href="/apps/suppliers"' not in apps and 'href="/apps/servicedesk"' not in apps


def test_manage_this_app_only_for_who_manages_deployments(hub: TestClient) -> None:
    assert 'href="/admin/deploys?app=inventory"' in hub.get("/apps/inventory").text
    add_role(hub, "Estoque", (1, 0, 0, 0, 0, 0))
    person = add_user(hub, "ana", ["Estoque"])
    assert "/admin/deploys?app=" not in person.get("/apps/inventory").text


def test_user_menu_env_row_follows_the_url_inside_an_app(hub: TestClient) -> None:
    """Environment dropdown for whoever may see staging: a GET form to /hub-env that keeps the page; inside an app the
    selected one is the URL's; nobody else gets it."""
    row = hub.get("/apps/inventory/assets").text
    assert (
        '<form method="get" action="/hub-env" class="hub-um-section hub-env-row" data-hub-env-menu="">' in row
    )
    assert '<input type="hidden" name="next" value="/apps/inventory/assets"/>' in row
    assert '<select id="hub-env-select" name="to" class="hub-select" data-hub-env-select="">' in row
    assert '<option value="producao" selected>' in row and '<option value="staging">' in row
    hub.app.state.gateway.registry.staging["inventory"] = "http://stg:8080"  # type: ignore[attr-defined]
    stg = hub.get("/staging/apps/inventory/assets").text
    assert '<option value="staging" selected>' in stg
    add_role(hub, "Estoque", (1, 0, 0, 0, 0, 0))
    assert "data-hub-env-menu" not in add_user(hub, "ana", ["Estoque"]).get("/apps/inventory").text


def test_user_menu_sections_are_split_by_one_rule(hub: TestClient) -> None:
    """Who | environment | links | sign out: each section after the first opens with the same full-width line."""
    pop = hub.get("/").text.split('class="header-popover hub-user-popover"', 1)[1].split("</details>", 1)[0]
    assert pop.count('class="hub-um-section') == 3
    assert 'class="hub-um-section hub-um-links"' in pop
    assert '<form method="post" action="/logout" class="hub-um-section">' in pop
