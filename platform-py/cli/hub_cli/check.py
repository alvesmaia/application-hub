"""`hub check`: app quality and contract checks, local and without Docker.

Steps: ruff, ruff format, ty, openapi.json (generated from the code), pytest + coverage, manifest (same rules as the
hub pipeline) and local conformance (a subset of the contract against the app running behind the in-process hub).
With `--full`, also the full contract suite (`platform/conformance`) against the app, using `conformance.json`.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import subprocess
import time
import warnings
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import httpx

from . import dev
from .errors import CliError
from .icon_check import icon_problems
from .port import step_port
from .sidebar_check import sidebar_problems

Step = tuple[str, Callable[[Path], tuple[bool, str]]]


def _env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}


def _uv_raw(
    directory: Path, *args: str, extra: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    cmd = ["uv", "run", "-q", "--project", str(directory), *args]
    try:
        return subprocess.run(cmd, cwd=directory, capture_output=True, text=True, encoding="utf-8",  # noqa: S603
                              errors="replace", env=_env() | (extra or {}), check=False, timeout=900)  # fmt: skip
    except FileNotFoundError as e:
        raise CliError("uv não encontrado no PATH (https://docs.astral.sh/uv/)", 1) from e


def _uv(directory: Path, *args: str) -> tuple[bool, str]:
    p = _uv_raw(directory, *args)
    return p.returncode == 0, (p.stdout + p.stderr).strip()


def _pkg(directory: Path) -> str:
    return str(_manifest(directory).get("id", "")).replace("-", "_")


def _manifest(directory: Path) -> dict[str, Any]:
    mf = directory / "manifest.json"
    if not mf.is_file():
        raise CliError(f"manifest.json não encontrado em {directory.resolve()}", 2)
    data = json.loads(mf.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise CliError("manifest.json inválido", 2)
    return data


def manifest_problems(m: dict[str, Any]) -> list[str]:
    """Rules for the Manifest step of the hub pipeline (+ `requires`), without needing the hub."""
    from hub.models import approvals_error, requires_error

    out: list[str] = []
    mid = str(m.get("id", ""))
    if not re.match(r"^[a-z][a-z0-9-]{1,31}$", mid):
        out.append(f"id inválido: {mid!r}")
    if not m.get("name") or len(str(m["name"])) > 80:
        out.append("name obrigatório (até 80 caracteres)")
    if not re.match(r"^\d+\.\d+\.\d+([-+][\w.]+)?$", str(m.get("version", ""))):
        out.append("version deve ser semver (1.2.3)")
    routes = m.get("routes") or []
    if routes != [f"/{mid}/*"] and any(not str(r).startswith(f"/{mid}/") for r in routes):
        out.append(f"routes devem ficar sob /{mid}/")
    if not (m.get("api") or {}).get("enabled"):
        out.append("api.enabled deve ser true (API obrigatória, contrato §23)")
    err = requires_error(m.get("requires")) or approvals_error(m.get("approvals"))
    if err:
        out.append(err)
    return out


def step_manifest(directory: Path) -> tuple[bool, str]:
    probs = manifest_problems(_manifest(directory))
    return not probs, "; ".join(probs) or "ok"


def step_identity(directory: Path) -> tuple[bool, str]:
    """§29: own colors (`--app-*` in `assets/app.css`) need the dark theme as well; hub colors only is fine."""
    for css_file in sorted(directory.glob("src/*/assets/app.css")):
        css = css_file.read_text(encoding="utf-8")
        if "--app-" in css and not re.search(r'data-theme="?dark', css):
            return False, (
                f"§29 {css_file.relative_to(directory).as_posix()} declara cores próprias (--app-*) sem o tema "
                'dark: repita os papéis em :root[data-theme="dark"] e no @media (prefers-color-scheme: dark)'
            )
    return True, "ok"


def step_openapi(directory: Path) -> tuple[bool, str]:
    p = _uv_raw(directory, "python", "-m", _pkg(directory), "openapi")
    if p.returncode != 0:
        return False, (p.stdout + p.stderr)[-2000:]
    target = directory / "openapi.json"
    old = target.read_text(encoding="utf-8") if target.is_file() else ""
    doc = p.stdout
    json.loads(doc)
    if old.strip() != doc.strip():
        target.write_text(doc.strip() + "\n", encoding="utf-8", newline="\n")
        return True, "openapi.json atualizado (inclua no commit)"
    return True, "openapi.json em dia"


def _wait(url: str, seconds: float = 60) -> tuple[bool, str]:
    """Waits for the 200 from /_hub/ready; without it, returns the last response (or error) to explain the delay."""
    end, last = time.monotonic() + seconds, "sem resposta"
    while time.monotonic() < end:
        try:
            code = httpx.get(url, timeout=2).status_code
            if code == 200:
                return True, ""
            last = f"HTTP {code} (esperado 200 com JSON)"
        except httpx.HTTPError as e:
            last = f"{type(e).__name__}: {e}"[:160]
        time.sleep(0.3)
    return False, last


def _why(log: Path) -> str:
    """Last exception from the app log (`.hub/check-app.log`): it explains a 500 in the conformance run."""
    try:
        lines = [
            ln.rstrip() for ln in log.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()
        ]
    except OSError:
        return ""
    for ln in reversed(lines[-200:]):
        if m := re.match(r"^\w[\w.]*(Error|Exception|Warning)\b.*", ln):
            msg = m[0][:180]
            if "Content-Length" in msg:
                msg += " - uma resposta 204 (ou 304) foi enviada com corpo: devolva 204 sem corpo (Response(status_code=204))"
            if "no such column" in msg or "no such table" in msg:
                msg += " - a migração mudou depois do primeiro `hub check`: apague `.hub/*.db` e rode de novo"
            return f" - {msg}"
    return f" (veja {log.name})" if lines else ""


def _conformance_shell(asgi: Any, app_id: str, need: Callable[[bool, str], None]) -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        from starlette.testclient import TestClient

    with TestClient(asgi) as c:
        page = c.get(f"/apps/{app_id}")
        need(page.status_code == 200 and "platform-header" in page.text, "§3 página no shell do hub")
        frag = c.get(f"/_frag/{app_id}/")
        body = frag.text
        need(frag.status_code == 200 and 'class="workspace' in body, "§3 fragmento com o workspace")
        need("<html" not in body.lower() and "<body" not in body.lower(), "§3 fragmento sem <html>/<body>")
        need("<script" not in body.lower() and not re.search(r"\son[a-z]+=", body), "§13 sem script/on*=")
        need(f'href="/{app_id}/' not in body and f'action="/{app_id}/' not in body, "§3.0 link sem /apps")
        side = sidebar_problems(body)
        need(
            not side,
            "§30 barra lateral fora do contrato (use AppInfo(nav=NavSection/NavItem)): " + "; ".join(side),
        )
        need("no-store" in frag.headers.get("cache-control", ""), "§3 fragmento com Cache-Control: no-store")
        need(
            not any(k.startswith("x-hub-") for k in frag.headers), "§12 nenhum cabeçalho x-hub-* na resposta"
        )
        need(c.get(f"/_frag/{app_id}/secao-que-nao-existe").status_code == 404, "§3 seção desconhecida → 404")
        pages = [body, *_conformance_links(c, app_id, body, need)]
        icons = icon_problems(pages)
        need(
            not icons,
            "§31 ícone que não existe na Material Symbols (a tela mostra um marcador): " + ", ".join(icons),
        )


def _conformance_links(c: Any, app_id: str, start: str, need: Callable[[bool, str], None]) -> list[str]:
    """Every `/apps/<id>/…` link of the screens (two levels, up to 60) opens as a page and as a fragment; returns
    the fragments' HTML."""
    link = re.compile(rf'href="/apps/{re.escape(app_id)}(/[^"#]*)?"')
    seen: set[str] = set()
    level: list[str] = [start]
    visited: list[str] = []
    for _ in range(2):
        found = {m.group(1) or "" for html in level for m in link.finditer(html)} - seen
        found = set(sorted(found)[: 60 - len(seen)])
        seen |= found
        level = []
        for rest in sorted(found):
            frag, page = c.get(f"/_frag/{app_id}{rest}"), c.get(f"/apps/{app_id}{rest}")
            need(frag.status_code < 400 and page.status_code < 400,
                 f"§3 link quebrado /apps/{app_id}{rest} (fragmento {frag.status_code}, página {page.status_code})")  # fmt: skip
            level.append(frag.text)
        visited += level
    return visited


