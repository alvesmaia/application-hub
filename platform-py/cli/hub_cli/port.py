"""Adapting an existing app (`port.json` at the project root): what `hub check` holds the port to.

- **The original CSS stays untouched.** Each original stylesheet is copied byte for byte (`css`: pairs
  `[path in the original, path in the project]`, in cascade order); every change the hub needs goes to one
  `overrides` file. `app_css` (what the app serves) must be exactly the copies followed by the overrides -
  `hub port css` writes it. A copy that differs from the original fails (when the original folder is at hand).
- **The inventory is done.** `port-inventory.md` lists the original's routes and behaviors as a checklist:
  `- [x]` ported, `- [~] … - reason` a deviation (the reason is required), `- [ ]` still to do (fails).
  A route (`## Rotas`/`## Routes`) is never a deviation: `- [x]`, or `- [h] … - reason` when the hub itself
  provides it (sign-in, API, inbox, account). A deviation that says the work was not done is still pending.
- **Every ported route passed `hub compare` on the current code** (`.hub/compare/results.json`, stamped with
  the project's files): a route never compared, failing, or compared before the code changed fails.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path

from hub_cli.errors import CliError

CONFIG = "port.json"
INVENTORY = "port-inventory.md"
RESULTS = Path(".hub") / "compare" / "results.json"
_ITEM = re.compile(r"^\s*- \[(.)\]\s*(.*)$")
_ROUTES = re.compile(r"^#+\s*(rotas|routes)\b", re.I)
_PATH = re.compile(r"`(/[^`\s]*)`")
# "not ported" written as a deviation: work left undone, not a different way of doing it
_UNDONE = re.compile(r"n[ãa]o (portad|migrad|implementad)|not (ported|migrated|implemented)", re.I)


@dataclass
class Port:
    original: Path
    css: list[tuple[str, str]]
    app_css: str
    overrides: str


def load(directory: Path) -> Port | None:
    """The project's `port.json`, or None when the project is not a port."""
    f = directory / CONFIG
    if not f.is_file():
        return None
    try:
        raw = json.loads(f.read_text(encoding="utf-8"))
        pairs = [(str(a), str(b)) for a, b in raw.get("css", [])]
        return Port(Path(raw["original"]), pairs, str(raw["app_css"]), str(raw["overrides"]))
    except (ValueError, KeyError, TypeError) as e:
        raise CliError(
            f"{CONFIG} inválido ({e}): esperado "
            '{"original": "<pasta do app original>", "css": [["<no original>", "<no projeto>"]], '
            '"app_css": "<css servido>", "overrides": "<ajustes do hub>"}',
            2,
        ) from e


def compare_ignores(directory: Path) -> list[str]:
    """`compare_ignore` of `port.json`: keys (fnmatch) of the original's components the hub itself provides
    (its sidebar collapse button, the `data-hub-colfilter` funnel); each needs a reason and a concrete prefix."""
    f = directory / CONFIG
    raw = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    rules = raw.get("compare_ignore") or [] if isinstance(raw, dict) else []
    bad = [r for r in rules if not (isinstance(r, dict) and str(r.get("reason") or "").strip())]
    bad += [r for r in rules if isinstance(r, dict) and str(r.get("key") or "*")[:1] in "*?["]
    if bad:
        raise CliError(
            f"compare_ignore inválido: {bad}: esperado "
            '[{"key": "button.sidebar-collapse-btn|", "reason": "<a peça que o hub fornece>"}]',
            2,
        )
    return [str(r["key"]) for r in rules]


def built_css(directory: Path, port: Port) -> str:
    """The copies in cascade order, then the overrides: what `app_css` must hold."""
    parts = [(directory / dst).read_text(encoding="utf-8") for _, dst in port.css]
    over = directory / port.overrides
    parts.append(over.read_text(encoding="utf-8") if over.is_file() else "")
    return "\n".join(parts)


def css_problems(directory: Path, port: Port) -> list[str]:
    original = port.original if port.original.is_absolute() else directory / port.original
    out: list[str] = []
    for src, dst in port.css:
        copy = directory / dst
        if not copy.is_file():
            out.append(f"cópia ausente: {dst} (de {src})")
        elif (original / src).is_file() and (original / src).read_bytes() != copy.read_bytes():
            out.append(f"{dst} difere do original {src}: ajustes vão em {port.overrides}")
    if not out and (directory / port.app_css).read_text(encoding="utf-8") != built_css(directory, port):
        out.append(f"{port.app_css} não é cópias + {port.overrides}: rode `hub port css`")
    return out


