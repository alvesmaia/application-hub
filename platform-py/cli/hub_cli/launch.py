"""Entry point of the `hub` command: picks the version of the connected hub (`update.py`) and runs the command in it."""

from __future__ import annotations

import os
import subprocess
import sys

from . import update
from .main import main

# set for the version that was picked: it runs the command, without picking again
DELEGATED = "HUB_CLI_DELEGATED"
_FIRST_WITH_UPDATE = (0, 47)


def command(version: str) -> list[str]:
    if version == update.own_version():
        return [sys.executable, "-P", "-m", "hub_cli"]  # -P: the project's folder is not importable
    return [str(update.exe(version))]


def stays_here(argv: list[str], version: str) -> bool:
    """`hub update` itself (and on/off) belongs to the installed CLI, so it also repairs a broken version; its
    project options need the picked version's SDK, when that version has the command."""
    if version == update.own_version():
        return True
    if argv[:1] != ["update"]:
        return False
    older = tuple(int(n) for n in version.split("-")[0].split(".")[:2]) < _FIRST_WITH_UPDATE
    return older or not {"--check", "--sdk", "--setup"} & set(argv)


def delegate(argv: list[str], version: str) -> int:
    update.touch(version)
    cmd, env = [*command(version), *argv], os.environ | {DELEGATED: "1"}
    if os.name != "nt":
        os.execve(cmd[0], cmd, env)  # noqa: S606
    p = subprocess.Popen(cmd, env=env)  # noqa: S603
    while True:
        try:
            return p.wait()
        except KeyboardInterrupt:  # Ctrl+C reaches the command too: it decides how to end
            continue


def dispatch(argv: list[str]) -> int:
    if os.environ.pop(DELEGATED, None) or not update.enabled():
        return main(argv)
    st = update.refresh()
    if argv[:1] != ["update"]:
        st = update.apply(st)
    version = update.current(st)
    if argv[:1] == ["dev"] and st.auto and st.hub and not {"-h", "--help"} & set(argv):
        from . import supervise

        return supervise.run(argv, version)
    return main(argv) if stays_here(argv, version) else delegate(argv, version)


def run() -> None:
    for s in (sys.stdout, sys.stderr):  # redirected output on Windows (cp1252) must not break on → · …
        reconfigure = getattr(s, "reconfigure", None)
        if reconfigure:
            reconfigure(encoding="utf-8", errors="replace")
    sys.exit(dispatch(sys.argv[1:]))
