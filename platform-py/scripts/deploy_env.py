#!/usr/bin/env python3
"""Applies the deployment repo's configuration to .prod.env (docs/IMPLANTACAO.md "Deploy from a GitHub repository").

    HUB_VARS_JSON='${{ toJSON(vars) }}' HUB_SECRETS_JSON='${{ toJSON(secrets) }}' \
      python3 platform-py/scripts/deploy_env.py --env-file platform-py/.prod.env --base environments/production.env

Precedence: the repo file < GitHub variables < GitHub secrets. Keys the repo does not mention keep their value (the
secrets install.sh generated stay on the server). Only HUB_*, APP_HUB_*, OTEL_*, COMPOSE_PROFILES and DOCKER_GID are
taken: .prod.env becomes the hub container's environment, and toJSON(secrets) also carries github_token and every
organization secret. Prints key names only, never values. Exit 2 = refused, nothing written.
Only the standard library: runs on the server before the hub's own environment exists.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path

HEADER = "# --- Repositório de implantação (scripts/deploy_env.py) ---"
KEY = re.compile(r"^(HUB_[A-Z0-9_]+|APP_HUB_[A-Z0-9_]+|OTEL_[A-Z0-9_]+|COMPOSE_PROFILES|DOCKER_GID)$")
# .prod.env is both sourced by bash (install.sh) and read by compose: no quoting, so no character either one
# interprets (spaces, quotes, $, `, ;, &, |, <, >, parentheses, backslash, a leading ~). URL-encode the rest (%xx).
SAFE_VALUE = re.compile(r"^(?!~)[A-Za-z0-9_.:/@,+=%!*?#\[\]{}^~-]*$")
SECRET_NAME = re.compile(r"PASSWORD|TOKEN|SECRET|_KEY$")
# changing only the file after the first install breaks the stack: the database, MinIO and the apps keep the old one
PROTECTED = re.compile(r"^(APP_HUB_APP_DB_PASSWORD(_[A-Z0-9_]+)?|APP_HUB_OBJSTORE_PASSWORD|HUB_INTERNAL_TOKEN_[A-Z0-9_]+"
                       r"|HUB_PROJECT|HUB_SUBNET)$")  # fmt: skip


class Refused(Exception):
    """A configuration that must not be written; the message names keys, never values."""


def parse_env(text: str, origin: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise Refused(f"{origin}:{n}: esperado CHAVE=valor")
        k, v = line.split("=", 1)
        out[k.strip()] = v
    return out


def from_json(name: str) -> dict[str, str]:
    """GitHub's toJSON(vars|secrets); keys outside the hub's prefixes are dropped silently (counted)."""
    raw = json.loads(os.environ.get(name) or "{}")
    if not isinstance(raw, dict):
        raise Refused(f"{name}: esperado um objeto JSON, veio {type(raw).__name__}")
    return {k: str(v) for k, v in raw.items() if KEY.fullmatch(k)}


def from_file(base: Path) -> dict[str, str]:
    """The repo file: only plain settings; a secret there would be in the git history for good."""
    out = parse_env(base.read_text(encoding="utf-8"), str(base))
    if bad := sorted(k for k in out if not KEY.fullmatch(k)):
        raise Refused(
            f"{base}: chaves fora de HUB_*/APP_HUB_*/OTEL_*/COMPOSE_PROFILES/DOCKER_GID: {', '.join(bad)}"
        )
    if bad := sorted(k for k in out if SECRET_NAME.search(k) and out[k]):
        raise Refused(f"{base}: {', '.join(bad)} parece segredo; cadastre como secret do GitHub Environment")
    return out


def desired(base: Path | None) -> dict[str, str]:
    out = from_file(base) if base is not None else {}
    return out | from_json("HUB_VARS_JSON") | from_json("HUB_SECRETS_JSON")


def check(want: dict[str, str], current: dict[str, str], installed: bool) -> list[str]:
    """Names whose value changes; raises when a value is unsafe or a protected key would change."""
    if bad := sorted(k for k, v in want.items() if not SAFE_VALUE.fullmatch(v)):
        raise Refused(f"valor com caractere não aceito em {', '.join(bad)} (espaço, aspas, $, `, ;, &, |, <, >, \\, "
                      "parênteses ou ~ no início; codifique em %xx)")  # fmt: skip
    changed = [k for k, v in want.items() if current.get(k) != v]
    locked = sorted(k for k in changed if installed and PROTECTED.fullmatch(k) and current.get(k))
    if locked:
        raise Refused(f"{', '.join(locked)}: difere do valor instalado; trocar só o .prod.env quebra a pilha. "
                      "Rotacione no servidor e depois grave o valor novo no GitHub (docs/IMPLANTACAO.md, Deploy from a GitHub repository).")  # fmt: skip
    return changed


def render(text: str, want: dict[str, str], changed: list[str]) -> str:
    lines, seen = [], set()
    for raw in text.splitlines():
        k = raw.split("=", 1)[0].strip() if "=" in raw and not raw.lstrip().startswith("#") else ""
        if k in seen:
            continue  # a duplicate would let the last one win in compose and the first in a reader
        if k:
            seen.add(k)
        lines.append(f"{k}={want[k]}" if k in changed else raw)
    new = [k for k in changed if k not in seen]
    if new and HEADER not in lines:
        lines += ["", HEADER]
    return "\n".join([*lines, *(f"{k}={want[k]}" for k in new)]) + "\n"


def write_private(path: Path, text: str) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".prod.env.")  # 0600 from the start
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(tmp, path)


def main() -> int:
    for stream in (sys.stdout, sys.stderr):  # accents in the Windows console
        getattr(stream, "reconfigure", lambda **_: None)(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Aplica o repositório de implantação ao .prod.env.")
    ap.add_argument("--env-file", required=True, type=Path, help="o .prod.env da instalação")
    ap.add_argument("--base", type=Path, help="arquivo do repositório (environments/<ambiente>.env)")
    ap.add_argument(
        "--installed", action="store_true", help="a pilha já foi instalada: protege as senhas de infra"
    )
    a = ap.parse_args()
    try:
        if not a.env_file.is_file():
            raise Refused(
                f"{a.env_file} não existe (a primeira implantação o gera com install.sh --config-only)"
            )
        text = a.env_file.read_text(encoding="utf-8")
        want = desired(a.base)
        changed = check(want, parse_env(text, str(a.env_file)), a.installed)
    except (Refused, json.JSONDecodeError, OSError) as e:
        print(f"deploy-env: recusado: {e}", file=sys.stderr)
        return 2
    if not changed:
        print(f"deploy-env: nada mudou ({len(want)} chaves conferidas)")
        return 0
    write_private(a.env_file, render(text, want, changed))
    print(f"deploy-env: {len(changed)} alteradas: {', '.join(changed)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
