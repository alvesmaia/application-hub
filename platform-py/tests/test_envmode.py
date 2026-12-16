"""Environment mode (user menu "Env: Produção|Staging"): who has it, which apps exist in each environment, app links."""

import json
from pathlib import Path

from hub.gateway.envmode import app_href, env_mode, existing, filter_mode, in_mode
from hub.gateway.registry import AppEntry, Registry

EDIT = ["acessar_aplicacoes", "editar_configuracoes"]


def test_mode_needs_cookie_and_permission() -> None:
    assert env_mode({"hub_env": "staging"}, EDIT) == "staging"
    assert env_mode({}, EDIT) == "producao"
    assert env_mode({"hub_env": "staging"}, ["acessar_aplicacoes"]) == "producao"  # old cookie, no permission
    assert env_mode({"hub_env": "x"}, EDIT) == "producao"


def test_app_href_follows_the_mode() -> None:
    assert app_href("inventory", "producao") == "/apps/inventory"
    assert app_href("inventory", "staging") == "/staging/apps/inventory"
    assert app_href("inventory", "staging", "/assets") == "/staging/apps/inventory/assets"


def _deploy(app: str, env: str, status: str = "Implantado") -> dict[str, object]:
    return {"id": hash((app, env)) % 1000, "app": app, "env": env, "status": status, "version": "1.0.0"}


def _data(tmp_path: Path, deployments: list[dict[str, object]], dynamic: list[str]) -> Path:
    (tmp_path / "ops.json").write_text(json.dumps({"deployments": deployments}), encoding="utf-8")
    (tmp_path / "apps.dynamic.json").write_text(json.dumps([{"id": a} for a in dynamic]), encoding="utf-8")
    return tmp_path


def test_existing_per_environment(tmp_path: Path) -> None:
    reg = Registry([AppEntry(a, a, f"http://{a}") for a in ("seeded", "seeded_stg", "dyn", "dyn_stg_only")])
    data = _data(
        tmp_path,
        [
            _deploy("seeded_stg", "Staging"),  # sample app first deployed to staging: still in production
            _deploy("dyn", "Produção"),
            _deploy("dyn_stg_only", "Staging"),
            _deploy("dyn_stg_only", "Produção", "Falhou"),
        ],
        dynamic=["dyn", "dyn_stg_only"],
    )
    assert existing(data, reg, "producao") == {"seeded", "seeded_stg", "dyn"}
    assert existing(data, reg, "staging") == {"seeded_stg", "dyn_stg_only"}


def test_existing_without_files(tmp_path: Path) -> None:
    reg = Registry([AppEntry("a", "a", "http://a")])
    assert existing(tmp_path, reg, "producao") == {"a"}
    assert existing(tmp_path, reg, "staging") == set()


def test_filter_of_connections_and_variables() -> None:
    assert filter_mode({"hub_env": "staging"}, EDIT) == "staging"
    assert filter_mode({}, EDIT) == "producao"
    assert filter_mode({"hub_env": "staging"}, ["gerenciar_variaveis"]) is None  # no mode: no filter
    prod, stg = [{"app": "a", "env": "producao"}], [{"app": "a", "env": "staging"}]
    assert in_mode(prod, "producao") and not in_mode(prod, "staging")
    assert in_mode(stg + prod, "staging") and in_mode([], "staging") and in_mode(stg, None)
