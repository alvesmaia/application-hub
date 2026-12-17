"""Apply (restart) after a variable change: per app × environment, never against a missing container.

Fake engine only (`test_f5b.FD`): nothing here touches a real container."""

from __future__ import annotations

from typing import Any

import test_f5b as f5b
from fastapi.testclient import TestClient
from test_f5b import FD, JSON, base_attrs, pcall

hub, fake = f5b.hub, f5b.fake  # the fake-engine fixtures

PROD, STG = "app-hub-app-inventory", "app-hub-app-inventory__staging"


def bind(c: TestClient, name: str, *envs: str) -> None:
    body = {
        "name": name,
        "value": "v1",
        "kind": "publica",
        "bindings": [{"app": "inventory", "env": e} for e in envs],
    }
    assert c.post("/api/admin/env", headers=JSON, json=body).status_code in (200, 201)


def pending(c: TestClient) -> dict[str, Any]:
    return pcall(c, c.app.state.admin.cfg.pending_restart)  # type: ignore[attr-defined]


def creates(fd: FD) -> list[str]:
    return [x[1] for x in fd.calls if x[0] == "create"]


def apply(c: TestClient, env: str) -> Any:
    return c.post(f"/api/ops/runtime/inventory/apply?env={env}", headers=JSON)


def test_staging_only_app_applies_to_staging_and_never_creates_production(hub: TestClient, fake: FD) -> None:
    del fake.cs[PROD]
    fake.add(STG, base_attrs())
    bind(hub, "FOO", "staging")
    assert set(pending(hub)["inventory"]) == {"staging"}  # production untouched: nothing pending there
    r = apply(hub, "producao")
    assert r.status_code == 409 and "não existe" in r.json()["error"]
    assert creates(fake) == []  # no container was created or recreated
    r = apply(hub, "staging")
    assert r.status_code == 200, r.text
    assert creates(fake) == [f"{STG}__new"] and "inventory" not in pending(hub)


def test_app_in_two_environments_clears_only_the_applied_one(hub: TestClient, fake: FD) -> None:
    fake.add(STG, base_attrs())
    bind(hub, "FOO", "producao", "staging")
    assert set(pending(hub)["inventory"]) == {"producao", "staging"}
    containers = hub.get("/admin/runtime").text  # each row's menu applies to its own environment
    assert 'data-ops-apply="inventory" data-env="staging"' in containers
    assert 'data-ops-apply="inventory" data-env="producao"' in containers
    assert apply(hub, "staging").status_code == 200
    assert set(pending(hub)["inventory"]) == {"producao"}
    assert apply(hub, "producao").status_code == 200
    assert "inventory" not in pending(hub)


def test_without_any_container_nothing_starts_and_pending_stays(hub: TestClient, fake: FD) -> None:
    del fake.cs[PROD]
    bind(hub, "FOO", "producao")
    r = apply(hub, "producao")
    assert r.status_code == 409 and PROD in r.json()["error"]
    assert creates(fake) == [] and set(pending(hub)["inventory"]) == {"producao"}


def test_failed_apply_keeps_pending(hub: TestClient, fake: FD) -> None:
    bind(hub, "FOO", "producao")
    fake.images.get = lambda ref: (_ for _ in ()).throw(KeyError(ref))  # type: ignore[method-assign]
    assert apply(hub, "producao").status_code >= 400
    assert set(pending(hub)["inventory"]) == {"producao"}


def test_variables_page_lists_each_target_and_its_container(hub: TestClient, fake: FD) -> None:
    bind(hub, "FOO", "producao", "staging")  # staging has no container
    page = hub.get("/admin/env").text
    assert 'data-ops-apply="inventory" data-env="producao"' in page and PROD in page
    assert 'data-ops-apply="inventory" data-env="staging"' not in page  # nothing to restart there
    assert (
        'data-apply-target="inventory|staging"' not in page and "sem container" not in page
    )  # not even listed


def test_legacy_pending_without_environment_counts_for_both(hub: TestClient, fake: FD) -> None:
    async def legacy() -> None:
        async with hub.app.state.admin.cfg.s.locked(True) as d:  # type: ignore[attr-defined]
            d["pending_restart"] = {"inventory": {"since": 1, "vars": ["FOO"]}}

    pcall(hub, legacy)
    assert set(pending(hub)["inventory"]) == {"producao", "staging"}
    assert apply(hub, "producao").status_code == 200
    assert set(pending(hub)["inventory"]) == {"staging"}