def _conformance_openapi(upstream: str, app_id: str, need: Callable[[bool, str], None]) -> None:
    oa = httpx.get(f"{upstream}/{app_id}/api/openapi.json", timeout=5)
    try:
        doc = oa.json()
    except ValueError:
        need(False, f"§23 /{app_id}/api/openapi.json não é JSON ({oa.status_code})")
        return
    paths = doc.get("paths", {})
    need(str(doc.get("openapi", "")).startswith("3."), "§23 OpenAPI 3.x")
    need(bool(paths) and all(p.startswith(f"/{app_id}/api/") for p in paths), "§23 caminhos sob /{id}/api/")
    ops = [o for item in paths.values() for o in item.values() if isinstance(o, dict)]
    need(all(o.get("operationId") and o.get("responses") for o in ops), "§23 operationId e responses")
    for p, item in paths.items():
        if "get" in item and "{" not in p:
            code = httpx.get(f"{upstream}{p}", timeout=5).status_code
            need(code == 401, f"§23 {p} sem identidade → {code} (esperado 401)")


def conformance(directory: Path, upstream: str, app_id: str, log: Path | None = None) -> list[str]:
    """Subset of the contract (CONTRATO-APP §2, §3, §3.0, §12–13, §23) run by the in-process hub."""
    devapp = dev.devapp_module()
    asgi, _ = devapp.dev_asgi(directory, upstream, "admin")
    fails: list[str] = []

    def need(cond: bool, msg: str) -> None:
        if not cond:
            fails.append(msg)

    r = httpx.get(f"{upstream}/{app_id}/_hub/ready", timeout=5)
    need(r.status_code == 200, f"§2 GET /{app_id}/_hub/ready → {r.status_code} (esperado 200)")
    _conformance_shell(asgi, app_id, need)
    _conformance_openapi(upstream, app_id, need)
    return fails


