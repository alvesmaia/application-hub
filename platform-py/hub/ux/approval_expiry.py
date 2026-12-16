"""Deadline of an approval request (`expires_at`, ms since the epoch, set by the app in `approval_request`).

The leader's minute sweep marks a pending request past its deadline `expired` (nobody may decide it any more),
mails the requester and tells the app: `POST /{app}/_hub/approvals/{id}` with `{"decision": "expire"}` and the
hub's own identity. A failed call is retried every minute for a day; an app that does not take `expire` (404 or
422: an SDK without it) is not asked again - it reads the status with `hub_sdk.approvals.status()`."""

from __future__ import annotations

import logging
from typing import Any

import httpx
from fastapi import FastAPI

from hub.gateway.identity import Identity
from hub.ux import approval_mail
from hub.ux.applink import internal_token

log = logging.getLogger("hub.approval_expiry")
MAX_AHEAD_MS = 366 * 86_400_000  # a deadline more than a year ahead is a unit mistake (seconds vs ms)
RETRY_MS = 86_400_000
HUB_ACTOR = Identity(user="hub", roles=[], name="Application Hub")  # who "decided" an expiry
FINAL_ANSWERS = (200, 404, 409, 422)  # done, or an app that will never take `expire`


def deadline_of(raw: Any, now: int) -> int | bool | None:
    """`None` without a deadline; the deadline (a past one too: the next sweep expires it); `False` when it is out
    of shape (the request is dropped, like any invalid field)."""
    if raw is None:
        return None
    if isinstance(raw, bool) or not isinstance(raw, int) or raw <= 0 or raw > now + MAX_AHEAD_MS:
        return False
    return raw


def callback_body(it: dict[str, Any]) -> dict[str, Any]:
    ap = it["approval"]
    return {
        "decision": "expire",
        "comment": "",
        "event_id": it["source"].partition(":")[2],
        "decided_at": ap["decided_at"],
    }


async def tell_app(app: FastAPI, it: dict[str, Any]) -> bool:
    """`True` once the app has the expiry (or will never take it); `False` to try again next minute."""
    entry, token = app.state.gateway.registry.get(it["app"]), internal_token(it["app"])
    if entry is None or token is None:
        return True
    url = f"{entry.upstream.rstrip('/')}/{entry.id}/_hub/approvals/{it['approval']['ext_id']}"
    headers = {"x-hub-internal-token": token, "x-hub-user": HUB_ACTOR.header_value()}
    try:
        r = await app.state.inbox_ctx.client.post(url, json=callback_body(it), timeout=8, headers=headers)
    except httpx.HTTPError as e:
        log.warning(
            "expiry of %s:%s not delivered: %s", it["app"], it["approval"]["ext_id"], type(e).__name__
        )
        return False
    if r.status_code not in FINAL_ANSWERS:
        log.warning(
            "expiry of %s:%s: the app answered %s", it["app"], it["approval"]["ext_id"], r.status_code
        )
    return r.status_code in FINAL_ANSWERS


async def sweep(app: FastAPI, now: int) -> None:
    """Expires the requests past their deadline (e-mail to the requester) and tells the app what it still lacks."""
    inbox = app.state.inbox
    for n in inbox.expire_due(now):
        await approval_mail.deliver(app, n, "expired")
    for n in inbox.expired_to_tell():
        it = inbox.items[n]
        if now - int(it["approval"]["decided_at"]) > RETRY_MS or await tell_app(app, it):
            inbox.merge_approval(n, {"notify": None})
