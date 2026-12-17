"""Restart-pending panel: only environments with a running container are listed (nothing to restart otherwise;
the new values enter at the next deploy), and an app with none of them leaves the panel."""

from __future__ import annotations

from hub.admin.pending import apply_rows

APPS = [{"id": "inventory", "name": "App Inventory"}, {"id": "collector", "name": "App Collector"}]
PENDING = {
    "inventory": {"producao": {"since": 1, "vars": ["A"]}, "staging": {"since": 1, "vars": ["A"]}},
    "collector": {"producao": {"since": 1, "vars": ["B"]}},
}


def _name(app: str, env: str) -> str:
    return f"app-hub-app-{app}" + ("__staging" if env == "staging" else "")


def test_only_live_containers_are_listed() -> None:
    rows = apply_rows(PENDING, APPS, {"app-hub-app-inventory"}, _name)
    assert [r["id"] for r in rows] == ["inventory"]
    assert [t["env"] for t in rows[0]["targets"]] == ["producao"]


def test_no_live_container_means_no_panel() -> None:
    assert apply_rows(PENDING, APPS, set(), _name) == []


def test_every_live_environment_is_kept() -> None:
    live = {"app-hub-app-inventory", "app-hub-app-inventory__staging", "app-hub-app-collector"}
    rows = apply_rows(PENDING, APPS, live, _name)
    assert {r["id"]: len(r["targets"]) for r in rows} == {"inventory": 2, "collector": 1}
