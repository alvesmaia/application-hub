"""E-mail through the hub's single `mail` connection (one fixed service mailbox).

`MailMessage` validates a message at the edge; `send` delivers it through Graph. The broker route
(`/_hub/mail`, apps) checks the binding and the hourly limit first; hub features (approval notifications) call
`send(store, MailMessage(...))` directly, with no binding."""

from __future__ import annotations

import base64
import binascii
import re
from typing import TYPE_CHECKING, Annotated, Any, TypedDict, cast

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from hub.connections.conn_model import ConnError as ConnError
from hub.storage.graph_mail import MailClient

if TYPE_CHECKING:
    from hub.connections.store import ConnStore

MAX_MAIL_PER_HOUR = 10_000
MAX_RECIPIENTS = 100
_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
_EMAIL = re.compile(rf"[A-Za-z0-9.!#$%&'*+/=?^_`{{|}}~-]+@{_LABEL}(?:\.{_LABEL})+")


def valid_email(s: str) -> bool:
    return len(s) <= 254 and _EMAIL.fullmatch(s) is not None


def _address(s: str) -> str:
    s = s.strip()
    if not valid_email(s):
        raise ValueError(f"endereço de e-mail inválido: {s[:80]!r} (esperado nome@dominio.com)")
    return s


def _plain_line(s: str) -> str:
    if any(ord(c) < 32 or ord(c) == 127 for c in s):
        raise ValueError("assunto sem quebras de linha nem caracteres de controle")
    return s


def _base64(s: str) -> str:
    try:
        base64.b64decode(s, validate=True)
    except (binascii.Error, ValueError) as e:
        raise ValueError(f"content_b64 não é base64 válido ({len(s)} caracteres)") from e
    return s


Address = Annotated[str, AfterValidator(_address)]


class MailAttachment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Annotated[str, AfterValidator(_plain_line)] = Field(min_length=1, max_length=255)
    content_type: Annotated[str, AfterValidator(_plain_line)] = Field(
        default="application/octet-stream", max_length=200
    )
    content_b64: Annotated[str, AfterValidator(_base64)] = Field(min_length=1)


class MailMessage(BaseModel):
    """Recipients may be anyone (people without a hub account included); the body is HTML or text."""

    model_config = ConfigDict(extra="forbid")
    to: list[Address] = Field(min_length=1, max_length=50)
    cc: list[Address] = Field(default_factory=list, max_length=MAX_RECIPIENTS)
    bcc: list[Address] = Field(default_factory=list, max_length=MAX_RECIPIENTS)
    subject: Annotated[str, AfterValidator(_plain_line)] = Field(min_length=1, max_length=255)
    html: str | None = Field(default=None, max_length=1_000_000)
    text: str | None = Field(default=None, max_length=1_000_000)
    reply_to: Address | None = None
    attachments: list[MailAttachment] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def _shape(self) -> MailMessage:
        if self.recipients() > MAX_RECIPIENTS:
            raise ValueError(
                f"{self.recipients()} destinatários; o máximo é {MAX_RECIPIENTS} (to + cc + bcc)"
            )
        if self.html is None and self.text is None:
            raise ValueError("informe o corpo: html ou text")
        return self

    def recipients(self) -> int:
        return len(self.to) + len(self.cc) + len(self.bcc)

    def graph(self) -> dict[str, Any]:
        """Graph `message` resource (`html` wins when both bodies are given)."""
        people = lambda xs: [{"emailAddress": {"address": a}} for a in xs]  # noqa: E731
        body = {"contentType": "HTML", "content": self.html} if self.html is not None else None
        out: dict[str, Any] = {
            "subject": self.subject,
            "body": body or {"contentType": "Text", "content": self.text},
            "toRecipients": people(self.to),
            "ccRecipients": people(self.cc),
            "bccRecipients": people(self.bcc),
            "attachments": [
                {
                    "@odata.type": "#microsoft.graph.fileAttachment",
                    "name": a.name,
                    "contentType": a.content_type,
                    "contentBytes": a.content_b64,
                }
                for a in self.attachments
            ],
        }
        if self.reply_to:
            out["replyTo"] = people([self.reply_to])
        return out


def mail_connection(store: ConnStore) -> dict[str, Any] | None:
    return next((c for c in store.all() if c["kind"] == "mail"), None)


class Sent(TypedDict):
    connection: dict[str, Any]
    request_id: str  # Graph's request-id ("" when absent)


async def send(store: ConnStore, msg: MailMessage) -> Sent:
    """Sends `msg` from the service mailbox; returns the connection used and Graph's request id. Raises `ConnError`
    (503) when no mail connection exists and `StorageError` when Graph refuses."""
    c = mail_connection(store)
    if c is None:
        raise ConnError("Nenhuma conexão de e-mail configurada no hub (Aplicações › Conexões).", 503)
    rid = await cast(MailClient, store.backend(c)).send_mail(msg.graph())
    return Sent(connection=c, request_id=rid)
