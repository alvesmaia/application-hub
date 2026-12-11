"""deploy_env.py: the deployment repo (file + GitHub vars/secrets) becomes .prod.env, without ever printing a value."""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts" / "deploy_env.py"
spec = importlib.util.spec_from_file_location("deploy_env", SCRIPT)
assert spec is not None and spec.loader is not None
de = importlib.util.module_from_spec(spec)
spec.loader.exec_module(de)

INSTALLED = "HUB_PUBLIC_URL=https://old.example\n# comment kept\nAPP_HUB_APP_DB_PASSWORD=abc123\nHUB_PROJECT=app-hub\n"


def run(
    tmp_path: Path,
    current: str = INSTALLED,
    base: str | None = None,
    gh_vars: dict[str, str] | None = None,
    gh_secrets: dict[str, str] | None = None,
    installed: bool = True,
) -> subprocess.CompletedProcess[str]:
    envf = tmp_path / ".prod.env"
    envf.write_text(current, encoding="utf-8")
    args = [sys.executable, str(SCRIPT), "--env-file", str(envf)]
    if base is not None:
        (tmp_path / "production.env").write_text(base, encoding="utf-8")
        args += ["--base", str(tmp_path / "production.env")]
    if installed:
        args.append("--installed")
    env = {"HUB_VARS_JSON": json.dumps(gh_vars or {}), "HUB_SECRETS_JSON": json.dumps(gh_secrets or {})}
    return subprocess.run(  # noqa: S603
        args, capture_output=True, text=True, env={**env, "SYSTEMROOT": "C:\\Windows"}, check=False
    )


def values(tmp_path: Path) -> dict[str, str]:
    out = de.parse_env((tmp_path / ".prod.env").read_text(encoding="utf-8"), "x")
    return {str(k): str(v) for k, v in out.items()}


def test_repo_file_then_vars_then_secrets_win_in_that_order(tmp_path: Path) -> None:
    r = run(
        tmp_path,
        base="HUB_PUBLIC_URL=https://file.example\nHUB_PUBLIC_DOCS=0\nHUB_TELEMETRY=0\n",
        gh_vars={"HUB_PUBLIC_DOCS": "1", "HUB_TELEMETRY": "1"},
        gh_secrets={"HUB_TELEMETRY": "0"},
    )
    assert r.returncode == 0, r.stderr
    v = values(tmp_path)
    assert v["HUB_PUBLIC_URL"] == "https://file.example"
    assert v["HUB_PUBLIC_DOCS"] == "1" and v["HUB_TELEMETRY"] == "0"


def test_keys_not_in_the_file_stay_and_comments_and_order_are_kept(tmp_path: Path) -> None:
    assert run(tmp_path, gh_vars={"HUB_PUBLIC_URL": "https://new.example"}).returncode == 0
    text = (tmp_path / ".prod.env").read_text(encoding="utf-8")
    assert text.startswith(
        "HUB_PUBLIC_URL=https://new.example\n# comment kept\nAPP_HUB_APP_DB_PASSWORD=abc123\n"
    )


def test_values_never_reach_the_output_only_the_names(tmp_path: Path) -> None:
    r = run(tmp_path, gh_secrets={"HUB_AUDIT_HEAD_TOKEN": "s3cr3t-value"})
    assert r.returncode == 0, r.stderr
    assert "s3cr3t-value" not in r.stdout + r.stderr
    assert "HUB_AUDIT_HEAD_TOKEN" in r.stdout


def test_github_and_organization_secrets_outside_the_hub_prefixes_are_ignored(tmp_path: Path) -> None:
    # toJSON(secrets) brings github_token and any organization secret: none of them may reach the hub container
    r = run(tmp_path, gh_secrets={"github_token": "ghs_x", "NPM_TOKEN": "n", "DEPLOY_HUB_DIR": "/srv"})
    assert r.returncode == 0, r.stderr
    v = values(tmp_path)
    assert not {"github_token", "NPM_TOKEN", "DEPLOY_HUB_DIR"} & v.keys()


def test_unknown_key_in_the_repo_file_is_an_error_naming_it(tmp_path: Path) -> None:
    r = run(tmp_path, base="NPM_TOKEN=x\n")
    assert r.returncode == 2 and "NPM_TOKEN" in r.stderr


@pytest.mark.parametrize("key", ["HUB_AUDIT_HEAD_TOKEN", "APP_HUB_OBJSTORE_PASSWORD", "HUB_USER_SIG_KEY"])
def test_a_secret_in_the_repo_file_is_refused_it_belongs_to_github_secrets(tmp_path: Path, key: str) -> None:
    r = run(tmp_path, base=f"{key}=x\n")
    assert r.returncode == 2 and key in r.stderr and "secret" in r.stderr


def test_changing_an_infrastructure_password_after_install_is_refused(tmp_path: Path) -> None:
    r = run(tmp_path, gh_secrets={"APP_HUB_APP_DB_PASSWORD": "other"})
    assert r.returncode == 2 and "APP_HUB_APP_DB_PASSWORD" in r.stderr and "other" not in r.stderr
    assert values(tmp_path)["APP_HUB_APP_DB_PASSWORD"] == "abc123"  # nothing written


def test_before_the_first_install_the_infrastructure_passwords_may_come_from_github(tmp_path: Path) -> None:
    r = run(tmp_path, gh_secrets={"APP_HUB_APP_DB_PASSWORD": "fromgithub"}, installed=False)
    assert r.returncode == 0, r.stderr
    assert values(tmp_path)["APP_HUB_APP_DB_PASSWORD"] == "fromgithub"


def test_same_value_of_a_protected_key_is_fine(tmp_path: Path) -> None:
    assert (
        run(tmp_path, gh_secrets={"APP_HUB_APP_DB_PASSWORD": "abc123", "HUB_PROJECT": "app-hub"}).returncode
        == 0
    )


@pytest.mark.parametrize("bad", ["ok\n", "a b", "a;rm", "$(x)", "a'b", 'a"b', "a\nb", "~/x", "a`b`"])
def test_values_that_break_the_shell_or_compose_are_refused(tmp_path: Path, bad: str) -> None:
    r = run(tmp_path, gh_secrets={"HUB_AUDIT_HEAD_TOKEN": bad})
    assert r.returncode == 2 and "HUB_AUDIT_HEAD_TOKEN" in r.stderr


def test_nothing_changed_leaves_the_file_untouched(tmp_path: Path) -> None:
    envf = tmp_path / ".prod.env"
    r = run(tmp_path, gh_vars={"HUB_PUBLIC_URL": "https://old.example"})
    assert r.returncode == 0 and "nada mudou" in r.stdout
    assert envf.read_text(encoding="utf-8") == INSTALLED


def test_new_keys_are_appended_under_one_header(tmp_path: Path) -> None:
    run(tmp_path, gh_vars={"HUB_TELEMETRY": "0"})
    run(tmp_path, gh_vars={"HUB_TELEMETRY": "0", "HUB_PUBLIC_DOCS": "0"})
    text = (tmp_path / ".prod.env").read_text(encoding="utf-8")
    assert text.count(de.HEADER) == 1 and text.endswith("HUB_TELEMETRY=0\nHUB_PUBLIC_DOCS=0\n")


def test_missing_prod_env_is_an_error(tmp_path: Path) -> None:
    r = subprocess.run(  # noqa: S603
        [sys.executable, str(SCRIPT), "--env-file", str(tmp_path / "none.env")],
        capture_output=True,
        text=True,
    )
    assert r.returncode == 2 and "none.env" in r.stderr
