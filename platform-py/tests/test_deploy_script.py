"""deploy.sh: first run installs, a rerun with nothing new does nothing, a change goes through hub_update.py."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BASH = shutil.which("bash")
GIT = shutil.which("git")
pytestmark = pytest.mark.skipif(BASH is None or GIT is None, reason="bash/git not available")

# install.sh --config-only writes a .prod.env like the real one; any other run only records itself
FAKE_INSTALL = """
echo "install $*" >> "$FAKE_LOG"
case " $* " in *" --config-only "*) printf 'HUB_PROJECT=app-hub-x\\nAPP_HUB_APP_DB_PASSWORD=gen\\n' > .prod.env ;;
  *) mkdir -p .secrets && echo k > .secrets/master.key && touch "$FAKE_UP" ;; esac
"""
FAKE_UPDATE = (
    'import sys, os; open(os.environ["FAKE_LOG"], "a").write("update " + " ".join(sys.argv[1:]) + "\\n")\n'
)
# `docker inspect <proj>-web` answers only after the fake install brought the stack up
FAKE_DOCKER = '#!/bin/sh\n[ "$1" = inspect ] && [ -f "$FAKE_UP" ] && exit 0; exit 1\n'


@pytest.fixture
def stack(tmp_path: Path) -> Path:
    py = tmp_path / "platform-py"
    (py / "scripts").mkdir(parents=True)
    for f in ("deploy.sh", "deploy_env.py"):
        shutil.copy(ROOT / "scripts" / f, py / "scripts" / f)
    (py / "scripts" / "install.sh").write_text(FAKE_INSTALL, encoding="utf-8", newline="\n")
    (py / "scripts" / "hub_update.py").write_text(FAKE_UPDATE, encoding="utf-8")
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    (bin_ / "docker").write_text(FAKE_DOCKER, encoding="utf-8", newline="\n")
    # this interpreter as python3 (on Windows, python3 on the PATH may be the Store alias)
    py3 = Path(sys.executable).as_posix()
    (bin_ / "python3").write_text(f'#!/bin/sh\nexec "{py3}" "$@"\n', encoding="utf-8", newline="\n")
    for f in bin_.iterdir():
        f.chmod(0o755)
    git = [GIT or "git", "-C", str(tmp_path), "-c", "user.email=t@t", "-c", "user.name=t"]
    subprocess.run([*git, "init", "-q"], check=True)  # noqa: S603
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "v1"], check=True)  # noqa: S603
    return tmp_path


def deploy(
    stack: Path, gh_vars: dict[str, str] | None = None
) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    log = stack / "log.txt"
    log.write_text("", encoding="utf-8")
    env = {
        "PATH": f"{stack / 'bin'}{os.pathsep}{os.environ['PATH']}",
        "FAKE_LOG": log.as_posix(),
        "FAKE_UP": (stack / "up").as_posix(),
        "HUB_VARS_JSON": json.dumps(gh_vars or {}),
        "SYSTEMROOT": "C:\\Windows",
    }
    script = "platform-py/scripts/deploy.sh"
    args = [BASH or "bash", script, "--base", "", "--", "--project", "app-hub-x", "--port", "8097"]
    r = subprocess.run(args, cwd=stack, capture_output=True, text=True, env=env, check=False)  # noqa: S603
    return r, log.read_text(encoding="utf-8").splitlines()


def test_first_run_writes_the_config_then_installs_with_the_same_options(stack: Path) -> None:
    r, log = deploy(stack, {"HUB_PUBLIC_URL": "https://hub.example"})
    assert r.returncode == 0, r.stdout + r.stderr
    assert log == [
        "install --config-only --yes --project app-hub-x --port 8097",
        "install --yes --project app-hub-x --port 8097",
    ]
    assert "HUB_PUBLIC_URL=https://hub.example" in (stack / "platform-py/.prod.env").read_text(
        encoding="utf-8"
    )


def test_rerun_with_nothing_new_does_nothing(stack: Path) -> None:
    deploy(stack)
    r, log = deploy(stack)
    assert r.returncode == 0 and log == [] and "nada mudou" in r.stdout


def test_a_changed_variable_updates_without_downtime(stack: Path) -> None:
    deploy(stack)
    r, log = deploy(stack, {"HUB_TELEMETRY": "0"})
    assert r.returncode == 0, r.stdout + r.stderr
    assert log == ["update --build --config --project app-hub-x"]


def test_a_new_hub_version_updates(stack: Path) -> None:
    deploy(stack)
    git = [GIT or "git", "-C", str(stack), "-c", "user.email=t@t", "-c", "user.name=t"]
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "v2"], check=True)  # noqa: S603
    assert deploy(stack)[1] == ["update --build --config --project app-hub-x"]


def test_refused_configuration_stops_before_touching_the_stack(stack: Path) -> None:
    deploy(stack)
    r, log = deploy(stack, {"APP_HUB_APP_DB_PASSWORD": "other"})
    assert r.returncode == 2 and log == []


def test_a_hub_installed_by_hand_is_updated_on_the_first_deploy(stack: Path) -> None:
    py = stack / "platform-py"
    (py / ".prod.env").write_text("HUB_PROJECT=app-hub-x\n", encoding="utf-8")
    (py / ".secrets").mkdir()
    (py / ".secrets/master.key").write_text("k", encoding="utf-8")
    (stack / "up").touch()
    assert deploy(stack)[1] == ["update --build --config --project app-hub-x"]
