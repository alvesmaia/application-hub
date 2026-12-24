"""What a project keeps from the hub and the CLI does not change by itself: the SDK in `vendor/` (it goes to
production with the app) and the update instructions in `AGENTS.md`. `hub check` suggests, the person decides."""

from __future__ import annotations

import re
import shutil
import subprocess
import tomllib
import zipfile
from pathlib import Path

from . import project, update
from .errors import CliError

START, END = "<!-- app-hub:updates -->", "<!-- /app-hub:updates -->"


def agents_block() -> str:
    """The marked block, read from the new-project template: one text for new and existing projects."""
    tpl = Path(__file__).parent / "templates" / "python-fastapi" / "AGENTS.md"
    text = tpl.read_text(encoding="utf-8")
    return text[text.index(START) : text.index(END) + len(END)] + "\n"


def vendored(directory: Path) -> Path | None:
    """The SDK wheel the project depends on (`[tool.uv.sources] hub-sdk.path`)."""
    try:
        conf = tomllib.loads((directory / "pyproject.toml").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    src = conf.get("tool", {}).get("uv", {}).get("sources", {}).get("hub-sdk")
    rel = str(src.get("path", "")) if isinstance(src, dict) else ""
    whl = directory / rel
    return whl if rel.endswith(".whl") and whl.is_file() else None


def _content(whl: Path) -> dict[str, int]:
    """The SDK's number can stay the same across hub releases, so the files are what is compared."""
    try:
        with zipfile.ZipFile(whl) as z:
            return {i.filename: i.CRC for i in z.infolist() if i.filename.startswith("hub_sdk/")}
    except (OSError, zipfile.BadZipFile):
        return {}


def matches_hub() -> bool:
    """Only a CLI at the hub's version knows the hub's SDK; an older one would suggest going back."""
    return update.load().seen == update.own_version()


def sdk_outdated(directory: Path) -> bool:
    mine = vendored(directory)
    return bool(mine and matches_hub() and _content(mine) != _content(project.sdk_wheel()))


def has_block(directory: Path) -> bool:
    try:
        return START in (directory / "AGENTS.md").read_text(encoding="utf-8")
    except OSError:
        return False


def notices(directory: Path) -> list[str]:
    out = []
    if sdk_outdated(directory):
        out.append(f"SDK do projeto diferente do SDK do hub {update.own_version()}: proponha a atualização à pessoa "
                   "e, com o aceite, rode `hub update --sdk`")  # fmt: skip
    if vendored(directory) and not has_block(directory):
        out.append("AGENTS.md sem a instrução de atualizações do App Hub: sugira à pessoa rodar "
                   "`hub update --setup`")  # fmt: skip
    return out


def setup(directory: Path) -> Path:
    """Adds (or refreshes) only the marked block of `AGENTS.md`; the rest of the file is not touched."""
    if not (directory / "manifest.json").is_file():
        raise CliError(f"manifest.json não encontrado em {directory.resolve()}: rode na pasta do app", 2)
    p = directory / "AGENTS.md"
    raw = p.read_bytes().decode("utf-8") if p.is_file() else ""
    nl = "\r\n" if "\r\n" in raw else "\n"
    block = agents_block().replace("\n", nl)
    marked = re.compile(re.escape(START) + r".*?" + re.escape(END) + r"(\r?\n)?", re.S)
    if marked.search(raw):
        text = marked.sub(lambda _m: block, raw, count=1)
    else:
        text = raw.rstrip() + (nl * 2 if raw.strip() else "") + block
    p.write_bytes(text.encode("utf-8"))
    return p


def _uv(directory: Path, *args: str) -> None:
    p = subprocess.run(["uv", *args], cwd=directory, capture_output=True, text=True, encoding="utf-8",  # noqa: S603, S607
                       errors="replace", check=False)  # fmt: skip
    if p.returncode:
        raise CliError(f"uv {args[0]}: {(p.stderr or p.stdout).strip()[-600:]}")


def replace_sdk(directory: Path) -> bool:
    """Swaps the vendored SDK for the hub's and syncs; False when it is already the same. If the dependencies do
    not resolve, the previous files come back."""
    old = vendored(directory)
    if old is None:
        raise CliError("o projeto não usa o SDK em vendor/ (pyproject.toml, [tool.uv.sources] hub-sdk)", 2)
    if not matches_hub():
        raise CliError("a CLI não está na versão do hub conectado: rode `hub login` ou `hub update` antes")
    new = project.sdk_wheel()
    if _content(old) == _content(new):
        return False
    kept = {
        p: p.read_bytes() for p in (old, directory / "pyproject.toml", directory / "uv.lock") if p.is_file()
    }
    target = old.with_name(new.name)
    try:
        _swap(directory, old, new, target)
    except (CliError, OSError):
        target.unlink(missing_ok=True)
        for p, body in kept.items():
            p.write_bytes(body)
        raise
    return True


def _swap(directory: Path, old: Path, new: Path, target: Path) -> None:
    old.unlink()
    shutil.copy2(new, target)
    conf = directory / "pyproject.toml"
    text = conf.read_bytes().decode("utf-8").replace(old.name, new.name)
    was, now = old.name.split("-")[1], new.name.split("-")[1]
    pin = re.compile(r"(hub-sdk(?:\[[^\]]*\])?==)" + re.escape(was) + r"(?=[\"',; ])")
    conf.write_bytes(pin.sub(lambda m: m[1] + now, text).encode("utf-8"))
    _uv(directory, "lock", "--upgrade-package", "hub-sdk")
    _uv(directory, "sync", "--reinstall-package", "hub-sdk")
