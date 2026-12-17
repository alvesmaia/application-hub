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
import secrets
import time
from collections.abc import Callable
from html import escape
from typing import Any
from urllib.parse import quote

import httpx
from fastapi import FastAPI

from hub.auth.rbac import permissions
from hub.connections import mail
from hub.connections.conn_model import ConnError
from hub.storage import StorageError
from hub.ux import approval_am as am
from hub.ux import approval_flow as flow
from hub.ux.store import Prefs
from hub.ux.texts import parse_lang, t, tn

log = logging.getLogger("hub.approval_mail")
MAX_MAILS = 50
NO_MAIL = "sem conexão de e-mail no hub"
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
    """Listed e-mails/ids first, then the active members of the listed roles; no repeats, never the requester
    (unless `HUB_APPROVALS_ALLOW_SELF=1`)."""
    accounts, roles = _accounts(users), {_norm(r) for r in want["roles"]}
    members = [u["id"] for u in users if roles & {_norm(r) for r in u["roles"]}]
    skip = "" if flow.self_allowed() else _requester_email(it, accounts)
    out: dict[str, str] = {}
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


MAX_TEMPLATE = 200_000


def template_of(raw: Any) -> dict[str, str] | None:
    """The app's template for the pending e-mail (`{"subject", "html"}`); `None` (the hub's own e-mail) when it is
    missing or out of shape. Same trust as `POST /_hub/mail`: the app already sends any HTML through the hub."""
    if not isinstance(raw, dict):
        return None
    subject, html = raw.get("subject", ""), raw.get("html", "")
    if not isinstance(subject, str) or not isinstance(html, str) or not html.strip():
        return None
    return {"subject": subject[:255], "html": html} if len(html) <= MAX_TEMPLATE else None


def _fill(text: str, values: dict[str, str], html: bool) -> str:
    for k, v in values.items():
        text = text.replace("{{" + k + "}}", str(escape(v)) if html else v)
    return text


def _button(url: str, lang: str) -> str:
    return f'<p><a href="{escape(url)}" style="{_BUTTON}">{escape(t("mail.ap_open", lang))}</a></p>'


def styled(tpl: dict[str, str], it: dict[str, Any], url: str, app_name: str, lang: str) -> tuple[str, str]:
    """The app's template filled in: `{{link}}` (the request's page in the hub), `{{title}}`, `{{body}}`,
    `{{requester}}`, `{{app}}`, `{{stage}}`, `{{stage_count}}`; without `{{link}}`, the hub's button goes last."""
    ap = it["approval"]
    staged = flow.is_staged(ap)
    values = {
        "link": url, "title": it["title"], "body": it.get("body", ""), "requester": it["by"], "app": app_name,
        "stage": str(ap["stage"] + 1 if staged else 1), "stage_count": str(len(ap["stages"]) if staged else 1),
    }  # fmt: skip
    subject = _line(_fill(tpl["subject"], values, False))[:255] or default_subject("pending", it, lang)
    html = _fill(tpl["html"], values, True)
    return subject, html if "{{link}}" in tpl["html"] else html + _button(url, lang)


def default_subject(event: str, it: dict[str, Any], lang: str) -> str:
    return t(f"mail.ap_{event}", lang).replace("{n}", _line(it["title"]))[:255]


def request_url(it: dict[str, Any], item_id: int, base: str) -> str:
    """The stable link by the app's own id (`/approvals/app/{app}/{id}`): `i:N` comes back after a restored inbox
    reissues it, so an old e-mail could open another request; a request without the app's id keeps `i:N`. With
    `open_in_app` (and a link) it is the app's own page, where the shell opens the request as a modal."""
    ap = it["approval"] or {}
    if ap.get("open_in_app") and it["link"] and ap.get("ext_id"):
        return in_app_url(f"{base.rstrip('/')}{it['link']}", ap["ext_id"])
    if ext := ap.get("ext_id"):
        return f"{base.rstrip('/')}/approvals/app/{quote(it['app'], safe='')}/{quote(ext, safe='')}"
    return f"{base.rstrip('/')}/approvals/i:{item_id}"


def in_app_url(url: str, approval_id: str) -> str:
    """The app's page with `hub-approval=<id>`: the hub's shell opens the request there as a modal."""
    head, hash_, frag = url.partition("#")
    sep = "&" if "?" in head else "?"
    return f"{head}{sep}hub-approval={quote(approval_id, safe='')}{hash_}{frag}"


