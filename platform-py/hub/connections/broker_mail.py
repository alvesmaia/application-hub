"""Broker route `POST /_hub/mail`: an app sends e-mail from the hub's service mailbox.

Only apps bound (app × environment of the token) to the single mail connection may send, up to the connection's
`max_per_hour` per app. The audit keeps the recipient count and the subject, never the body nor the attachments."""

from __future__ import annotations

import time
import uuid

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, Response
from pydantic import ValidationError

from hub.api.v1_base import rate_window
from hub.connections import mail
from hub.connections.broker_ctx import BrokerCtx, Caller, bctx, bearer, clip, fail, storage_fail, who_of
from hub.storage import StorageError

router = APIRouter()
MAX_BODY = 6 * 1024 * 1024  # 1 MB of body + 3 MB of attachments in base64, with room for the JSON
HOUR_MS = 3_600_000


async def _caller(request: Request, b: BrokerCtx) -> Caller | JSONResponse:
    owner = await b.store.token_owner(bearer(request))
    if owner is None:
        return fail(401, "Token do broker ausente ou inválido.")
    app, env = owner
    actor, note = who_of(request.headers, b.key, app, env)
    conn = mail.mail_connection(b.store)
    c = Caller(app, env, actor, note, conn or {"name": "e-mail"}, None, lambda: None, b.admin)
    if conn is None or not any(x["app"] == app and x["env"] == env for x in conn["bindings"]):
        await c.record("E-mail: acesso negado", f"{c.conn['name']} · app sem vínculo com a conexão de e-mail")
        return fail(403, "Envio de e-mail não liberado para este app (vincule-o à conexão de e-mail).")
    return c


async def _message(request: Request) -> mail.MailMessage | JSONResponse:
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > MAX_BODY:
        return fail(413, f"E-mail grande demais: {declared} bytes (até {MAX_BODY // 1024 // 1024} MB).")
    try:
        return mail.MailMessage.model_validate_json(await request.body())
    except ValidationError as e:
        err = e.errors()[0]
        where = ".".join(str(p) for p in err["loc"]) or "corpo"
        return fail(400, f"E-mail inválido: {where}: {clip(err['msg'], 200)}")


@router.post("/_hub/mail")
async def send_mail(request: Request, b: BrokerCtx = Depends(bctx)) -> Response:
    c = await _caller(request, b)
    if isinstance(c, JSONResponse):
        return c
    msg = await _message(request)
    if isinstance(msg, JSONResponse):
        return msg
    per = int(c.conn["max_per_hour"])
    if retry := await rate_window(b.store.db, b.rate_memory, "mail", f"{c.app}/{c.env}", per, HOUR_MS):
        await c.record("E-mail: limite por hora", f"{c.conn['name']} · {per}/h · HTTP 429")
        return fail(429, f"Limite de {per} e-mails por hora deste app atingido.", retry)
    n = msg.recipients()
    shown = f"{c.conn['name']} · {n} destinatário{'s' if n > 1 else ''} · assunto: {clip(msg.subject, 120)}"
    try:
        sent = await mail.send(b.store, msg)
    except StorageError as e:
        await c.record("E-mail: falhou", f"{shown} · HTTP {e.status} · {clip(e.admin_text(), 300)}")
        return storage_fail(e)
    receipt = {"id": f"mail-{uuid.uuid4().hex[:16]}", "provider_status": 202, "recipients": n,
               "provider_request_id": sent["request_id"], "sent_at": int(time.time() * 1000)}  # fmt: skip
    await c.record("E-mail enviado", f"{shown} · recibo {receipt['id']}")
    return JSONResponse({"status": "sent", "receipt": receipt}, status_code=202)
