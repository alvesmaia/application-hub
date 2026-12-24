"""`hub dev` left open follows the connected hub too: a small fixed process runs the local hub as a child and, when a
new version is installed and nobody is using it, restarts the child on the same port. A version that does not come up
is given up and the previous one returns. `.hub/` (database, files, settings) is kept."""

from __future__ import annotations

import contextlib
import os
import signal
import socket
import subprocess
import time

from . import update
from .activity import last_use
from .launch import DELEGATED, command
from .main import parser

TICK = 30.0  # seconds between two looks for a pending version
IDLE = 300.0  # no page used and no file saved for this long
START_TIMEOUT = 60.0


def start(argv: list[str], version: str) -> subprocess.Popen[bytes]:
    update.touch(version)
    cmd, env = [*command(version), *argv], os.environ | {DELEGATED: "1"}
    if os.name == "nt":
        return subprocess.Popen(cmd, env=env, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)  # noqa: S603
    return subprocess.Popen(cmd, env=env, start_new_session=True)  # noqa: S603


def stop(child: subprocess.Popen[bytes]) -> None:
    """The local hub and the app it started. SIGINT = the Ctrl+C that makes `hub dev` stop its app."""
    if child.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(child.pid)], capture_output=True, check=False)  # noqa: S603, S607
    else:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(child.pid, signal.SIGINT)
    try:
        child.wait(15)
    except subprocess.TimeoutExpired:
        child.kill()


def _answers(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


def came_up(child: subprocess.Popen[bytes], port: int) -> bool:
    deadline = time.monotonic() + START_TIMEOUT
    while time.monotonic() < deadline and child.poll() is None:
        if _answers(port):
            return True
        time.sleep(0.3)
    return False


def _wait_free(port: int) -> None:
    for _ in range(50):
        if not _answers(port):
            return
        time.sleep(0.2)


def switch(
    child: subprocess.Popen[bytes], argv: list[str], port: int, old: str, new: str
) -> tuple[subprocess.Popen[bytes], str]:
    update.say(f"hub dev: reiniciando na versão {new} (estava na {old})…")
    stop(child)
    _wait_free(port)
    fresh = start(argv, new)
    if came_up(fresh, port):
        update.say(f"hub dev: atualizado para {new}")
        return fresh, new
    stop(fresh)
    _wait_free(port)
    update.reject(new, old)
    update.say(f"hub dev: a versão {new} não subiu; de volta à {old}")
    return start(argv, old), old


def _terminate(_sig: int, _frame: object) -> None:
    raise KeyboardInterrupt  # a plain `kill` also has to stop the child


def run(argv: list[str], version: str) -> int:
    a = parser().parse_args(argv)
    signal.signal(signal.SIGTERM, _terminate)
    child = start(argv, version)
    try:
        while True:
            with contextlib.suppress(subprocess.TimeoutExpired):
                return child.wait(TICK)
            update.touch(version)
            want = update.current(update.apply(update.refresh()))
            if want != version and time.time() - last_use(a.dir) > IDLE:
                child, version = switch(child, argv, a.port, version, want)
    except KeyboardInterrupt:
        return 130
    finally:
        stop(child)
