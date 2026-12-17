"""Administration › Environment variables: page `/admin/env`, `/api/admin/env*` and secret rotation."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, Response

from hub.admin import pending as pend
from hub.admin.adminctx import AdminCtx, actor_of, body, ctx, dumps, json_only
from hub.admin.config import KIND_LABEL, AdminError, is_secret, masked
from hub.admin.env_internal import builtin_description, internal_rows
from hub.gateway.envmode import filter_mode, in_mode

api = APIRouter()
pages = APIRouter()


@api.get("/env")
async def list_env(c: AdminCtx = Depends(ctx)) -> Any:
    return await c.store.cfg.env_list()


@api.post("/env", status_code=201)
async def create_env(request: Request, c: AdminCtx = Depends(ctx)) -> Any:
    return await c.store.cfg.env_create(actor_of(request), await body(request))


@api.put("/env/{name}")
async def update_env(request: Request, name: str, c: AdminCtx = Depends(ctx)) -> Any:
    return await c.store.cfg.env_update(actor_of(request), name, await body(request))


@api.delete("/env/{name}", status_code=204)
async def delete_env(request: Request, name: str, c: AdminCtx = Depends(ctx)) -> Response:
    await c.store.cfg.env_delete(actor_of(request), name)
    return Response(status_code=204)


async def _rotate_db(request: Request, c: AdminCtx, app_id: str) -> Any:
    fn = getattr(request.app.state, "ops_rotate_db", None)
    if fn is None:
        raise AdminError("Rotação da senha do banco indisponível neste hub.", 503)
    try:
        var = await fn(app_id, actor_of(request), request.query_params.get("env") or "producao")
    except Exception as e:
        raise AdminError(getattr(e, "message", str(e)), getattr(e, "status", 503)) from e
    return {"variable": var, "restart_pending": app_id in await c.store.cfg.pending_restart()}


@pages.post("/api/ops/rotate/{app_id}/{what}", dependencies=[Depends(json_only)])
async def rotate_secret(request: Request, app_id: str, what: str, c: AdminCtx = Depends(ctx)) -> Any:
    """Rotates an app's internal token or database password (the database password depends on the F5 provisioning)."""
    if app_id not in c.store.apps:
        raise AdminError("Aplicação não encontrada.", 404)
    if what not in ("token", "database"):
        raise AdminError("Recurso não encontrado.", 404)
    if what == "database":
        return await _rotate_db(request, c, app_id)
    var = await c.store.cfg.rotate_internal_token(actor_of(request), app_id)
    return {"variable": var["name"], "restart_pending": app_id in await c.store.cfg.pending_restart()}


def _description(v: dict[str, Any], lang: str) -> str:
    internal = v.get("managed") or v.get("platform")
    return str(v.get("description") or (builtin_description(v["name"], lang) if internal else ""))


def _env_row(v: dict[str, Any], names: dict[str, str], lang: str) -> dict[str, Any]:
    m = masked(v)
    internal = bool(v.get("managed") or v.get("platform"))
    bound = [(a, names.get(a, a)) for a in sorted({b["app"] for b in v["bindings"]})]
    item = {
        "name": v["name"],
        "value": "" if is_secret(v) else v["value"],
        "kind": v["kind"],
        "bindings": v["bindings"],
        "inject_as": v.get("inject_as"),
        "managed": bool(v.get("managed")),
        "internal": internal,
        "platform": bool(v.get("platform")),
        "per_app": bool(v.get("per_app")),
        "description": _description(v, lang),
    }
    return {
        "name": v["name"],
        "shown": m["value"],
        "secret": is_secret(v),
        "kind": "Internal" if internal else KIND_LABEL[v["kind"]],
        "type_key": "internal" if internal else v["kind"],
        "injected": v.get("inject_as"),
        "managed": bool(v.get("managed")),
        "internal": internal,
        "per_app": bool(v.get("per_app")),
        "description": item["description"],
        "apps": bound,
        "apps_values": "|".join(a for a, _ in bound),
        "apps_labels": "|".join(n for _, n in bound),
        "menu": f"env:{v['name']}",
        "item": dumps(item),
    }


# Type filter options, in this order; "internal" = injected by the platform or kept by the hub.
TYPE_OPTIONS = dumps([[k, KIND_LABEL[k]] for k in KIND_LABEL] + [["internal", "Internal"]])


@pages.get("/admin/env", response_class=HTMLResponse)
async def env_page(request: Request, c: AdminCtx = Depends(ctx)) -> Response:
    """Every variable (stored + internal) of the user's environment mode; filters, sort and paging run in the
    browser (`data-hub-colfilter`, `data-hub-page-size`)."""
    apps = c.refs()
    data = await c.store.cfg.read()
    names = {a["id"]: a["name"] for a in apps}
    mode = filter_mode(request.cookies, getattr(request.state, "permissions", []))
    listed = [*data["env"], *internal_rows([a["id"] for a in apps])]
    rows = [_env_row(v, names, request.state.lang) for v in listed if in_mode(v.get("bindings", []), mode)]
    pending = pend.normalize(data.get("pending_restart", {}))
    return c.render(
        request,
        "admin_env.html",
        "Applications",
        "App settings",  # product name, the same in every language (no catalog entry)
        "Variáveis e connection strings vinculadas a cada aplicação e ambiente; injetadas no container a cada implantação ou reinício.",
        apps=apps,
        rows=rows,
        type_options=TYPE_OPTIONS,
        pending_apps=await pend.panel(request.app.state, pending, apps),
        meta=c.meta_json(),
    )
