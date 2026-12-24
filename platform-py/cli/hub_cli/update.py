"""The CLI follows the version of the connected hub (`hub login`): checked at most once an hour, installed from that
hub's own index into a folder per version, never over the copy in use (on Windows a running `hub dev` locks it).
Nothing here ever stops a command: any failure leaves the version in use working."""

from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, dataclass, replace
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path

import httpx

from . import auth, net

CHECK_EVERY = 3600.0  # seconds between two checks, and between two tries of a failed install
CHECK_AGAIN = 300.0  # the hub did not answer
KEEP_UNUSED = 7 * 86400.0  # an installed version nobody ran for this long is deleted
INSTALL_TIMEOUT = 180
_LOCK_STALE = 600.0
_VERSION = re.compile(r"^\d+\.\d+\.\d+(-[0-9A-Za-z.]+)?$")  # it becomes a folder name


@dataclass(frozen=True)
class State:
    auto: bool = True
    hub: str = ""  # the hub `seen` came from
    seen: str = ""  # the hub's version at the last check
    use: str = ""  # installed version that runs the commands ("" = the installed CLI itself)
    skip: str = ""  # version that did not start in `hub dev`: not used again
    next_check: float = 0.0
    retry_at: float = 0.0  # after a failed install


def state_path() -> Path:
    return auth.cred_path().with_name("update.json")


def load() -> State:
    st = State()
    try:
        raw = json.loads(state_path().read_text(encoding="utf-8"))
        known = {k: type(v)(raw[k]) for k, v in asdict(st).items() if k in raw}
    except (OSError, ValueError, TypeError):
        return st
    return replace(st, **known)


def save(st: State) -> State:
    p = state_path()
    with contextlib.suppress(OSError):  # a read-only profile only means checking again next time
        p.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=p.parent, prefix=".update-")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(asdict(st), f)
        os.replace(tmp, p)
    return st


def own_version() -> str:
    from hub import __version__

    return __version__


def _editable() -> bool:
    """Running from the repository: its code must never be swapped for a hub's."""
    try:
        raw = distribution("hub-cli").read_text("direct_url.json")
    except PackageNotFoundError:
        return True
    return bool(raw and json.loads(raw).get("dir_info", {}).get("editable"))


def enabled() -> bool:
    return not os.environ.get("CI") and not _editable()


def hub_version(hub: str) -> str:
    """The hub's version, or "" when it does not answer in time. The hub comes from `hub login` only."""
    try:
        auth.check_hub_url(hub)
        with net.client(timeout=1) as c:
            r = c.get(f"{hub}/healthz")
        v = str(r.json().get("version", "")) if r.status_code == 200 else ""
    except (httpx.HTTPError, OSError, ValueError, AttributeError):
        return ""
    return v if _VERSION.match(v) else ""


def refresh(force: bool = False) -> State:
    st, hub = load(), str(auth.load_login().get("hub") or "").rstrip("/")
    if not hub:
        return st
    if hub != st.hub:
        st, force = State(auto=st.auto, hub=hub), True
    if not force and time.time() < st.next_check:
        return st
    seen = hub_version(hub)
    wait = CHECK_EVERY if seen else CHECK_AGAIN
    return save(replace(st, seen=seen or st.seen, next_check=time.time() + wait))


def root() -> Path:
    base = os.environ.get("LOCALAPPDATA") if os.name == "nt" else os.environ.get("XDG_DATA_HOME")
    return (Path(base) if base else Path.home() / ".local" / "share") / "hub-cli" / "versions"


def exe(version: str) -> Path:
    return root() / version / "bin" / ("hub.exe" if os.name == "nt" else "hub")


def _marker(version: str) -> Path:
    return root() / version / "ok"  # written after the install was checked; its date = last use


def installed(version: str) -> bool:
    return _marker(version).is_file() and exe(version).is_file()


def touch(version: str) -> None:
    with contextlib.suppress(OSError):
        if _marker(version).is_file():
            _marker(version).touch()


def current(st: State) -> str:
    return st.use if st.use and installed(st.use) else own_version()


def _run(cmd: list[str], env: dict[str, str]) -> tuple[bool, str]:
    """(ok, output); when it fails, the last line of the output."""
    try:
        p = subprocess.run(cmd, cwd=root(), env=env, capture_output=True, text=True, encoding="utf-8",  # noqa: S603
                           errors="replace", timeout=INSTALL_TIMEOUT, check=False)  # fmt: skip
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, type(e).__name__
    out = (p.stdout + p.stderr).strip()
    return p.returncode == 0, out if p.returncode == 0 else (out.splitlines() or ["sem detalhes"])[-1][:200]


def _install(hub: str, version: str, uv: str) -> str:
    base = root() / version
    env = os.environ | {"UV_TOOL_DIR": str(base / "tools"), "UV_TOOL_BIN_DIR": str(base / "bin")}
    cmd = [uv, "tool", "install", "--reinstall", "hub-cli", "--index", f"{hub}/dev/cli/simple/"]
    ok, why = _run(cmd, env)
    if not ok:  # a company CA that inspects TLS is only in the system's store
        ok, why = _run([*cmd, "--native-tls"], env)
    if not ok:
        return why
    ok, out = _run([str(exe(version)), "--version"], env | {"HUB_CLI_DELEGATED": "1"})
    if not ok or f"(hub {version}," not in out:
        return f"o hub entregou outra versão ({out[:120]})"
    _marker(version).touch()
    return ""


def install(hub: str, version: str) -> str:
    """Installs that hub's CLI beside the others; "" when it is ready to run, else the reason."""
    if installed(version):
        return ""
    uv = shutil.which("uv")
    if uv is None:
        return "uv não encontrado no PATH"
    lock = root() / f"{version}.lock"
    try:
        root().mkdir(parents=True, exist_ok=True)
        if lock.exists() and time.time() - lock.stat().st_mtime > _LOCK_STALE:
            lock.unlink()
        lock.touch(exist_ok=False)
    except OSError:
        return "outra instalação em andamento"
    try:
        return _install(hub, version, uv)
    finally:
        lock.unlink(missing_ok=True)


def prune(keep: set[str]) -> None:
    for ok in root().glob("*/ok"):
        if ok.parent.name not in keep and time.time() - ok.stat().st_mtime > KEEP_UNUSED:
            shutil.rmtree(ok.parent, ignore_errors=True)


def say(text: str) -> None:
    print(text, file=sys.stderr, flush=True)  # never on stdout: `--json` output stays valid


def apply(st: State, force: bool = False) -> State:
    """Moves to the hub's version (newer or older: the CLI and its hub always match)."""
    before = current(st)
    blocked = not st.auto or st.seen == st.skip or time.time() < st.retry_at
    if not st.seen or st.seen == before or (blocked and not force):
        return st
    if st.seen != own_version() and (why := install(st.hub, st.seen)):
        say(f"aviso: CLI segue na {before}; não foi possível instalar a {st.seen} do hub ({why})")
        return save(replace(st, retry_at=time.time() + CHECK_EVERY))
    st = save(replace(st, use="" if st.seen == own_version() else st.seen, skip="", retry_at=0.0))
    say(f"CLI atualizada: {before} → {st.seen}")
    prune({before, st.seen})
    return st


def reject(version: str, back_to: str) -> State:
    """`hub dev` did not start with `version`: go back and do not pick it again."""
    use = "" if back_to == own_version() else back_to
    return save(replace(load(), use=use, skip=version))