def message(
    event: str, it: dict[str, Any], item_id: int, base: str, app_name: str, lang: str
) -> tuple[str, str]:
    """(subject, HTML) of `event` (`pending`, `approved`, `rejected`) in `lang`; a pending one with the app's
    template (`approval_request(..., mail_html=…)`) uses it."""
    url = request_url(it, item_id, base)
    if event == "pending" and (tpl := (it["approval"] or {}).get("mail")):
        return styled(tpl, it, url, app_name, lang)
    subject = default_subject(event, it, lang)
    by = t("inbox.by", lang).replace("{n}", it["by"]) if it["by"] else ""
    parts = [
        f"<p>{escape(t(f'mail.ap_{event}_intro', lang))}</p>",
        f"<p><strong>{escape(it['title'])}</strong><br>{escape(' · '.join(x for x in (app_name, by) if x))}</p>",
    ]
    if event != "pending" and it["approval"]["comment"]:
        parts.append(f"<p>{escape(t('approvals.comment', lang))}: {escape(it['approval']['comment'])}</p>")
    if n := len((it["approval"] or {}).get("attachments", [])):  # the files stay in the hub: only the count
        parts.append(f"<p>{escape(tn('mail.ap_attachments', n, lang))}</p>")
    parts.append(_button(url, lang))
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


def _entry(event: str, to: str, status: int, request_id: str = "", error: str = "") -> dict[str, Any]:
    at = int(time.time() * 1000)
    return {"event": event, "to": to, "status": status, "request_id": request_id, "error": error, "at": at}


async def _send(conns: Any, event: str, email: str, subject: str, html: str) -> dict[str, Any]:
    """One e-mail; its result (HTTP status, Graph's request-id or the reason), never raised."""
    try:
        sent = await mail.send(conns, mail.MailMessage(to=[email], subject=subject, html=html))
    except (ConnError, StorageError) as e:
        return _entry(event, email, e.status, error=str(e)[:200])
    except ValueError as e:
        return _entry(event, email, 400, error=str(e)[:200])
    except httpx.HTTPError as e:
        return _entry(event, email, 502, error=type(e).__name__)
    return _entry(event, email, 202, sent["request_id"])


async def deliver(app: FastAPI, item_id: int, event: str, request_base: str = "") -> None:
    """Sends `event`'s e-mails for the request (one message per person) and keeps each result in the request
    (`approval.mails`, read by the app at `GET /_hub/approvals/{id}`). Without a mail connection each recipient
    gets a 503 entry. Errors are logged and audited (kind only, no addresses or secrets), never raised."""
    conns, it = app.state.conns, app.state.inbox.item(item_id)
    if it is None:
        return
    who = await _who(app, it, event)
    if mail.mail_connection(conns) is None:
        app.state.inbox.log_mails(item_id, [_entry(event, e, 503, error=NO_MAIL) for e, _ in who])
        return
    entry = app.state.gateway.registry.get(it["app"])
    name, base = (str(entry.name) if entry else it["app"]), hub_base(request_base)
    cards = _cards(app, item_id, event, [e for e, _ in who])
    results = [
        await _send(
            conns,
            event,
            e,
            *_with_card(
                message(event, it, item_id, base, name, lang), cards.get(e), it, item_id, base, name, lang
            ),
        )
        for e, lang in who
    ]
    app.state.inbox.log_mails(item_id, results)
    failed = [r for r in results if r["status"] >= 300]
    for r in failed:
        log.warning("approval e-mail for i:%s (%s) not sent: HTTP %s", item_id, event, r["status"])
    if results:
        sent, why = len(results) - len(failed), (f"HTTP {failed[-1]['status']}" if failed else "")
        await _audit(app, it, item_id, event, sent, why)


def _with_card(
    mail_: tuple[str, str],
    ticket: str | None,
    it: dict[str, Any],
    item_id: int,
    base: str,
    name: str,
    lang: str,
) -> tuple[str, str]:
    """(subject, HTML) plus Outlook's actionable card when the recipient has a ticket (`approval_am`)."""
    if not ticket:
        return mail_
    page = request_url(it, item_id, base)
    return mail_[0], am.with_card(mail_[1], am.card(it, name, f"{base}/am/approvals/{ticket}", page, lang))


def _wants_card(app: FastAPI, app_id: str) -> bool:
    """Actionable Messages on in the hub and asked for by the app's manifest (`approvals.outlook_card`)."""
    entry = app.state.gateway.registry.get(app_id)
    return am.config() is not None and bool(
        entry and entry.manifest and entry.manifest.approvals.outlook_card
    )


def _cards(app: FastAPI, item_id: int, event: str, emails: list[str]) -> dict[str, str]:
    """A random ticket per recipient of a pending e-mail, kept in the request before sending, when the card is on
    for this app (`_wants_card`); none otherwise."""
    it = app.state.inbox.item(item_id) or {}
    if event != "pending" or not emails or not _wants_card(app, str(it.get("app", ""))):
        return {}
    tickets = {e: secrets.token_urlsafe(24) for e in emails}
    known = dict(it.get("approval", {}).get("am") or {})
    app.state.inbox.merge_approval(item_id, {"am": known | {tk: e for e, tk in tickets.items()}})
    return tickets


def spawn(app: FastAPI, item_id: int, event: str) -> None:
    """Sends in the background from a running loop (the outbox ingest, which has no request)."""
    task = asyncio.get_running_loop().create_task(deliver(app, item_id, event))
    TASKS.add(task)
    task.add_done_callback(TASKS.discard)
