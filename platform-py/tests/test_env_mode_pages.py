"""The user's environment mode on the hub's screens: Applications and Home show only the apps of that environment,
linked there, with that environment's version; Home's status widget is production only."""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from admin_helper import APPS, add_role, add_user, deployed_in, make_hub
from fastapi.testclient import TestClient

from hub.admin import pending as pend
from hub.ops.runtime import container_name


@pytest.fixture
def hub(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    with make_hub(tmp_path, monkeypatch) as c:
        deployed_in(c, "inventory")
        yield c


def staging(c: TestClient) -> dict[str, str]:
    return {"cookie": f"{c.headers['cookie']}; hub_env=staging"}


def cards(html: str) -> list[str]:
    return [str(m) for m in re.findall(r'class="app-card" data-app="([^"]+)"', html)]


def test_applications_in_production_list_every_app(hub: TestClient) -> None:
    html = hub.get("/applications").text
    assert sorted(cards(html)) == sorted(APPS)
    assert 'href="/apps/inventory"' in html and "/staging/apps/" not in html


def test_applications_in_staging_list_only_staging_apps_linked_there(hub: TestClient) -> None:
    html = hub.get("/applications", headers=staging(hub)).text
    assert cards(html) == ["inventory"]
    assert 'href="/staging/apps/inventory"' in html and "v9.9.9" in html


def test_home_in_staging_hides_status_and_other_environment_recents(hub: TestClient) -> None:
    hub.get("/apps/inventory")
    hub.get("/apps/suppliers")
    prod = hub.get("/").text
    assert 'data-widget="status"' in prod and 'href="/apps/suppliers"' in prod
    stg = hub.get("/", headers=staging(hub)).text
    assert 'data-widget="status"' not in stg
    assert 'href="/staging/apps/inventory"' in stg and "/apps/suppliers" not in stg


def _var(c: TestClient, name: str, envs: list[str]) -> None:
    binds = [{"app": "inventory", "env": e} for e in envs]
    r = c.post("/api/admin/env", json={"name": name, "value": "v", "kind": "publica", "bindings": binds})
    assert r.status_code < 300, r.text


def test_variables_page_follows_the_mode_api_and_pending_do_not(
    hub: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def live(_state: object) -> set[str]:  # the pending panel lists only running containers
        return {container_name("inventory", "producao")}

    monkeypatch.setattr(pend, "live_names", live)
    _var(hub, "ONLY_PROD", ["producao"])
    _var(hub, "ONLY_STG", ["staging"])
    _var(hub, "BOTH", ["producao", "staging"])
    _var(hub, "UNBOUND", [])
    prod = hub.get("/admin/env").text
    assert "ONLY_PROD" in prod and "ONLY_STG" not in prod and "BOTH" in prod and "UNBOUND" in prod
    stg = hub.get("/admin/env", headers=staging(hub)).text
    assert "ONLY_STG" in stg and "ONLY_PROD" not in stg and "BOTH" in stg and "UNBOUND" in stg
    assert 'data-apply-target="inventory|producao"' in stg  # the pending panel is never filtered
    names = {v["name"] for v in hub.get("/api/admin/env", headers=staging(hub)).json()}
    assert {"ONLY_PROD", "ONLY_STG"} <= names  # the API has no mode


def test_whoever_manages_variables_without_staging_sees_everything(hub: TestClient) -> None:
    _var(hub, "ONLY_PROD", ["producao"])
    _var(hub, "ONLY_STG", ["staging"])
    add_role(hub, "Vars", (1, 0, 0, 0, 1, 0))
    html = add_user(hub, "vera", ["Vars"]).get("/admin/env").text
    assert "ONLY_PROD" in html and "ONLY_STG" in html and "data-hub-env-menu" not in html
