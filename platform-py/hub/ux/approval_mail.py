"""E-mail about approval requests (best effort: it never blocks or fails an ingest or a decision).

Pending for a stage (ingested, or moved to the next stage): the approvers of that stage - the listed e-mails
(with or without a hub account) and the active users holding a listed role; a single-step request, its targets
who may decide. Final outcome: the requester. Never the requester for a pending one. A person with an account may
turn it off (Inbox preferences: the `approval` channel's `mail`); someone without one always gets it. The link
opens `/approvals/{id}`, behind the login: the e-mail carries no approve/reject action."""

from __future__ import annotations

import asyncio
import logging
import os
from collections.abc import Callable
from html import escape
from typing import Any

import httpx
from fastapi import FastAPI

from hub.auth.rbac import permissions
from hub.connections import mail
from hub.connections.conn_model import ConnError
from hub.storage import StorageError
from hub.ux import approval_flow as flow
from hub.ux.store import Prefs
from hub.ux.texts import parse_lang, t, tn

log = logging.getLogger("hub.approval_mail")
MAX_MAILS = 50
FALLBACK_BASE = "http://localhost:8090"  # no HUB_PUBLIC_URL and no request (outbox ingest): the dev address
_BUTTON = (
    "display:inline-block;padding:10px 18px;border-radius:6px;background:#1f6f54;color:#ffffff;"
    "font-weight:600;text-decoration:none"
)

TASKS: set[asyncio.Task[None]] = set()  # running background sends (a reference keeps each alive)

PrefsOf = Callable[[str], Prefs]
Recipient = tuple[str, str]  # (e-mail, language)


def _norm(s: str) -> str:
    return s.strip().lower()


def _anyone(_u: dict[str, Any]) -> bool:
    return True


def wanted(it: dict[str, Any]) -> dict[str, list[str]]:
    """Who may decide now: the current stage's e-mails/roles, or a single-step request's targets."""
    ap = it["approval"]
    if flow.is_staged(ap):
        return flow.current_approvers(ap)
    return {"users": list(it["to_users"]), "roles": list(it["to_roles"])}


