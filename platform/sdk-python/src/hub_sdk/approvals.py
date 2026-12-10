"""Inbox approvals of the hub (wave 9).

1. The app publishes the request to the outbox (:func:`hub_sdk.outbox.approval_request`).
2. The hub shows the request to whoever can decide (permission ``aprovar_solicitacoes``, target of the
   request, app in the user's list; never the requester).
3. The decision comes back over the internal network, with the internal token:
   ``POST /{app}/_hub/approvals/{approval_id}``, ``x-hub-user`` = quem decidiu e corpo
   ``{"decision": "approve"|"reject", "comment": "…", "event_id": "evt-…", "decided_at": ms}``.
   A staged request (``stages=`` in :func:`hub_sdk.outbox.approval_request`, built with :func:`stage`) is
   delivered once, with its final result and ``"history"`` (every decision: ``stage``, ``email``, ``name``,
   ``decision``, ``comment``, ``at``); its approvers are whoever the stages list, so the permission is not
   required of them.
4. The SDK validates token, id, decision and the approver's permission; the app's function applies
   (idempotently) and returns ``"approved"``/``"rejected"``. Already decided → raise
   :class:`AlreadyDecided` (409 with the current state); unknown → :class:`NotFound` (404);
   business rule → :class:`Forbidden` (403).
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Any

from hub_sdk.identity import Identity

APPROVE_PERMISSION = "aprovar_solicitacoes"
_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,80}$")


def valid_id(s: str) -> bool:
    return bool(_ID.match(s))


@dataclass(frozen=True)
class ApprovalDecision:
    approval_id: str
    decision: str  # "approve" | "reject"
    comment: str
    event_id: str
    decided_at: int
    approver: Identity
    history: tuple[dict[str, Any], ...] = ()  # staged requests: every decision, in order

    @property
    def status(self) -> str:
        return "approved" if self.decision == "approve" else "rejected"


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
