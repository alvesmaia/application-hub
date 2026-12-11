"""deploy-template/: the deployment repo a company copies; its pieces must match the hub's scripts."""

import importlib.util
import re
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
TPL = ROOT / "deploy-template"
spec = importlib.util.spec_from_file_location("deploy_env", ROOT / "scripts" / "deploy_env.py")
assert spec is not None and spec.loader is not None
de = importlib.util.module_from_spec(spec)
spec.loader.exec_module(de)


def workflow() -> Any:  # parsed YAML: nested dicts/lists, checked by each test
    return yaml.safe_load((TPL / ".github/workflows/deploy-hub.yml").read_text(encoding="utf-8"))


def test_pinned_version_is_a_release_tag_that_ships_deploy_sh() -> None:
    m = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)", (TPL / "hub-version").read_text(encoding="utf-8").strip())
    assert m, "hub-version: esperado vX.Y.Z"
    assert tuple(map(int, m.groups())) >= (0, 28, 0)  # deploy.sh exists from 0.28.0 on


@pytest.mark.parametrize("env_file", sorted((TPL / "environments").glob("*.env")), ids=lambda p: p.name)
def test_environment_files_are_accepted_and_hold_no_secret(env_file: Path) -> None:
    assert de.from_file(env_file)  # raises on an unknown key or a secret-looking one


def test_workflow_runs_the_hubs_deploy_script_with_the_environment_file() -> None:
    steps = workflow()["jobs"]["deploy"]["steps"]
    assert isinstance(steps, list)
    run = steps[-1]["run"]
    assert 'bash "$HUB_DIR/platform-py/scripts/deploy.sh"' in run
    assert '--base "$GITHUB_WORKSPACE/environments/$ENVIRONMENT.env"' in run
    assert (ROOT / "scripts" / "deploy.sh").is_file()


def test_workflow_passes_secrets_only_through_the_environment_never_inline_in_scripts() -> None:
    text = (TPL / ".github/workflows/deploy-hub.yml").read_text(encoding="utf-8")
    for line in text.splitlines():
        if "secrets" in line and "${{" in line:
            assert line.strip().startswith("HUB_SECRETS_JSON:"), line


def test_workflow_manual_run_and_push_on_config_or_version() -> None:
    on = workflow()[True]  # YAML 1.1 reads the `on` key as True
    assert "workflow_dispatch" in on
    paths = on["push"]["paths"]
    assert isinstance(paths, list)
    assert "hub-version" in paths and "environments/**" in paths
