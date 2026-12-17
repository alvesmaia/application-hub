"""Restart pending after a variable change, per app × environment (`admin.json` `pending_restart`).

Shape: `{app: {env: {"since": ms, "vars": [names]}}}`. An entry written before 0.34 had no environment
(`{app: {"since", "vars"}}`): it reads as pending in every environment, so nothing is lost on upgrade."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from hub.admin.config import APP_ENVS, env_label
from hub.ops.runtime import container_name

Pending = dict[str, dict[str, dict[str, Any]]]
ENVS = tuple(e for e, _ in APP_ENVS)


def normalize(raw: dict[str, Any]) -> Pending:
    out: Pending = {}
    for app, entry in raw.items():
        per_env = {e: entry for e in ENVS} if "vars" in entry else entry
        kept = {e: {"since": v["since"], "vars": list(v["vars"])} for e, v in per_env.items() if e in ENVS}
        if kept:
            out[app] = kept
    return out


def mark(p: Pending, app: str, env: str, names: list[str]) -> None:
    slot = p.setdefault(app, {}).setdefault(env, {"since": int(time.time() * 1000), "vars": []})
    slot["vars"] += [n for n in names if n not in slot["vars"]]


def clear(p: Pending, app: str, env: str | None = None) -> None:
    """Drops one environment (or every one, `env=None`); an app left with nothing pending goes away."""
    envs = p.get(app, {})
    for e in [env] if env else list(envs):
        envs.pop(e, None)
    if not envs:
        p.pop(app, None)


def var_count(p: Pending, app: str) -> int:
    return len({n for v in p.get(app, {}).values() for n in v["vars"]})


def apply_rows(
    p: Pending,
    apps: list[dict[str, Any]],
    live: set[str],
    container: Callable[[str, str], str] = container_name,
) -> list[dict[str, Any]]:
    """The "Apply (restart)" panel: per app, each pending environment whose container is running, with the
    container it recreates. Without a running container there is nothing to restart (the new values enter at the
    next deploy), so that environment - and an app left with none - is not listed."""
    rows = []
    for a in (a for a in apps if a["id"] in p):
        targets = [{"env": e, "label": env_label(e), "container": c, "live": True}
                   for e in ENVS if e in p[a["id"]] and (c := container(a["id"], e)) in live]  # fmt: skip
        if targets:
            rows.append(
                {"id": a["id"], "name": a["name"], "count": var_count(p, a["id"]), "targets": targets}
            )
    return rows


async def panel(app_state: Any, p: Pending, apps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return apply_rows(p, apps, await live_names(app_state)) if p else []


async def live_names(app_state: Any) -> set[str]:
    """Container names the engine reports now (empty when Operations is not mounted or the engine is down)."""
    ops = getattr(app_state, "ops_ctx", None)
    if ops is None:
        return set()
    return {x["name"] for x in (await ops.eng.probe())["live"]}
