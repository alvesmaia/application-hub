"""Broker route `POST /_hub/approvals/attachments?name=<file name>`: an app uploads one file (raw body,
`Content-Type` and `Content-Length`) for an approval request it is about to publish; the hub keeps it in its
own bucket (`hub.ux.approval_files`) and answers `{"id", "name", "size", "content_type"}` (201). Any app with a
broker token may upload; the audit keeps the name and size, never the content."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, Response

from hub.connections.broker_ctx import (
    BrokerCtx,
    Caller,
    bctx,
    bearer,
    clip,
    declared_length,
    fail,
    limited,
    storage_fail,
    upload_ctype,
    who_of,
)
from hub.storage import Body, StorageError
from hub.ux import approval_files as files

if TYPE_CHECKING:
    from hub.ux.inbox import InboxStore

router = APIRouter()


async def _caller(request: Request, b: BrokerCtx) -> Caller | JSONResponse:
    owner = await b.store.token_owner(bearer(request))
    if owner is None:
        return fail(401, "Token do broker ausente ou inválido.")
    actor, note = who_of(request.headers, b.key, *owner)
    return Caller(*owner, actor, note, {"name": "aprovações"}, None, lambda: None, b.admin)


def _refusal(
    request: Request, name: str, store: files.ApprovalFiles | None, c: Caller
) -> JSONResponse | None:
    if not files.valid_name(name):
        return fail(
            400, f"Nome de arquivo inválido: {clip(name, 60)!r} (letras, números, espaço e . , ( ) + - _)."
        )
    length = declared_length(request)
    if length is None:
        return fail(411, "Envie o Content-Length (o hub não guarda o arquivo inteiro na memória).")
    if length > files.MAX_FILE:
        return fail(413, f"Anexo acima do limite ({files.MAX_FILE // 1024 // 1024} MB).")
    if store is None:
        return fail(503, "Anexos de aprovação indisponíveis neste hub.")
    if store.full(c.app, c.env):
        return fail(429, f"Muitos anexos aguardando o pedido de aprovação (até {files.MAX_UNBOUND}).", 60)
    return None


@router.post("/_hub/approvals/attachments")
async def upload_attachment(request: Request, name: str = "", b: BrokerCtx = Depends(bctx)) -> Response:
    c = await _caller(request, b)
    if isinstance(c, JSONResponse):
        return c
    store = cast(files.ApprovalFiles | None, request.app.state.approval_files)
    if denied := _refusal(request, name, store, c):
        await c.record("Aprovações: anexo recusado", f"{clip(name, 120)} · HTTP {denied.status_code}")
        return denied
    length, ctype = cast(int, declared_length(request)), upload_ctype(request)
    shown = f"{name} · {length} bytes · {clip(ctype, 80)}"
    try:
        att = await cast(files.ApprovalFiles, store).put(
            c.app, c.env, name, ctype, length, Body(limited(request, length))
        )
    except StorageError as e:
        await c.record("Aprovações: anexo falhou", f"{shown} · HTTP {e.status} · {clip(e.message, 200)}")
        return storage_fail(e)
    await c.record("Aprovações: anexo enviado", shown)
    return JSONResponse(att, status_code=201)


def status_view(it: dict[str, Any]) -> dict[str, Any]:
    ap = it["approval"]
    return {
        "approval_id": ap["ext_id"],
        "ref": f"i:{it['id']}",
        "status": ap["status"],
        "stage": ap.get("stage"),
        "expires_at": ap.get("expires_at", 0),
        "mails": ap.get("mails", []),
    }


@router.get("/_hub/approvals/{approval_id}")
async def approval_status(request: Request, approval_id: str, b: BrokerCtx = Depends(bctx)) -> Response:
    """The app's own request: its state and the result of each e-mail the hub sent about it."""
    owner = await b.store.token_owner(bearer(request))
    if owner is None:
        return fail(401, "Token do broker ausente ou inválido.")
    inbox = cast("InboxStore | None", request.app.state.inbox)
    if inbox is None:
        return fail(503, "Aprovações indisponíveis neste hub.")
    it = inbox.approval_of_app(owner[0], approval_id)
    if it is None:
        return fail(
            404, f"Pedido de aprovação desconhecido para o app {owner[0]}: {clip(approval_id, 80)!r}."
        )
    return JSONResponse(status_view(it))
