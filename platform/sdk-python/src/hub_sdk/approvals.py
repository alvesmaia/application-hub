"""Inbox approvals of the hub (wave 9).

1. The app publishes the request to the outbox (:func:`hub_sdk.outbox.approval_request`).
2. The hub shows the request to whoever can decide (permission ``aprovar_solicitacoes``, target of the
   request, app in the user's list; never the requester).
3. The decision comes back over the internal network, with the internal token:
   ``POST /{app}/_hub/approvals/{approval_id}``, ``x-hub-user`` = quem decidiu e corpo
   ``{"decision": "approve"|"reject"|"expire", "comment": "…", "event_id": "evt-…", "decided_at": ms}``.
   A staged request (``stages=`` in :func:`hub_sdk.outbox.approval_request`, built with :func:`stage`) is
   delivered once, with its final result and ``"history"`` (every decision: ``stage``, ``email``, ``name``,
   ``decision``, ``comment``, ``at``); its approvers are whoever the stages list, so the permission is not
   required of them.
4. The SDK validates token, id, decision and the approver's permission; the app's function applies
   (idempotently) and returns ``"approved"``/``"rejected"`` (``"expired"`` for ``decision == "expire"``: the
   request's ``expires_at`` passed; it comes with the hub's identity, so no permission is checked). Already decided → raise
   :class:`AlreadyDecided` (409 with the current state); unknown → :class:`NotFound` (404);
   business rule → :class:`Forbidden` (403).

Attachments: upload each file first with :func:`upload_attachment` (through the broker, so the app needs
``HUB_STORAGE_URL``/``HUB_STORAGE_TOKEN``) and pass the ids in ``approval_request(..., attachments=[...])``.
The hub keeps the files (up to 25 MB each, 10 per request) and its participants download them from the
request's page; an upload not used by a request within 24 h is deleted.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

from hub_sdk.identity import Identity
from hub_sdk.storage import StorageError, _call, _error, _retry_after

APPROVE_PERMISSION = "aprovar_solicitacoes"
_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,80}$")


def valid_id(s: str) -> bool:
    return bool(_ID.match(s))


def approval_url(approval_id: str, app_id: str = "", base: str = "") -> str:
    """The hub's page of this request, by the app's own id (``/approvals/app/{app}/{id}``): for the app's own
    e-mails, screens or buttons. The decision stays in the hub (login, who may decide). ``base`` (default
    ``HUB_PUBLIC_URL``, else a path) makes it absolute; ``app_id`` defaults to ``HUB_APP_ID``."""
    if not valid_id(approval_id):
        raise ValueError(
            f"invalid approval id {approval_id!r}: expected letters, digits, '.', '_', ':' or '-'"
        )
    app = (app_id or os.environ.get("HUB_APP_ID", "")).strip()
    root = (base or os.environ.get("HUB_PUBLIC_URL", "")).strip().rstrip("/")
    return f"{root}/approvals/app/{quote(app, safe='')}/{approval_id}"


@dataclass(frozen=True)
class ApprovalDecision:
    approval_id: str
    decision: str  # "approve" | "reject" | "expire" (the deadline passed: decided by the hub itself)
    comment: str
    event_id: str
    decided_at: int
    approver: Identity
    history: tuple[dict[str, Any], ...] = ()  # staged requests: every decision, in order

    @property
    def status(self) -> str:
        return {"approve": "approved", "expire": "expired"}.get(self.decision, "rejected")


def stage(users: Sequence[str] = (), roles: Sequence[str] = (), rule: str | int = "any") -> dict[str, Any]:
    """One stage of a staged request: ``rule`` = ``"any"`` (first decision closes it), ``"all"`` (every listed
    user, and one member of each listed role) or ``N`` (N approvals). ``users`` are e-mails: the person may not
    have a hub account yet (it is matched on their first sign-in)."""
    approvers = [{"user": u} for u in users] + [{"role": r} for r in roles]
    if not approvers:
        raise ValueError("stage with no approvers: give users= and/or roles=")
    if rule not in ("any", "all") and not (isinstance(rule, int) and rule >= 1):
        raise ValueError(f'invalid rule {rule!r}: use "any", "all" or an int >= 1')
    return {"approvers": approvers, "rule": {"min": rule} if isinstance(rule, int) else rule}


class NotFound(Exception):
    pass


class AlreadyDecided(Exception):
    def __init__(self, status: str) -> None:
        super().__init__(status)
        self.status = status


class Forbidden(Exception):
    pass


ApprovalFn = Callable[[ApprovalDecision], Awaitable[str]]


async def upload_attachment(name: str, content: bytes, content_type: str = "application/octet-stream") -> str:
    """Stores one file in the hub for an approval request; returns its id (``att_…``) for
    ``approval_request(attachments=[...])``. Raises :class:`hub_sdk.storage.StorageError` (400 bad name, 413 too
    large, 429 too many uploads waiting for a request, 503 broker or object store unavailable)."""
    base, token = os.environ.get("HUB_STORAGE_URL", ""), os.environ.get("HUB_STORAGE_TOKEN", "")
    if not base or len(token) < 16:
        raise StorageError(503, "Anexos indisponíveis: o app não tem o broker do hub (HUB_STORAGE_URL).")
    url = f"{base.rstrip('/')}/_hub/approvals/attachments?name={quote(name, safe='')}"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": content_type}
    conn, resp = await _call("POST", url, headers, content, 120.0)
    try:
        raw = await asyncio.to_thread(resp.read)
    finally:
        conn.close()
    if resp.status >= 300:
        raise _error(resp.status, raw, _retry_after(resp))
    return str(json.loads(raw)["id"])


@dataclass(frozen=True)
class MailStatus:
    """One e-mail the hub sent about the request: ``event`` = ``pending`` (to an approver of the stage) or
    ``approved``/``rejected`` (the outcome, to the requester); ``status`` = the hub's HTTP status for the send
    (202 accepted by Microsoft Graph; 4xx/5xx refused, 503 without a mail connection) and ``error`` its reason."""

    event: str
    to: str
    status: int
    request_id: str = ""  # Graph's request-id, for the tenant's admin
    error: str = ""
    at: int = 0  # ms since the epoch

    @property
    def ok(self) -> bool:
        return self.status < 300


@dataclass(frozen=True)
class ApprovalStatus:
    approval_id: str
    ref: str  # the Inbox item, "i:<id>"
    status: str  # "pending" | "sending" | "approved" | "rejected" | "expired" | "error"
    stage: int | None
    mails: tuple[MailStatus, ...]
    expires_at: int = 0  # ms since the epoch; 0 without a deadline


async def status(approval_id: str) -> ApprovalStatus:
    """The app's request as the hub keeps it, with the result of each e-mail sent about it (through the broker,
    ``GET /_hub/approvals/{approval_id}``). Raises :class:`NotFound` (not published, discarded or another app's),
    :class:`hub_sdk.storage.StorageError` (401/503) and ``ValueError`` for an invalid id."""
    if not valid_id(approval_id):
        raise ValueError(f"approval_id inválido: {approval_id!r} (até 80 de A-Z a-z 0-9 _ . : -)")
    base, token = os.environ.get("HUB_STORAGE_URL", ""), os.environ.get("HUB_STORAGE_TOKEN", "")
    if not base or len(token) < 16:
        raise StorageError(503, "Status indisponível: o app não tem o broker do hub (HUB_STORAGE_URL).")
    url = f"{base.rstrip('/')}/_hub/approvals/{quote(approval_id, safe='')}"
    conn, resp = await _call("GET", url, {"Authorization": f"Bearer {token}"}, None, 30.0)
    try:
        raw = await asyncio.to_thread(resp.read)
    finally:
        conn.close()
    if resp.status == 404:
        raise NotFound(approval_id)
    if resp.status >= 300:
        raise _error(resp.status, raw, _retry_after(resp))
    return _status_of(json.loads(raw))


def _status_of(d: dict[str, Any]) -> ApprovalStatus:
    mails = tuple(
        MailStatus(**{k: m[k] for k in MailStatus.__dataclass_fields__ if k in m}) for m in d["mails"]
    )
    return ApprovalStatus(
        d["approval_id"], d["ref"], d["status"], d.get("stage"), mails, int(d.get("expires_at") or 0)
    )
