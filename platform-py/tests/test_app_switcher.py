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


def test_user_menu_switches_the_app_between_production_and_staging(hub: TestClient) -> None:
    """Whoever can see staging gets "Abrir em staging" on an app with a staging version (same page), and
    "Voltar à produção" inside staging; nobody else, and no item on hub pages."""
    to_stg = 'href="/hub-env?to=staging&amp;next=/apps/inventory/assets" data-hub-env-switch=""'
    assert "data-hub-env-switch" not in hub.get("/apps/inventory/assets").text  # no staging version yet
    hub.app.state.gateway.registry.staging["inventory"] = "http://stg:8080"  # type: ignore[attr-defined]
    assert to_stg in hub.get("/apps/inventory/assets").text
    back = 'href="/hub-env?to=producao&amp;next=/apps/inventory/assets" data-hub-env-switch=""'
    assert back in hub.get("/staging/apps/inventory/assets").text
    assert "data-hub-env-switch" not in hub.get("/").text
    add_role(hub, "Estoque", (1, 0, 0, 0, 0, 0))
    assert "data-hub-env-switch" not in add_user(hub, "ana", ["Estoque"]).get("/apps/inventory").text