def _accounts(users: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {_norm(k): u for u in users for k in (u["id"], u.get("email") or "") if k.strip()}


def _recipient(
    key: str,
    accounts: dict[str, dict[str, Any]],
    prefs: PrefsOf,
    may_decide: Callable[[dict[str, Any]], bool],
) -> Recipient | None:
    """(e-mail, language) of an e-mail or user id; `None` when it is not an address, the account is inactive,
    may not decide or turned the e-mail off."""
    u = accounts.get(_norm(key))
    email = _norm(u.get("email") or "") if u else _norm(key)
    if not mail.valid_email(email) or (u and not (u["active"] and may_decide(u))):
        return None
    p = prefs(u["id"]) if u else None
    if p and not p.channel("approval").mail:
        return None
    return email, (parse_lang(p.lang) if p and p.lang else None) or "pt-BR"


def _requester_email(it: dict[str, Any], accounts: dict[str, dict[str, Any]]) -> str:
    u = accounts.get(_norm(it["by_id"])) or accounts.get(_norm(it["by"]))
    return _norm(u.get("email") or "") if u else _norm(it["by"])


def recipients(
    want: dict[str, list[str]],
    it: dict[str, Any],
    users: list[dict[str, Any]],
    prefs: PrefsOf,
    may_decide: Callable[[dict[str, Any]], bool] = _anyone,
) -> list[Recipient]:
    """Listed e-mails/ids first, then the active members of the listed roles; no repeats, never the requester."""
    accounts, roles = _accounts(users), {_norm(r) for r in want["roles"]}
    members = [u["id"] for u in users if roles & {_norm(r) for r in u["roles"]}]
    skip, out = _requester_email(it, accounts), dict[str, str]()
    for key in [*want["users"], *members]:
        r = _recipient(key, accounts, prefs, may_decide)
        if r and r[0] != skip:
            out.setdefault(r[0], r[1])
    return list(out.items())[:MAX_MAILS]


def requester_of(it: dict[str, Any], users: list[dict[str, Any]], prefs: PrefsOf) -> list[Recipient]:
    accounts = _accounts(users)
    r = _recipient(it["by_id"] or it["by"], accounts, prefs, _anyone)
    return [r] if r else []


def event_after(stage_before: int | None, it: dict[str, Any]) -> str | None:
    """What a decision on an app's request calls for: `pending` (moved to the next stage), `approved`/`rejected`
    (the app took the final result) or nothing."""
    ap = it["approval"]
    if it["kind"] != "approval" or not ap:
        return None
    if ap["status"] in ("approved", "rejected"):
        return str(ap["status"])
    moved = flow.is_staged(ap) and ap["status"] == "pending" and ap["stage"] != stage_before
    return "pending" if moved else None


def _line(s: str) -> str:
    return "".join(c for c in s if c.isprintable())


def message(
    event: str, it: dict[str, Any], item_id: int, base: str, app_name: str, lang: str
) -> tuple[str, str]:
    """(subject, HTML) of `event` (`pending`, `approved`, `rejected`) in `lang`."""
    subject = t(f"mail.ap_{event}", lang).replace("{n}", _line(it["title"]))[:255]
    url = f"{base.rstrip('/')}/approvals/i:{item_id}"
    by = t("inbox.by", lang).replace("{n}", it["by"]) if it["by"] else ""
    parts = [
        f"<p>{escape(t(f'mail.ap_{event}_intro', lang))}</p>",
        f"<p><strong>{escape(it['title'])}</strong><br>{escape(' · '.join(x for x in (app_name, by) if x))}</p>",
    ]
    if event != "pending" and it["approval"]["comment"]:
        parts.append(f"<p>{escape(t('approvals.comment', lang))}: {escape(it['approval']['comment'])}</p>")
    if n := len((it["approval"] or {}).get("attachments", [])):  # the files stay in the hub: only the count
        parts.append(f"<p>{escape(tn('mail.ap_attachments', n, lang))}</p>")
    parts.append(f'<p><a href="{escape(url)}" style="{_BUTTON}">{escape(t("mail.ap_open", lang))}</a></p>')
    return subject, "".join(parts)


def hub_base(request_base: str = "") -> str:
    return os.getenv("HUB_PUBLIC_URL", "").strip().rstrip("/") or request_base.rstrip("/") or FALLBACK_BASE


def _may_decide(app: FastAPI, it: dict[str, Any]) -> Callable[[dict[str, Any]], bool]:
    """A staged request's approvers need no permission; a single-step one asks `aprovar_solicitacoes` and the app."""
    if flow.is_staged(it["approval"]):
        return _anyone

    def may(u: dict[str, Any]) -> bool:
        perms, apps = permissions(u, app.state.roles)
        return "aprovar_solicitacoes" in perms and (apps is None or it["app"] in apps)

    return may


async def _who(app: FastAPI, it: dict[str, Any], event: str) -> list[Recipient]:
    async with app.state.auth.locked() as d:
        users = [dict(u) for u in d["users"]]
    if event != "pending":
        return requester_of(it, users, app.state.ux.prefs)
    return recipients(wanted(it), it, users, app.state.ux.prefs, _may_decide(app, it))


async def _audit(app: FastAPI, it: dict[str, Any], item_id: int, event: str, sent: int, failed: str) -> None:
    detail = f"{it['app']} · i:{item_id} · {event} · {sent} enviado(s)" + (
        f" · falha: {failed}" if failed else ""
    )
    title = "E-mail de aprovação falhou" if failed and not sent else "E-mail de aprovação enviado"
    await app.state.admin.audit("plataforma", title, detail, icon="users")


async def deliver(app: FastAPI, item_id: int, event: str, request_base: str = "") -> None:
    """Sends `event`'s e-mails for the request (one message per person); skipped when there is no mail connection.
    Errors are logged and audited (kind only, no addresses or secrets), never raised."""
    conns, it = app.state.conns, app.state.inbox.item(item_id)
    if it is None or mail.mail_connection(conns) is None:
        return
    entry = app.state.gateway.registry.get(it["app"])
    name, base = (str(entry.name) if entry else it["app"]), hub_base(request_base)
    sent, failed = 0, ""
    for email, lang in await _who(app, it, event):
        subject, html = message(event, it, item_id, base, name, lang)
        try:
            await mail.send(conns, mail.MailMessage(to=[email], subject=subject, html=html))
            sent += 1
        except (ConnError, StorageError, ValueError, httpx.HTTPError) as e:
            failed = type(e).__name__
            log.warning("approval e-mail for i:%s (%s) not sent: %s", item_id, event, failed)
    if sent or failed:
        await _audit(app, it, item_id, event, sent, failed)


def spawn(app: FastAPI, item_id: int, event: str) -> None:
    """Sends in the background from a running loop (the outbox ingest, which has no request)."""
    task = asyncio.get_running_loop().create_task(deliver(app, item_id, event))
    TASKS.add(task)
    task.add_done_callback(TASKS.discard)
