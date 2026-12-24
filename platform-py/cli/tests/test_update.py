"""The CLI follows the connected hub's version: state, install beside the others, delegation, `hub update`."""

from __future__ import annotations

import json
import os
import sys
import time
from dataclasses import replace
from pathlib import Path

import httpx
import pytest

from hub_cli import auth, launch, net, update
from hub_cli.main import main

HUB = "https://hub.example"
NEW = "9.1.0"


class FakeHub:
    def __init__(self) -> None:
        self.version, self.status, self.asked = NEW, 200, 0

    def answer(self, r: httpx.Request) -> httpx.Response:
        self.asked += 1
        assert str(r.url) == f"{HUB}/healthz" and "authorization" not in r.headers
        return httpx.Response(self.status, json={"status": "ok", "version": self.version})


@pytest.fixture
def hub(monkeypatch: pytest.MonkeyPatch) -> FakeHub:
    h = FakeHub()
    monkeypatch.setattr(net, "client", lambda **_kw: httpx.Client(transport=httpx.MockTransport(h.answer)))
    monkeypatch.setattr(update, "enabled", lambda: True)
    auth.save_login({"hub": HUB, "token": "t"})
    return h


def put(version: str) -> None:
    update.exe(version).parent.mkdir(parents=True, exist_ok=True)
    update.exe(version).touch()
    update._marker(version).touch()


