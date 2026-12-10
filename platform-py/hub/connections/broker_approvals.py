"""Broker route `POST /_hub/approvals/attachments?name=<file name>`: an app uploads one file (raw body,
`Content-Type` and `Content-Length`) for an approval request it is about to publish; the hub keeps it in its
own bucket (`hub.ux.approval_files`) and answers `{"id", "name", "size", "content_type"}` (201). Any app with a
broker token may upload; the audit keeps the name and size, never the content."""

from __future__ import annotations

from typing import cast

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
