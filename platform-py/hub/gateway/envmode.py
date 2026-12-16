"""Environment mode chosen in the user menu ("Env: Produção|Staging") and which apps exist in each environment.

The mode is per user: staging only with the `hub_env` cookie **and** the permission to see staging (an old cookie of
someone who lost it is ignored). It decides where the hub's own screens lead; an app URL keeps its environment
(`/apps/<id>` = production, `/staging/apps/<id>` = staging) and never changes the mode.
"""

from __future__ import annotations

import json
from collections.abc import Collection, Mapping
from contextlib import suppress
from functools import lru_cache
from pathlib import Path

from hub.gateway.env_path import public
from hub.gateway.identity import STAGING_PERMISSION
from hub.gateway.registry import Registry

MODE_COOKIE = "hub_env"
_ENV_LABEL = {"producao": "Produção", "staging": "Staging"}  # = ops.model PRODUCAO / STAGING


def env_mode(cookies: Mapping[str, str], perms: Collection[str]) -> str:
    """`staging` or `producao` for this user."""
    return "staging" if cookies.get(MODE_COOKIE) == "staging" and STAGING_PERMISSION in perms else "producao"


def app_href(app_id: str, env: str, path: str = "") -> str:
    return public(f"/apps/{app_id}{path}", env)


def existing(data_dir: Path, registry: Registry, env: str) -> set[str]:
    """Apps of the registry that exist in `env`. Production: every app of `apps.json`, and a hub-deployed (dynamic)
    app with a `Implantado` deployment in production. Staging: a `Implantado` deployment in staging."""
    deployed, dynamic = _deployed(
        data_dir, _stamp(data_dir / "ops.json"), _stamp(data_dir / "apps.dynamic.json")
    )
    ids = {e.id for e in registry.entries()}
    label = _ENV_LABEL.get(env, "Produção")
    live = {app for app, e in deployed if e == label}
    if env == "staging":
        return ids & live
    return {i for i in ids if i not in dynamic or i in live}


def _stamp(f: Path) -> tuple[int, int]:
    try:
        st = f.stat()
    except OSError:
        return (0, 0)
    return (st.st_mtime_ns, st.st_size)


@lru_cache(maxsize=8)
def _deployed(
    data_dir: Path, _ops: tuple[int, int], _dyn: tuple[int, int]
) -> tuple[frozenset[tuple[str, str]], frozenset[str]]:
    """(app, env) pairs with a `Implantado` deployment, and the dynamic app ids; read again only when a file changes."""
    pairs: set[tuple[str, str]] = set()
    dynamic: set[str] = set()
    with suppress(OSError, ValueError, AttributeError, TypeError):
        for x in json.loads((data_dir / "ops.json").read_text(encoding="utf-8")).get("deployments", []):
            if x.get("status") == "Implantado":
                pairs.add((str(x.get("app")), str(x.get("env"))))
    with suppress(OSError, ValueError, AttributeError, TypeError):
        dynamic = {
            str(m.get("id")) for m in json.loads((data_dir / "apps.dynamic.json").read_text(encoding="utf-8"))
        }
    return frozenset(pairs), frozenset(dynamic)


def filter_mode(cookies: Mapping[str, str], perms: Collection[str]) -> str | None:
    """Environment that filters Connections and Variables pages: the mode of whoever has it; None (no filter) for
    whoever administers them without the permission to see staging."""
    return env_mode(cookies, perms) if STAGING_PERMISSION in perms else None


def in_mode(bindings: list[dict[str, str]], mode: str | None) -> bool:
    """Unbound items and items bound to `mode` show; no mode = everything."""
    return mode is None or not bindings or any(b.get("env") == mode for b in bindings)