def _check_env(directory: Path, app_id: str, port: int) -> dict[str, str]:
    env = dev.app_env(directory, app_id, port)
    env["DATABASE_URL"] = f"sqlite:///{(directory.resolve() / '.hub' / 'check.db').as_posix()}"
    env["HUB_STORAGE_LOCAL_DIR"] = str(directory.resolve() / ".hub" / "check-storage")
    return env


@contextlib.contextmanager
def _running_app(directory: Path) -> Iterator[tuple[str, str, dict[str, str], Path, str]]:
    """Starts the app (SQLite in .hub/) and returns (upstream, id, env, log, error); error != "" = not ready."""
    app_id = str(_manifest(directory)["id"])
    port = dev.free_port()
    env = _check_env(directory, app_id, port)
    cmd = dev.app_command(directory, app_id.replace("-", "_"), port, reload=False)
    os.environ.setdefault("HUB_DATA_DIR", str(directory.resolve() / ".hub" / "hubdata"))
    log = directory.resolve() / ".hub" / "check-app.log"
    with log.open("w", encoding="utf-8") as out:
        proc = dev.spawn(cmd, directory, env, out)
        try:
            upstream = f"http://127.0.0.1:{port}"
            ready, last = _wait(f"{upstream}/{app_id}/_hub/ready")
            err = ""
            if not ready:
                tail = log.read_text(encoding="utf-8")[-1500:]
                err = f"app não ficou pronto em 60 s (último /_hub/ready: {last}){_why(log)}: {tail}"
            yield upstream, app_id, env, log, err
        finally:
            dev.stop(proc)


def step_conformance(directory: Path) -> tuple[bool, str]:
    with _running_app(directory) as (upstream, app_id, _env_app, log, err):
        if err:
            return False, err
        fails = conformance(directory, upstream, app_id, log)
        return not fails, "; ".join(fails) or "ok"


def suite_dir() -> Path:
    """The full suite: bundled in the wheel (`_conformance`) or, in the repository, `platform/conformance`."""
    here = Path(__file__).resolve().parent
    for d in (here / "_conformance", here.parents[2] / "platform" / "conformance"):
        if (d / "test_contract.py").is_file():
            return d
    raise CliError("suíte de conformidade não encontrada nesta instalação da CLI", 1)


def step_full_conformance(directory: Path) -> tuple[bool, str]:
    profile = directory.resolve() / "conformance.json"
    if not profile.is_file():
        return False, (
            "falta conformance.json (perfil da suíte: seções, durable, jobs e, se houver, a ação que grava dados);"
            " o `hub project create` gera um modelo"
        )
    suite = suite_dir()
    with _running_app(directory) as (upstream, app_id, env, _log, err):
        if err:
            return False, err
        conf = {
            "CONF_APP": app_id,
            "CONF_URL": upstream,
            "CONF_TOKEN": env.get("HUB_INTERNAL_TOKEN", ""),
            "CONF_PROFILE": str(profile),
        }
        p = _uv_raw(directory, "--with", "asyncpg==0.31.0", "--with", "openapi-spec-validator==0.9.0",
                    "pytest", "-q", "-c", str(suite / "pytest.ini"), "--rootdir", str(suite), str(suite),
                    extra=conf)  # fmt: skip
        out = (p.stdout + p.stderr).strip()
        return p.returncode == 0, "\n".join(out.splitlines()[-40:])


STEPS: list[Step] = [
    ("manifesto", step_manifest),
    ("ruff", lambda d: _uv(d, "ruff", "check", ".")),
    ("formato", lambda d: _uv(d, "ruff", "format", "--check", ".")),
    ("ty", lambda d: _uv(d, "ty", "check", "src")),
    ("openapi", step_openapi),
    ("pytest", lambda d: _uv(d, "pytest", "-q")),
    ("identidade", step_identity),
    ("conformidade", step_conformance),
    ("porte", step_port),
]


# How to fix it, when a command can resolve it automatically.
FIX = {"ruff": "uv run ruff check --fix .", "formato": "uv run ruff format ."}


FULL: Step = ("conformidade-completa", lambda d: step_full_conformance(d))


def run(directory: Path, only: list[str] | None = None, full: bool = False) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for name, fn in [*STEPS, FULL] if full else STEPS:
        if only and name not in only:
            continue
        t0 = time.monotonic()
        try:
            ok, out = fn(directory)
        except CliError:
            raise
        except Exception as e:  # a broken step becomes a failure of that step, not of the CLI
            ok, out = False, f"{type(e).__name__}: {e}"
        if not ok and name in FIX:
            out = f"{out}\n\nPara corrigir: {FIX[name]}"
        results.append({"step": name, "ok": ok, "seconds": round(time.monotonic() - t0, 1), "detail": out})
    return results
