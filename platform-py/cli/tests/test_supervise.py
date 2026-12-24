"""`hub dev` left open: restarts on a new version only in an idle moment, and goes back when it does not come up."""

from __future__ import annotations

import asyncio
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest

from hub_cli import activity, dev, supervise, update

SERVE = "import socket,sys,time; s=socket.create_server(('127.0.0.1', int(sys.argv[1]))); time.sleep(60)"
BROKEN = "import sys; sys.exit(1)"
ENDS = "import time; time.sleep(0.5); raise SystemExit(3)"


@pytest.fixture
def versions(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    code: dict[str, str] = {}
    monkeypatch.setattr(supervise, "command", lambda v: [sys.executable, "-c", code[v]])
    monkeypatch.setattr(supervise, "START_TIMEOUT", 20.0)
    return code


def test_switches_to_the_new_version(versions: dict[str, str]) -> None:
    versions |= {"1.0.0": SERVE, "2.0.0": SERVE}
    port = dev.free_port()
    first = supervise.start([str(port)], "1.0.0")
    assert supervise.came_up(first, port)
    second, version = supervise.switch(first, [str(port)], port, "1.0.0", "2.0.0")
    try:
        assert version == "2.0.0" and first.poll() is not None and second.poll() is None
    finally:
        supervise.stop(second)
    assert second.poll() is not None


def test_version_that_does_not_start_is_given_up(
    versions: dict[str, str], capsys: pytest.CaptureFixture[str]
) -> None:
    versions |= {"1.0.0": SERVE, "2.0.0": BROKEN}
    port = dev.free_port()
    first = supervise.start([str(port)], "1.0.0")
    assert supervise.came_up(first, port)
    back, version = supervise.switch(first, [str(port)], port, "1.0.0", "2.0.0")
    try:
        assert version == "1.0.0" and supervise.came_up(back, port)
    finally:
        supervise.stop(back)
    assert update.load().skip == "2.0.0" and "de volta à 1.0.0" in capsys.readouterr().err


@pytest.fixture
def pending(monkeypatch: pytest.MonkeyPatch, versions: dict[str, str]) -> list[str]:
    """2.0.0 is waiting; `switch` is recorded, and the child ends by itself with code 3."""
    versions |= {"1.0.0": ENDS}
    done: list[str] = []
    monkeypatch.setattr(supervise, "TICK", 0.05)
    monkeypatch.setattr(supervise.signal, "signal", lambda *_a: None)
    monkeypatch.setattr(supervise.update, "refresh", update.State)
    monkeypatch.setattr(supervise.update, "apply", lambda st: st)
    monkeypatch.setattr(supervise.update, "current", lambda _st: "2.0.0")

    def switch(child: subprocess.Popen[bytes], _argv: list[str], _port: int, _old: str, new: str) -> Any:
        done.append(new)
        return child, new

    monkeypatch.setattr(supervise, "switch", switch)
    return done


def test_waits_for_an_idle_moment(pending: list[str], tmp_path: Path) -> None:
    f = tmp_path / "app.py"
    f.touch()
    argv = ["dev", "--dir", str(tmp_path)]
    assert supervise.run(argv, "1.0.0") == 3 and pending == []  # a file was just saved
    os.utime(f, (0, 0))
    assert supervise.run(argv, "1.0.0") == 3 and pending == ["2.0.0"]


def test_ctrl_c_stops_the_child(pending: list[str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    def interrupt() -> update.State:
        raise KeyboardInterrupt

    stopped: list[int] = []
    monkeypatch.setattr(supervise.update, "refresh", interrupt)
    monkeypatch.setattr(supervise, "stop", lambda c: stopped.append(c.wait()))
    assert supervise.run(["dev", "--dir", str(tmp_path)], "1.0.0") == 130 and stopped == [3]


def test_last_use_ignores_generated_folders(tmp_path: Path) -> None:
    for rel, at in (("src/a.py", 100), (".venv/x.py", 900), (".hub/dev.db", 900)):
        (tmp_path / rel).parent.mkdir(exist_ok=True)
        (tmp_path / rel).touch()
        os.utime(tmp_path / rel, (at, at))
    assert activity.last_use(tmp_path) == 100
    activity.activity_file(tmp_path).touch()
    assert activity.last_use(tmp_path) > time.time() - 60


def test_pages_and_actions_are_use_but_polling_is_not(tmp_path: Path) -> None:
    async def app(_scope: Any, _receive: Any, _send: Any) -> None: ...

    asgi, mark = activity.mark_activity(app, tmp_path), activity.activity_file(tmp_path)

    def used(method: str, path: str) -> bool:
        mark.unlink(missing_ok=True)
        scope = {"type": "http", "method": method, "path": path, "query_string": b""}

        async def ask() -> None:
            await asgi(scope, None, None)

        asyncio.run(ask())
        return mark.exists()

    assert used("GET", "/_frag/x/itens")
    assert not used("GET", "/_frag/x/itens")  # data-hub-poll
    assert used("POST", "/_frag/x/itens")
    assert not used("GET", "/api/me/inbox")


def test_port_is_free_again() -> None:
    with socket.create_server(("127.0.0.1", 0)) as s:
        port = s.getsockname()[1]
        assert supervise._answers(port)
    supervise._wait_free(port)
    assert not supervise._answers(port)
