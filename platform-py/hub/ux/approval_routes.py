"""Approvals API (`/api/me/approvals*`): the requests a person decides, asked for or decided, and the detail
(stages and history) for participants. Deciding goes through the Inbox route (`/api/me/inbox/{id}/decide`)."""

from __future__ import annotations

from typing import Any, cast

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

from hub.ux import approval_flow as flow
from hub.ux.inbox import InboxStore, Who, can_decide, targets
from hub.ux.inbox_routes import err, who_of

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
    }


def _app_name(request: Request, app_id: str) -> str:
    e = request.app.state.gateway.registry.get(app_id)
    return str(e.name) if e else app_id


def _approvals(request: Request) -> list[tuple[int, dict[str, Any]]]:
    inbox = cast(InboxStore, request.app.state.inbox)
    return [(i, it) for i, it in inbox.items.items() if it["kind"] == "approval" and it["approval"]]


router = APIRouter()


@router.get("/api/me/approvals")
async def approvals_list(request: Request) -> Response:
    who = who_of(request)
    rows = [
        approval_row(i, it, who, _app_name(request, it["app"]))
        for i, it in _approvals(request)
        if _listed(it, who)
    ]
    return JSONResponse({"items": sorted(rows, key=lambda r: -int(r["at"]))[:200]})


@router.get("/api/me/approvals/{item_id}")
async def approval_get(request: Request, item_id: str) -> Response:
    n = item_id.removeprefix("i:")
    inbox = cast(InboxStore, request.app.state.inbox)
    it = inbox.item(int(n)) if n.isdigit() else None
    who = who_of(request)
    if not it or it["kind"] != "approval" or not it["approval"] or not _may_see(it, who):
        return err(404, "Pedido não encontrado.")
    return JSONResponse(approval_detail(int(n), it, who, _app_name(request, it["app"])))
