"""`hub update`: the CLI now, automatic on/off, what is out of date, the project's SDK and instructions."""

from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path
from typing import Any

from . import check, project_update, update
from .errors import FAIL, UNREACHABLE, VALIDATION, CliError

EPILOG = """The CLI follows the hub of `hub login` on its own (checked at most once an hour; not in CI). The project's
SDK only changes with --sdk.

examples:
  hub update --check
  hub update --sdk
  hub update --auto off"""


def add_options(p: argparse.ArgumentParser) -> None:
    g = p.add_mutually_exclusive_group()
    g.add_argument("--check", action="store_true", help="only show what is out of date (CLI, SDK, AGENTS.md)")
    g.add_argument(
        "--sdk", action="store_true", help="replace the project's SDK with the hub's and run its tests"
    )
    g.add_argument(
        "--setup", action="store_true", help="add the update instructions to the project's AGENTS.md"
    )
    g.add_argument("--auto", choices=["on", "off"], help="automatic updates of the CLI (default: on)")
    p.add_argument("--dir", type=Path, default=Path())
    p.add_argument("--json", action="store_true")


def _status(directory: Path) -> dict[str, Any]:
    st = update.refresh(force=True)
    cli = update.own_version()
    if not st.hub:
        line = f"CLI {cli}; nenhum hub conectado (`hub login --hub URL`)"
    elif not st.seen:
        line = f"CLI {cli}; o hub {st.hub} não informou a versão"
    elif st.seen == cli:
        line = f"CLI {cli}: igual ao hub"
    else:
        line = f"CLI {cli}, hub {st.seen}: rode `hub update`"
    return {"ok": True, "cli": cli, "hub": st.hub, "hub_version": st.seen, "auto": st.auto,
            "message": line, "notices": project_update.notices(directory)}  # fmt: skip


def _now() -> dict[str, Any]:
    if not update.enabled():
        raise CliError("esta CLI não se atualiza (CI ou instalação a partir do repositório)", VALIDATION)
    st = update.refresh(force=True)
    if not st.hub:
        raise CliError("nenhum hub conectado: rode `hub login --hub URL`", VALIDATION)
    if not st.seen:
        raise CliError(f"o hub {st.hub} não respondeu com a versão", UNREACHABLE)
    st = update.apply(st, force=True)
    done = update.current(st) == st.seen
    message = f"CLI {st.seen}: igual ao hub" if done else f"CLI não atualizada para {st.seen}"
    return {"ok": done, "cli": update.current(st), "message": message}


def _sdk(directory: Path) -> dict[str, Any]:
    update.refresh(force=True)
    if not project_update.replace_sdk(directory):
        return {"ok": True, "message": "SDK do projeto já é o do hub"}
    r = check.run(directory, ["pytest"])[0]
    if r["ok"]:
        return {"ok": True, "message": "SDK atualizado; testes ok. Rode `hub check` antes do commit"}
    return {"ok": False, "message": "SDK atualizado, mas os testes falharam (desfazer: `git checkout -- vendor "
            f"pyproject.toml uv.lock` e `uv sync`):\n{r['detail'][-3000:]}"}  # fmt: skip


def _auto(on: bool) -> dict[str, Any]:
    update.save(replace(update.load(), auto=on))
    return {"ok": True, "message": f"atualização automática da CLI: {'ligada' if on else 'desligada'}"}


def _result(a: argparse.Namespace) -> dict[str, Any]:
    if a.check:
        return _status(a.dir)
    if a.auto:
        return _auto(a.auto == "on")
    if a.setup:
        return {"ok": True, "message": f"instrução gravada em {project_update.setup(a.dir)}"}
    return _sdk(a.dir) if a.sdk else _now()


def cmd_update(a: argparse.Namespace) -> int:
    out = _result(a)
    if a.json:
        print(json.dumps(out, ensure_ascii=False))
    else:
        print("\n".join([out["message"], *(f"aviso: {n}" for n in out.get("notices", []))]))
    return 0 if out["ok"] else FAIL
