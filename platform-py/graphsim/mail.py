"""Mail of the simulator: `POST /v1.0/users/{sender}/sendMail` records the message in `sim.outbox`
(listed by `GET /_sim/outbox`) instead of delivering it."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any
from urllib.parse import unquote

from starlette.responses import Response

from graphsim.common import gerr

if TYPE_CHECKING:
    from graphsim.sim import Sim


def send_mail(sim: Sim, method: str, g: str, body: bytes) -> Response:
    sender, _, action = unquote(g[6:]).partition("/")
    if method != "POST" or action != "sendMail":
        return gerr(404, "ResourceNotFound", "rota de usuário desconhecida")
    if sim.cfg.mail_deny:
        return gerr(403, "ErrorAccessDenied", "Access is denied. Check credentials and try again.")
    try:
        msg: dict[str, Any] = json.loads(body)["message"]
    except (ValueError, KeyError, TypeError):
        return gerr(400, "ErrorInvalidRequest", "corpo sem message")
    to = [r.get("emailAddress", {}).get("address") for r in msg.get("toRecipients", [])]
    sim.outbox.append({"from": sender, "subject": msg.get("subject"), "to": to, "message": msg})
    return Response(status_code=202)