@pytest.fixture
def installs(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    done: list[tuple[str, str]] = []

    def fake(hub: str, version: str) -> str:
        done.append((hub, version))
        put(version)
        return ""

    monkeypatch.setattr(update, "install", fake)
    return done


def test_checks_once_an_hour_and_uses_the_hub_version(hub: FakeHub, installs: list[tuple[str, str]],
                                                      capsys: pytest.CaptureFixture[str]) -> None:  # fmt: skip
    st = update.apply(update.refresh())
    assert installs == [(HUB, NEW)] and update.current(st) == NEW
    out = capsys.readouterr()
    assert out.out == "" and f"→ {NEW}" in out.err  # stdout stays clean for --json
    update.apply(update.refresh())
    assert hub.asked == 1 and len(installs) == 1
    update.save(replace(update.load(), next_check=0.0))
    update.refresh()
    assert hub.asked == 2


def test_no_login_never_asks(hub: FakeHub, monkeypatch: pytest.MonkeyPatch) -> None:
    auth.cred_path().unlink()
    monkeypatch.setenv("HUB_URL", HUB)  # a variable is not a login: no code is taken from there
    assert update.refresh() == update.State() and hub.asked == 0


@pytest.mark.parametrize(("status", "version"), [(503, NEW), (200, "../evil"), (200, "")])
def test_hub_without_a_valid_version_changes_nothing(hub: FakeHub, status: int, version: str) -> None:
    hub.status, hub.version = status, version
    st = update.apply(update.refresh())
    assert update.current(st) == update.own_version() and st.next_check < time.time() + update.CHECK_EVERY


def test_plain_http_hub_is_refused(hub: FakeHub) -> None:
    auth.save_login({"hub": "http://hub.example", "token": "t"})
    assert update.refresh().seen == "" and hub.asked == 0


def test_failed_install_keeps_the_version_and_waits(hub: FakeHub, monkeypatch: pytest.MonkeyPatch,
                                                   capsys: pytest.CaptureFixture[str]) -> None:  # fmt: skip
    tries: list[str] = []
    monkeypatch.setattr(update, "install", lambda _h, v: tries.append(v) or "sem rede")
    st = update.apply(update.refresh())
    assert update.current(st) == update.own_version() and "sem rede" in capsys.readouterr().err
    update.apply(update.refresh())
    assert tries == [NEW]


def test_off_keeps_the_version_until_asked(hub: FakeHub, installs: list[tuple[str, str]],
                                           capsys: pytest.CaptureFixture[str]) -> None:  # fmt: skip
    assert main(["update", "--auto", "off"]) == 0
    assert update.current(update.apply(update.refresh())) == update.own_version() and not installs
    assert main(["update", "--json"]) == 0 and installs
    assert json.loads(capsys.readouterr().out.splitlines()[-1])["cli"] == NEW
    assert update.load().auto is False


def test_another_hub_starts_over(hub: FakeHub, installs: list[tuple[str, str]]) -> None:
    update.save(
        update.State(auto=False, hub="https://old.example", seen="1.0.0", use="1.0.0", next_check=9e12)
    )
    st = update.refresh()
    assert (st.hub, st.seen, st.use, st.auto) == (HUB, NEW, "", False)


def test_rejected_version_is_not_picked_again(hub: FakeHub, installs: list[tuple[str, str]]) -> None:
    update.apply(update.refresh())
    update.reject(NEW, update.own_version())
    assert update.current(update.apply(update.refresh())) == update.own_version()
    hub.version = "9.1.1"
    assert update.current(update.apply(update.refresh(force=True))) == "9.1.1"


def test_damaged_state_is_the_default() -> None:
    update.save(update.State())
    update.state_path().write_text("[1", encoding="utf-8")
    assert update.load() == update.State()


def test_install_runs_uv_on_the_hub_index_and_checks_the_version(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[list[str]] = []
    dirs: set[str] = set()
    answer = {"version": NEW}

    def fake(cmd: list[str], env: dict[str, str]) -> tuple[bool, str]:
        seen.append(cmd)
        dirs.add(env["UV_TOOL_DIR"])
        if "--version" in cmd:
            return True, f"hub-cli 0.2.0 (hub {answer['version']}, hub-sdk 0.2.0)"
        update.exe(NEW).parent.mkdir(parents=True, exist_ok=True)
        update.exe(NEW).touch()
        return "--native-tls" in cmd, "certificado"

    monkeypatch.setattr(update.shutil, "which", lambda _n: "uv")
    monkeypatch.setattr(update, "_run", fake)
    answer["version"] = "1.0.0"
    assert "outra versão" in update.install(HUB, NEW) and not update.installed(NEW)
    answer["version"] = NEW
    assert update.install(HUB, NEW) == "" and update.installed(NEW)
    assert seen[0][-2:] == ["--index", f"{HUB}/dev/cli/simple/"] and dirs == {
        str(update.root() / NEW / "tools")
    }
    n = len(seen)
    assert update.install(HUB, NEW) == "" and len(seen) == n  # already there
    assert not list(update.root().glob("*.lock"))


def test_install_refusals(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(update.shutil, "which", lambda _n: None)
    assert "uv não encontrado" in update.install(HUB, NEW)
    monkeypatch.setattr(update.shutil, "which", lambda _n: "uv")
    update.root().mkdir(parents=True)
    lock = update.root() / f"{NEW}.lock"
    lock.touch()
    assert "em andamento" in update.install(HUB, NEW)
    os.utime(lock, (0, 0))  # left by a killed install
    monkeypatch.setattr(update, "_install", lambda *_a: "")
    assert update.install(HUB, NEW) == ""


def test_run_reports_failure() -> None:
    update.root().mkdir(parents=True)
    env = dict(os.environ)
    assert update._run([sys.executable, "-c", "print('oi')"], env) == (True, "oi")
    assert update._run([sys.executable, "-c", "import sys; sys.exit('ruim')"], env) == (False, "ruim")
    assert update._run([str(update.root() / "nada")], env)[0] is False


def test_prune_only_unused_versions() -> None:
    for v in ("1.0.0", "2.0.0", "3.0.0"):
        put(v)
    for v in ("1.0.0", "2.0.0"):
        os.utime(update._marker(v), (0, 0))
    update.prune({"2.0.0"})
    assert sorted(p.name for p in update.root().iterdir()) == ["2.0.0", "3.0.0"]


def test_disabled_in_ci_and_from_the_repository(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CI", raising=False)
    assert not update.enabled()  # the tests run on the editable install
    monkeypatch.setattr(update, "_editable", lambda: False)
    assert update.enabled()
    monkeypatch.setenv("CI", "true")
    assert not update.enabled()


@pytest.mark.parametrize(("argv", "version", "here"), [
    (["check"], NEW, False),
    (["update"], NEW, True),
    (["update", "--auto", "off"], NEW, True),
    (["update", "--sdk"], NEW, False),
    (["update", "--sdk"], "0.46.1", True),  # that version has no `hub update`
])  # fmt: skip
def test_who_runs_the_command(argv: list[str], version: str, here: bool) -> None:
    assert launch.stays_here(argv, version) is here


def test_dispatch_picks_once(
    hub: FakeHub, installs: list[tuple[str, str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    ran: list[tuple[list[str], str]] = []
    monkeypatch.setattr(launch, "delegate", lambda a, v: ran.append((a, v)) or 7)
    monkeypatch.setattr(launch, "main", lambda a: ran.append((a, "own")) or 0)
    assert launch.dispatch(["check"]) == 7
    monkeypatch.setenv(launch.DELEGATED, "1")
    assert launch.dispatch(["check"]) == 0 and launch.DELEGATED not in os.environ
    assert ran == [(["check"], NEW), (["check"], "own")]


@pytest.mark.skipif(os.name != "nt", reason="POSIX replaces the process")
def test_delegate_passes_arguments_and_exit_code(monkeypatch: pytest.MonkeyPatch) -> None:
    code = "import os,sys; sys.exit(int(sys.argv[1]) + int(os.environ['HUB_CLI_DELEGATED']))"
    monkeypatch.setattr(launch, "command", lambda _v: [sys.executable, "-c", code])
    assert launch.delegate(["4"], NEW) == 5


def test_command_line_of_each_version() -> None:
    assert launch.command(update.own_version())[-2:] == ["-m", "hub_cli"]
    assert launch.command(NEW) == [str(update.exe(NEW))]


def test_update_check_and_errors(hub: FakeHub, tmp_path: Path, capsys: pytest.CaptureFixture[str],
                                 monkeypatch: pytest.MonkeyPatch) -> None:  # fmt: skip
    def status() -> str:
        assert main(["update", "--check", "--dir", str(tmp_path)]) == 0
        return capsys.readouterr().out

    assert f"hub {NEW}: rode `hub update`" in status()
    hub.version = update.own_version()
    assert "igual ao hub" in status()
    hub.status = 503
    update.save(update.State(hub=HUB))
    assert "não informou" in status() and main(["update"]) == 4
    auth.cred_path().unlink()
    update.save(update.State())
    assert "nenhum hub conectado" in status() and main(["update"]) == 2
    monkeypatch.setattr(update, "enabled", lambda: False)
    assert main(["update"]) == 2
