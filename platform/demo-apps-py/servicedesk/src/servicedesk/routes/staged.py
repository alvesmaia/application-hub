"""Two-stage approval of an open ticket (``POST /servicedesk/requests/{id}/approval``): uploads the ticket summary
to the hub (broker), then publishes the staged request with it, in the transaction that moves the ticket to
"Aguardando". A failed upload changes nothing; an orphan upload (the transaction failed) is swept by the hub."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import Response
from hub_sdk.approvals import upload_attachment
from hub_sdk.identity import identity_of
from hub_sdk.render import html
from hub_sdk.storage import StorageError

from servicedesk import views
from servicedesk.approvals import attachment_text, request_staged_approval
from servicedesk.model import TICKET_COLS
from servicedesk.state import DBERR, State, StateDep, audit_tx, base_of, db_notice, to_i64, user_of
from servicedesk.ui import notice
from servicedesk.views import not_found

router = APIRouter()
TICKET_SQL = f"SELECT {TICKET_COLS} FROM tickets WHERE id = $1"


def _row(t: Any, base: str, kind: str, title: str, text: str, status: int) -> Response:
    return html(
        views.row_html(t, base, f'<div class="hub-row-msg">{notice(kind, title, text)}</div>'), status
    )


async def _publish(st: State, req: Request, t: Any, attachment: str) -> Any | None:
    """The request + audit in one transaction; the updated ticket, or None when it already had an approval."""
    login, name = identity_of(req).user or user_of(req), user_of(req)
    async with st.sdk.pool.acquire() as c, c.transaction():
        if not await request_staged_approval(c, t, login, name, attachment):
            return None
        await audit_tx(c, req, "Aprovação em 2 etapas pedida", t["protocol"], t["title"])
        return await c.fetchrow(TICKET_SQL, t["id"])


async def _ask(st: State, req: Request, t: Any, base: str) -> Response:
    if t["status"] != "Aberto":
        return _row(t, base, "warn", "Aprovação não pedida", "Só chamados abertos pedem aprovação.", 409)
    try:
        att = await upload_attachment(
            f"Chamado {t['protocol']}.txt", attachment_text(t, user_of(req)), "text/plain; charset=utf-8"
        )
    except StorageError as e:
        return _row(t, base, "error", "Anexo não enviado", e.message, 503)
    row = await _publish(st, req, t, att)
    if row is None:
        return _row(
            t, base, "warn", "Aprovação não pedida", "Este chamado já teve um pedido de aprovação.", 409
        )
    return _row(row, base, "ok", "Aprovação pedida", "2 etapas · resumo do chamado anexado", 200)


@router.post("/servicedesk/requests/{tid}/approval")
async def ask_staged_approval(req: Request, tid: str, st: StateDep) -> Response:
    ident, base = to_i64(tid), base_of(req)
    if ident is None:
        return not_found(base)
    if (n := db_notice(st)) is not None:
        return html(n, 503)
    try:
        async with st.sdk.pool.acquire() as c:
            t = await c.fetchrow(TICKET_SQL, ident)
        if t is None:
            return html(notice("warn", "Chamado não encontrado", ""), 404)
        return await _ask(st, req, t, base)
    except DBERR as e:
        return html(notice("error", "Erro ao pedir aprovação", str(e)), 503)
