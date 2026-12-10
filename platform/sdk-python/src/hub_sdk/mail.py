"""E-mail from the hub's service mailbox (Microsoft Graph), through the broker.

.. code-block:: python

    from hub_sdk import mail

    await mail.send(["ana@contoso.com"], "Pedido aprovado", html="<p>Seu pedido foi aprovado.</p>",
                    attachments=[mail.Attachment("pedido.pdf", pdf_bytes, "application/pdf")])

- The app must be **bound** (app × environment) to the hub's e-mail connection; the hub sends from that
  connection's single mailbox and never hands the credential to the app.
- Uses ``HUB_STORAGE_URL`` + ``HUB_STORAGE_TOKEN`` (``POST /_hub/mail``); the hub limits e-mails per hour per app
  and audits recipients count and subject (never the body).
- Limits: up to 50 ``to`` and 100 recipients in total, subject up to 255 characters, about 3 MB per message with
  the attachments.
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from hub_sdk.storage import StorageError, _call, _error, _retry_after

__all__ = ["Attachment", "MailError", "send"]


class MailError(StorageError):
    """The hub refused or could not send: ``status`` (400 invalid message, 403 app not bound, 413 too large,
    429 hourly limit with ``retry_after``, 502/503 provider) and the hub's ``message``."""


@dataclass(frozen=True)
class Attachment:
    name: str
    content: bytes
    content_type: str = "application/octet-stream"


def _list(v: str | Iterable[str]) -> list[str]:
    return [v] if isinstance(v, str) else list(v)


async def send(
    to: str | Iterable[str],
    subject: str,
    html: str | None = None,
    text: str | None = None,
    cc: Iterable[str] = (),
    bcc: Iterable[str] = (),
    reply_to: str | None = None,
    attachments: Sequence[Attachment] = (),
) -> None:
    """Sends one e-mail from the hub's service mailbox; raises :class:`MailError` when the hub refuses."""
    if html is None and text is None:
        raise ValueError("informe o corpo do e-mail: html ou text")
    base, token = os.environ.get("HUB_STORAGE_URL", ""), os.environ.get("HUB_STORAGE_TOKEN", "")
    if not base or len(token) < 16:
        raise MailError(503, "E-mail indisponível: vincule o app à conexão de e-mail do hub e reinicie-o.")
    body: dict[str, object] = {"to": _list(to), "cc": list(cc), "bcc": list(bcc), "subject": subject}
    body |= {"html": html, "text": text, "attachments": [_attachment(a) for a in attachments]}
    if reply_to is not None:
        body["reply_to"] = reply_to
    await _post(base, token, body)


async def _post(base: str, token: str, body: dict[str, object]) -> None:
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    try:
        conn, resp = await _call(
            "POST", f"{base.rstrip('/')}/_hub/mail", headers, json.dumps(body).encode(), 60.0
        )
    except StorageError as e:  # the broker is unreachable
        raise MailError(e.status, e.message, e.retry_after) from e
    try:
        raw = await asyncio.to_thread(resp.read)
    finally:
        conn.close()
    if resp.status >= 300:
        err = _error(resp.status, raw, _retry_after(resp))
        raise MailError(err.status, err.message, err.retry_after)


def _attachment(a: Attachment) -> dict[str, str]:
    return {
        "name": a.name,
        "content_type": a.content_type,
        "content_b64": base64.b64encode(a.content).decode(),
    }
