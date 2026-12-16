"""`POST /am/approvals/{ticket}`: Outlook's calls for the approval card (`approval_am`) - the refresh when the
e-mail is opened (no decision in the body) and Approve/Reject. Public route (no session): Entra's token says who
acted, the ticket says which request and which recipient, and that person's hub account decides by the same rules
as the Inbox. Off (404) unless Actionable Messages is configured."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from fastapi.responses import JSONResponse, Response

from hub.gate import _set_principal
from hub.ux import approval_am as am
from hub.ux import approval_mail
from hub.ux.inbox import InboxError, can_decide
from hub.ux.inbox_routes import DecideIn, InboxCtx, ctx, decide_and_mail, who_of

router = APIRouter()


def _ticket(c: InboxCtx, ticket: str) -> tuple[int, str] | None:
    """(item id, recipient e-mail) of a card's ticket."""
    for n, it in c.inbox.items.items():
        if email := ((it.get("approval") or {}).get("am") or {}).get(ticket):
            return n, str(email)
    return None


def _refused(status: int, message: str) -> Response:
    return JSONResponse({"error": message}, status_code=status, headers=am.status_header(message))


async def _account(request: Request, email: str) -> dict[str, Any] | None:
    async with request.app.state.auth.locked() as d:
        u = next(
            (dict(u) for u in d["users"] if (u.get("email") or "").lower() == email and u["active"]), None
        )
    return u


def _decision(raw: bytes) -> DecideIn | None:
    """`None` for the refresh (empty body or no decision); invalid JSON or decision → `ValueError`."""
    body = json.loads(raw) if raw.strip() else {}
    if not isinstance(body, dict) or not body.get("decision"):
        return None
    return DecideIn.model_validate(body)


def _card(request: Request, c: InboxCtx, n: int, ticket: str) -> Response:
    it = c.inbox.items[n]
    entry = request.app.state.gateway.registry.get(it["app"])
    base = approval_mail.hub_base(str(request.base_url))
    page = approval_mail.request_url(it, n, base)
    name, decides = str(entry.name) if entry else it["app"], can_decide(it, who_of(request))
    body = am.card(it, name, f"{base}/am/approvals/{ticket}", page, request.state.lang, decides)
    return JSONResponse(body, headers={"CARD-UPDATE-IN-BODY": "true"})


@router.post("/am/approvals/{ticket}")
async def am_action(
    request: Request, ticket: str, background: BackgroundTasks, c: InboxCtx = Depends(ctx)
) -> Response:
    cfg, found = am.config(), _ticket(c, ticket)
    if cfg is None or found is None:
        return _refused(404, "Pedido não encontrado.")
    n, recipient = found
    try:
        actor = await am.acting_email(request.headers.get("authorization", ""), cfg)
        b = _decision(await request.body())
    except am.AmError as e:
        return _refused(e.status, e.message)
    except ValueError:
        return _refused(400, "Dados inválidos.")
    user = await _account(request, actor) if actor == recipient else None
    if user is None:
        return _refused(403, "Este e-mail não é seu.")
    _set_principal(request, user, None)
    if b is not None:
        try:
            await decide_and_mail(request, c, n, b, background)
        except InboxError as e:
            return _refused(e.status, e.message)
    return _card(request, c, n, ticket)
