"""`hub project create` starts a git repository with a first commit (no remote: that is the user's choice)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from hub_cli import project
from hub_cli.main import main

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")


@pytest.fixture
def wheel(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    w = tmp_path / "hub_sdk-1.0.0-py3-none-any.whl"
    w.write_bytes(b"PK")
    monkeypatch.setattr(project, "sdk_wheel", lambda: w)
    for var in ("GIT_AUTHOR_NAME", "GIT_COMMITTER_NAME"):
        monkeypatch.setenv(var, "Dev")
    for var in ("GIT_AUTHOR_EMAIL", "GIT_COMMITTER_EMAIL"):
        monkeypatch.setenv(var, "dev@example.test")
    return w


def _create(d: Path, capsys: pytest.CaptureFixture[str]) -> str:
    assert main(["project", "create", "estoque", "--dir", str(d), "--yes", "--json"]) == 0
    return str(json.loads(capsys.readouterr().out)["git"])


def _git(d: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(d), *args], capture_output=True, text=True, check=True).stdout  # noqa: S603, S607


def test_create_inits_repo_with_first_commit(
    tmp_path: Path, wheel: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    d = tmp_path / "estoque"
    assert _create(d, capsys) == "commit"
    assert _git(d, "log", "--oneline").count("\n") == 1
    assert _git(d, "status", "--porcelain") == ""
    assert _git(d, "remote") == ""  # never a remote: creating one is the user's decision


def test_create_inside_existing_repo_does_not_nest(
    tmp_path: Path, wheel: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _git(tmp_path, "init", "-q")
    d = tmp_path / "estoque"
    assert _create(d, capsys) == "existing"
    assert not (d / ".git").exists()


def test_create_without_git_skips(
    tmp_path: Path, wheel: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(project.shutil, "which", lambda _c: None)
    d = tmp_path / "estoque"
    assert _create(d, capsys) == "skipped"
    assert not (d / ".git").exists()


def test_create_without_git_identity_keeps_repo(
    tmp_path: Path, wheel: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for var in ("GIT_AUTHOR_NAME", "GIT_COMMITTER_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_EMAIL"):
        monkeypatch.delenv(var)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "none"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("HOME", str(tmp_path))
    d = tmp_path / "estoque"
    assert _create(d, capsys) in {"init", "commit"}  # some git builds infer an identity from the host
    assert (d / ".git").is_dir()
