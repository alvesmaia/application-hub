"""Approvals API (`/api/me/approvals*`) and pages (`/approvals`, `/approvals/{id}`): the requests a person
decides, asked for or decided, and the detail (stages and history) for participants. Deciding goes through the
Inbox route (`/api/me/inbox/{id}/decide`), also from the detail page (the Inbox's `data-decide` buttons)."""

from __future__ import annotations

from typing import Any, cast
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response, StreamingResponse

from hub.storage import StorageError
from hub.ux import approval_flow as flow
from hub.ux import approval_view as view
from hub.ux.approval_files import ApprovalFiles
from hub.ux.inbox import InboxStore, Who, can_decide, now_ms, targets
from hub.ux.inbox_routes import DecideIn, InboxCtx, body_of, ctx, decide_item, err, who_of
from hub.ux.pager import paginate

AUDITOR = "ver_auditoria"  # sees every request's detail


def _decided(it: dict[str, Any], who: Who) -> bool:
    ap = it["approval"]
    me = {x.strip().lower() for x in (who.email, who.id) if x}
    if flow.is_staged(ap):
        return any(h["who"] in me for h in ap["history"])
    return bool(ap["decided_by"]) and ap["decided_by"].strip().lower() in me


def _decides(it: dict[str, Any], who: Who) -> bool:
    return it["approval"]["status"] in ("pending", "error") and can_decide(it, who)


def _listed(it: dict[str, Any], who: Who) -> bool:
    """Mine to follow: I decide now, asked for it or already decided on it."""
    return _decides(it, who) or flow.requester(it, who) or _decided(it, who)


def _may_see(it: dict[str, Any], who: Who) -> bool:
    if AUDITOR in who.perms or _listed(it, who):
        return True
    return flow.involved(it, who) if flow.is_staged(it["approval"]) else targets(it, who)


def approval_row(item_id: int, it: dict[str, Any], who: Who, app_name: str) -> dict[str, Any]:
    ap = it["approval"]
    staged = flow.is_staged(ap)
    return {
        "id": f"i:{item_id}",
        "app": it["app"],
        "app_name": app_name,
        "title": it["title"],
        "at": it["at"],
        "by": it["by"],
        "status": ap["status"],
        "stage": ap["stage"] if staged else 0,
        "stage_count": len(ap["stages"]) if staged else 0,
        "can_decide": _decides(it, who),
        "requested": flow.requester(it, who),
    }


def approval_detail(item_id: int, it: dict[str, Any], who: Who, app_name: str) -> dict[str, Any]:
    ap = it["approval"]
    staged = flow.is_staged(ap)
    return approval_row(item_id, it, who, app_name) | {
        "body": it["body"],
        "link": it["link"],
        "decided_by": ap["decided_by"],
        "comment": ap["comment"],
        "error": ap["error"],
        "stages": flow.stage_rows(ap) if staged else [],
        "history": ap["history"] if staged else [],
        "current": flow.current_approvers(ap) if staged else {"users": [], "roles": []},
        "attachments": ap.get("attachments", []),
        "deadline": view.deadline_text(int(ap.get("expires_at") or 0)),
    }


def _app_name(request: Request, app_id: str) -> str:
    e = request.app.state.gateway.registry.get(app_id)
    return str(e.name) if e else app_id


def _approvals(request: Request) -> list[tuple[int, dict[str, Any]]]:
    inbox = cast(InboxStore, request.app.state.inbox)
    return [(i, it) for i, it in inbox.items.items() if it["kind"] == "approval" and it["approval"]]


def _rows(request: Request) -> list[dict[str, Any]]:
    who = who_of(request)
    rows = [
        approval_row(i, it, who, _app_name(request, it["app"]))
        for i, it in _approvals(request)
        if _listed(it, who)
    ]
    return sorted(rows, key=lambda r: -int(r["at"]))


def _visible(request: Request, item_id: str) -> tuple[int, dict[str, Any]] | None:
    """(id, item) of a request `who` takes part in; `None` when it does not exist or is not theirs to see."""
    n = item_id.removeprefix("i:")
    inbox = cast(InboxStore, request.app.state.inbox)
    it = inbox.item(int(n)) if n.isdigit() else None
    if not it or it["kind"] != "approval" or not it["approval"] or not _may_see(it, who_of(request)):
        return None
    return int(n), it


def _detail(request: Request, item_id: str) -> dict[str, Any] | None:
    found = _visible(request, item_id)
    if found is None:
        return None
    n, it = found
    return approval_detail(n, it, who_of(request), _app_name(request, it["app"]))


router = APIRouter()


@router.get("/api/me/approvals")
async def approvals_list(request: Request) -> Response:
    return JSONResponse({"items": _rows(request)[:200]})


