"""The project's SDK and AGENTS.md: suggested by `hub check`, changed only by `hub update --sdk|--setup`."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from hub_cli import check, project, project_update, update
from hub_cli.errors import CliError
from hub_cli.main import main


def wheel(p: Path, body: str) -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("hub_sdk/__init__.py", body)
        z.writestr("hub_sdk-0.dist-info/WHEEL", body * 2)
    return p


@pytest.fixture
def app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A project with the SDK 0.2.0 of an older hub; this CLI is at the hub's version and brings 0.3.0."""
    new = wheel(tmp_path / "cli" / "hub_sdk-0.3.0-py3-none-any.whl", "new")
    monkeypatch.setattr(project, "sdk_wheel", lambda: new)
    monkeypatch.setattr(update, "refresh", lambda force=False: update.load())
    update.save(update.State(hub="https://hub.example", seen=update.own_version()))
    d = tmp_path / "app"
    wheel(d / "vendor" / "hub_sdk-0.2.0-py3-none-any.whl", "old")
    (d / "manifest.json").write_text("{}", encoding="utf-8")
    (d / "uv.lock").write_text("lock", encoding="utf-8")
    (d / "pyproject.toml").write_text(
        '[project]\ndependencies = ["hub-sdk[sql]==0.2.0", "x==0.2.0"]\n'
        '[tool.uv.sources]\nhub-sdk = { path = "vendor/hub_sdk-0.2.0-py3-none-any.whl" }\n', encoding="utf-8")  # fmt: skip
    return d


def test_notices_only_when_the_cli_matches_the_hub(app: Path) -> None:
    sdk, block = project_update.notices(app)
    assert "hub update --sdk" in sdk and "hub update --setup" in block
    update.save(update.State(hub="https://hub.example", seen="9.9.9"))  # an old CLI would suggest going back
    assert len(project_update.notices(app)) == 1


def test_project_without_vendored_sdk_has_no_notice(tmp_path: Path) -> None:
    assert project_update.notices(tmp_path) == []
    (tmp_path / "pyproject.toml").write_text("[tool.uv]\n", encoding="utf-8")
    assert project_update.notices(tmp_path) == []


def test_sdk_is_replaced_and_tests_run(app: Path, monkeypatch: pytest.MonkeyPatch,
                                       capsys: pytest.CaptureFixture[str]) -> None:  # fmt: skip
    uv: list[tuple[str, ...]] = []
    steps = [{"step": "pytest", "ok": True, "seconds": 0.1, "detail": ""}]
    monkeypatch.setattr(project_update, "_uv", lambda _d, *a: uv.append(a))
    monkeypatch.setattr(check, "run", lambda _d, only: steps if only == ["pytest"] else [])
    assert main(["update", "--sdk", "--dir", str(app)]) == 0
    assert [p.name for p in (app / "vendor").iterdir()] == ["hub_sdk-0.3.0-py3-none-any.whl"]
    conf = (app / "pyproject.toml").read_text(encoding="utf-8")
    assert "hub-sdk[sql]==0.3.0" in conf and "x==0.2.0" in conf and "vendor/hub_sdk-0.3.0" in conf
    assert [a[0] for a in uv] == ["lock", "sync"] and not project_update.sdk_outdated(app)
    assert main(["update", "--sdk", "--dir", str(app)]) == 0 and "já é o do hub" in capsys.readouterr().out


def test_failing_tests_are_reported(app: Path, monkeypatch: pytest.MonkeyPatch,
                                    capsys: pytest.CaptureFixture[str]) -> None:  # fmt: skip
    monkeypatch.setattr(project_update, "_uv", lambda _d, *a: None)
    monkeypatch.setattr(check, "run", lambda _d, _o: [{"ok": False, "detail": "1 failed"}])
    assert main(["update", "--sdk", "--dir", str(app), "--json"]) == 1
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is False and "git checkout" in out["message"] and "1 failed" in out["message"]


def test_dependencies_that_do_not_resolve_bring_the_files_back(
    app: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def files() -> dict[str, bytes]:
        return {p.relative_to(app).as_posix(): p.read_bytes() for p in app.rglob("*") if p.is_file()}

    def fail(_d: Path, *_a: str) -> None:
        raise CliError("uv lock: sem solução")

    before = files()
    monkeypatch.setattr(project_update, "_uv", fail)
    with pytest.raises(CliError, match="sem solução"):
        project_update.replace_sdk(app)
    assert files() == before


def test_sdk_refusals(app: Path, tmp_path: Path) -> None:
    with pytest.raises(CliError, match="não usa o SDK"):
        project_update.replace_sdk(tmp_path)
    update.save(update.State())
    with pytest.raises(CliError, match="versão do hub"):
        project_update.replace_sdk(app)


def test_setup_touches_only_its_block(app: Path) -> None:
    md = app / "AGENTS.md"
    md.write_bytes("# Meu app\r\n\r\nRegra é minha.\r\n".encode())
    assert main(["update", "--setup", "--dir", str(app)]) == 0
    once = md.read_bytes()
    assert once.startswith("# Meu app\r\n\r\nRegra é minha.\r\n\r\n<!-- app-hub:updates -->\r\n".encode())
    assert b"\n" not in once.replace(b"\r\n", b"") and project_update.has_block(app)
    md.write_bytes(once.replace(b"Before each commit", b"Sometimes") + b"\r\nFim\r\n")
    project_update.setup(app)
    assert md.read_bytes() == once + b"\r\nFim\r\n"  # the block is refreshed in place


def test_setup_creates_the_file_and_needs_an_app(app: Path, tmp_path: Path) -> None:
    project_update.setup(app)
    assert (app / "AGENTS.md").read_text(encoding="utf-8") == project_update.agents_block()
    with pytest.raises(CliError, match=r"manifest\.json"):
        project_update.setup(tmp_path)


def test_new_projects_are_born_with_the_instructions(tmp_path: Path) -> None:
    project.create(
        "novo", "Novo", "python-fastapi", "sqlite", project.parse_requires(None), tmp_path / "novo"
    )
    assert project_update.has_block(tmp_path / "novo")
