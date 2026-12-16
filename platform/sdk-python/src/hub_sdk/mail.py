"""E-mail from the hub's service mailbox (Microsoft Graph), through the broker.

.. code-block:: python

    from hub_sdk import mail

    receipt = await mail.send(["ana@contoso.com"], "Pedido aprovado", html="<p>Seu pedido foi aprovado.</p>",
                              attachments=[mail.Attachment("pedido.pdf", pdf_bytes, "application/pdf")])
    # receipt.id ("mail-…", also in the hub's audit trail), receipt.status (202), receipt.recipients,
    # receipt.provider_request_id (Microsoft Graph's request-id, for the tenant's admin), receipt.sent_at (ms)

- The app must be **bound** (app × environment) to the hub's e-mail connection; the hub sends from that
  connection's single mailbox and never hands the credential to the app.
- Uses ``HUB_STORAGE_URL`` + ``HUB_STORAGE_TOKEN`` (``POST /_hub/mail``); the hub limits e-mails per hour per app
  and audits recipients count and subject (never the body).
- Returns a :class:`MailReceipt`; a refusal raises :class:`MailError` with the HTTP ``status``, the ``message`` and
  ``retry_after``. An older hub answers without a receipt: only ``status`` is filled.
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

__all__ = ["Attachment", "MailError", "MailReceipt", "send"]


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


@dataclass(frozen=True)
class MailReceipt:
    """The hub accepted and Microsoft Graph took the message (Graph delivers it afterwards)."""

    id: str  # "mail-…": the same id is in the hub's audit trail ("E-mail enviado")
    status: int  # HTTP status of the hub (202)
    provider_status: int = 0  # HTTP status of Microsoft Graph (202)
    provider_request_id: str = ""  # Graph's request-id: the tenant's admin finds the message with it
    recipients: int = 0
    sent_at: int = 0  # ms since the epoch


def _receipt(status: int, raw: bytes) -> MailReceipt:
    try:
        r = json.loads(raw or b"{}").get("receipt") or {}
    except (ValueError, AttributeError):
        r = {}
    return MailReceipt(
        id=str(r.get("id", "")),
        status=status,
        provider_status=int(r.get("provider_status", 0) or 0),
        provider_request_id=str(r.get("provider_request_id", "")),
        recipients=int(r.get("recipients", 0) or 0),
        sent_at=int(r.get("sent_at", 0) or 0),
    )


async def send(
    to: str | Iterable[str],
    subject: str,
    html: str | None = None,
    text: str | None = None,
    cc: Iterable[str] = (),
    bcc: Iterable[str] = (),
    reply_to: str | None = None,
    attachments: Sequence[Attachment] = (),
) -> MailReceipt:
    """Sends one e-mail from the hub's service mailbox and returns the receipt; raises :class:`MailError` when the
    hub refuses."""
    if html is None and text is None:
        raise ValueError("informe o corpo do e-mail: html ou text")
    base, token = os.environ.get("HUB_STORAGE_URL", ""), os.environ.get("HUB_STORAGE_TOKEN", "")
    if not base or len(token) < 16:
        raise MailError(503, "E-mail indisponível: vincule o app à conexão de e-mail do hub e reinicie-o.")
    body: dict[str, object] = {"to": _list(to), "cc": list(cc), "bcc": list(bcc), "subject": subject}
    body |= {"html": html, "text": text, "attachments": [_attachment(a) for a in attachments]}
    if reply_to is not None:
        body["reply_to"] = reply_to
    return await _post(base, token, body)


async def _post(base: str, token: str, body: dict[str, object]) -> MailReceipt:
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
    return _receipt(resp.status, raw)


def _attachment(a: Attachment) -> dict[str, str]:
    return {
        "name": a.name,
        "content_type": a.content_type,
        "content_b64": base64.b64encode(a.content).decode(),
    }