@router.get("/api/me/approvals/{item_id}")
async def approval_get(request: Request, item_id: str) -> Response:
    d = _detail(request, item_id)
    return JSONResponse(d) if d else err(404, "Pedido não encontrado.")


@router.get("/approvals", response_class=HTMLResponse)
async def approvals_page(
    request: Request, filter: str = "decide", app: str = "", c: InboxCtx = Depends(ctx)
) -> Response:
    f = filter if filter in view.FILTERS else "decide"
    rows = view.list_rows(_rows(request), f, app, request.state.lang, now_ms())
    items, pager = paginate(request, rows)
    page = c.page_ctx(request) | {
        "items": items,
        "pager": pager,
        "filter": f,
        "filters": [(x, f"approvals.f_{x}") for x in view.FILTERS],
        "app_id": app,
        "app_name": _app_name(request, app) if app else "",
        "tabs": view.inbox_tabs(True),
    }
    return c.templates.TemplateResponse(request, "approvals.html", page)


@router.get("/approvals/{item_id}", response_class=HTMLResponse)
async def approval_page(request: Request, item_id: str, c: InboxCtx = Depends(ctx)) -> Response:
    d = _detail(request, item_id)
    a = view.detail_view(d, request.state.lang, now_ms()) if d else None
    page = c.page_ctx(request) | {"a": a}
    return c.templates.TemplateResponse(request, "approval_detail.html", page, status_code=200 if a else 404)


def _by_app_id(request: Request, app_id: str, ext_id: str) -> int | None:
    """The hub's id of the app's request (the newest with that id), when `who` may see it."""
    found = [
        i for i, it in _approvals(request) if it["app"] == app_id and it["approval"].get("ext_id") == ext_id
    ]
    n = max(found, default=None)
    return n if n is not None and _visible(request, f"i:{n}") else None


@router.get("/approvals/app/{app_id}/{ext_id}/card", response_class=HTMLResponse)
async def approval_card(request: Request, app_id: str, ext_id: str, c: InboxCtx = Depends(ctx)) -> Response:
    """The request as a modal over the app's screen (`?hub-approval=<id>` on an app page, `hub-approval.js`)."""
    n = _by_app_id(request, app_id, ext_id)
    d = _detail(request, f"i:{n}") if n is not None else None
    if d is None:
        return err(404, "Pedido não encontrado.")
    a = view.detail_view(d, request.state.lang, now_ms())
    return c.templates.TemplateResponse(request, "approval_card.html", c.page_ctx(request) | {"a": a})


@router.post("/approvals/app/{app_id}/{ext_id}/decide")
async def approval_card_decide(
    request: Request, app_id: str, ext_id: str, background: BackgroundTasks, c: InboxCtx = Depends(ctx)
) -> Response:
    """The modal's decision (the app page may only reach `/approvals/app/{its id}/`, not `/api/me/inbox`)."""
    b = await body_of(request, DecideIn)
    n = _by_app_id(request, app_id, ext_id)
    if n is None:
        return err(404, "Pedido não encontrado.")
    if b is None:
        return err(400, "Dados inválidos.")
    return await decide_item(request, c, n, b, background)


@router.get("/approvals/app/{app_id}/{ext_id}", response_class=HTMLResponse)
async def approval_by_app_id(
    request: Request, app_id: str, ext_id: str, c: InboxCtx = Depends(ctx)
) -> Response:
    """Stable link by the app's own id (`approval_url()` in the SDK): the app never learns the hub's `i:N`. Same
    visibility as the page: a non-participant gets its 404."""
    n = _by_app_id(request, app_id, ext_id)
    if n is not None:
        return RedirectResponse(f"/approvals/i:{n}", status_code=303)
    return await approval_page(request, "-", c)


@router.get("/approvals/{item_id}/attachments/{att_id}")
async def approval_attachment(request: Request, item_id: str, att_id: str) -> Response:
    """One attachment of a request, for its participants only (else 404); always a download, never shown inline."""
    found = _visible(request, item_id)
    shown = found[1]["approval"].get("attachments", []) if found else []
    att = next((a for a in shown if a["id"] == att_id), None)
    if found is None or att is None:
        return err(404, "Anexo não encontrado.")
    try:
        length, stream = await cast(ApprovalFiles, request.app.state.approval_files).open(att_id)
    except StorageError as e:
        return err(e.status, e.message)
    it = found[1]
    await request.app.state.admin.audit(
        request.state.user["name"], "Aprovações: anexo baixado", f"{it['title']} · {att['name']}", icon="users",
        scope=it["app"],
    )  # fmt: skip
    headers = {
        "content-disposition": f"attachment; filename*=UTF-8''{quote(att['name'], safe='')}",
        "x-content-type-options": "nosniff",
        "cache-control": "private, no-store",
    } | ({"content-length": str(length)} if length is not None else {})
    return StreamingResponse(stream, media_type=att["content_type"], headers=headers)