def _items(text: str) -> list[tuple[bool, str, str]]:
    """(in the routes section, mark, text) of each checklist line."""
    out: list[tuple[bool, str, str]] = []
    in_routes = False
    for ln in text.splitlines():
        if ln.lstrip().startswith("#"):
            in_routes = bool(_ROUTES.match(ln.strip()))
        elif m := _ITEM.match(ln):
            out.append((in_routes, m[1], m[2]))
    return out


def _item_problem(route: bool, mark: str, text: str) -> str | None:
    reason = " - " in text
    if mark == " ":
        return f"pendente: {text}"
    if route and mark == "~":
        return f"rota não pode ser desvio: porte (`- [x]`) ou `- [h]` se o hub a fornece: {text}"
    if mark == "h" and not reason:
        return f"rota fornecida pelo hub sem motivo (`- motivo`): {text}"
    if mark == "~" and not reason:
        return f"desvio sem motivo (`- motivo`): {text}"
    if mark == "~" and _UNDONE.search(text):
        return f"desvio que é trabalho pendente: {text} (porte ou marque `- [ ]`)"
    return None


def inventory_problems(directory: Path) -> list[str]:
    f = directory / INVENTORY
    if not f.is_file():
        return [f"{INVENTORY} ausente: inventarie rotas e comportamentos do original (AGENTS.md, passo 1)"]
    items = _items(f.read_text(encoding="utf-8"))
    if not items:
        return [f"{INVENTORY} sem itens (`- [x] …`)"]
    out = [p for it in items if (p := _item_problem(*it))]
    if not any(route for route, _, _ in items):
        out.append(f"{INVENTORY} sem a seção `## Rotas` (as rotas do original)")
    return out


def ported_routes(directory: Path) -> list[str]:
    """The paths (`/tickets/{id}`) of the routes marked `- [x]` in the inventory."""
    f = directory / INVENTORY
    text = f.read_text(encoding="utf-8") if f.is_file() else ""
    return [p for route, mark, t in _items(text) if route and mark == "x" for p in _PATH.findall(t)]


def source_stamp(directory: Path) -> str:
    """Hash of the project's files (not dot folders, tests, caches, the inventory or port.json): what `hub compare` saw."""
    h = hashlib.sha256()
    for f in sorted(directory.rglob("*")):
        rel = f.relative_to(directory)
        skip = any(p.startswith(".") or p in ("tests", "__pycache__") for p in rel.parts)
        if f.is_file() and not skip and rel.name not in (INVENTORY, CONFIG):
            h.update(rel.as_posix().encode() + b"\0" + f.read_bytes())
    return h.hexdigest()


def _matches(pattern: str, route: str) -> bool:
    bare = pattern.split("?")[0].rstrip("/") or "/"
    rx = "[^/]+".join(re.escape(p) for p in re.split(r"\{[^}]*\}", bare))
    return re.fullmatch(rx, route.split("?")[0].rstrip("/") or "/") is not None


def compare_problems(directory: Path) -> list[str]:
    f = directory / RESULTS
    results = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    stamp, out = source_stamp(directory), list[str]()
    for pattern in ported_routes(directory):
        runs = [r for route, r in results.items() if _matches(pattern, route)]
        if not any(r.get("ok") for r in runs):
            out.append(f"rota sem `hub compare` aprovado: `{pattern}` (AGENTS.md, passo 6)")
        elif not any(r.get("ok") and r.get("src") == stamp for r in runs):
            out.append(f"código mudou depois do `hub compare` de `{pattern}`: rode de novo")
    return out


def step_port(directory: Path) -> tuple[bool, str]:
    port = load(directory)
    if port is None:
        return True, f"sem {CONFIG}: não é adequação de app existente"
    problems = css_problems(directory, port) + inventory_problems(directory) + compare_problems(directory)
    return not problems, "\n".join(problems) or "CSS original intacto; inventário concluído; compare aprovado"


def write_css(directory: Path) -> Path:
    """`hub port css`: writes `app_css` from the copies and the overrides."""
    port = load(directory)
    if port is None:
        raise CliError(f"{CONFIG} não encontrado em {directory.resolve()}", 2)
    out = directory / port.app_css
    out.write_text(built_css(directory, port), encoding="utf-8")
    return out
