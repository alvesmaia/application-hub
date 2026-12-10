"""Every app × environment has a broker token and the broker address, even with no connection bound: approval
attachments and e-mail go through the broker for any app. The connections list variable only exists while
something is bound."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any, cast

import pytest
from admin_helper import make_hub
from fastapi.testclient import TestClient
from test_connections import S3, broker_for
from test_ops_preview import XH, manifest_pkg

from hub.admin.config import APP_ENVS


@pytest.fixture
def hub(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    with make_hub(tmp_path, monkeypatch) as c:  # runs the lifespan (boot syncs)
        yield c


def env_of(hub: TestClient) -> dict[str, dict[str, Any]]:
    assert hub.portal is not None
    return {v["name"]: v for v in hub.portal.call(hub.app.state.admin.cfg.read)["env"]}  # type: ignore[attr-defined]


def apps_of(hub: TestClient) -> list[str]:
    return list(cast(list[str], hub.app.state.admin.apps))  # type: ignore[attr-defined]


def test_boot_gives_every_app_and_environment_a_token_and_the_broker_address(hub: TestClient) -> None:
    env = env_of(hub)
    pairs = [{"app": a, "env": e} for a in apps_of(hub) for e, _ in APP_ENVS]
    assert pairs
    for p in pairs:
        tok = env[f"HUB_STORAGE_TOKEN_{p['app'].upper()}_{p['env'].upper()}"]
        assert tok["managed"] and tok["inject_as"] == "HUB_STORAGE_TOKEN" and tok["bindings"] == [p]
        assert len(tok["value"]) >= 32
    url = env["HUB_STORAGE_URL"]
    assert url["value"] == "http://hub-web:8081"
    assert sorted(url["bindings"], key=str) == sorted(pairs, key=str)
    assert not any(n.startswith("HUB_CONNECTIONS_") for n in env)  # nothing bound, no list


def test_unbound_token_is_accepted_by_the_broker_with_an_empty_list(hub: TestClient) -> None:
    tok = env_of(hub)["HUB_STORAGE_TOKEN_SERVICEDESK_PRODUCAO"]["value"]
    r = broker_for(hub).get("/_hub/storage", headers={"authorization": f"Bearer {tok}"})
    assert r.status_code == 200
    assert r.json() == {"app": "servicedesk", "env": "producao", "connections": []}


def test_unbinding_keeps_the_token_and_drops_only_the_list(hub: TestClient) -> None:
    before = env_of(hub)["HUB_STORAGE_TOKEN_INVENTORY_PRODUCAO"]["value"]
    assert hub.post("/api/admin/connections", json=S3).status_code < 300
    assert env_of(hub)["HUB_CONNECTIONS_INVENTORY_PRODUCAO"]["value"] == "docs-s3=s3"
    hub.put("/api/admin/connections/docs-s3/bindings", json={"bindings": []})
    env = env_of(hub)
    assert "HUB_CONNECTIONS_INVENTORY_PRODUCAO" not in env
    assert env["HUB_STORAGE_TOKEN_INVENTORY_PRODUCAO"]["value"] == before  # the app keeps working
    assert "HUB_STORAGE_URL" in env


def test_a_new_app_registered_by_a_deployment_gets_its_token(hub: TestClient) -> None:
    hub.post("/api/ops/packages?wait=true", files={"package": ("p.hubapp", manifest_pkg())},
             data={"env": "staging"}, headers=XH)  # fmt: skip  # the image is absent: registered, then it fails
    assert "novoapp" in apps_of(hub)
    env = env_of(hub)
    assert "HUB_STORAGE_TOKEN_NOVOAPP_STAGING" in env and "HUB_STORAGE_TOKEN_NOVOAPP_PRODUCAO" in env
    assert {"app": "novoapp", "env": "staging"} in env["HUB_STORAGE_URL"]["bindings"]
