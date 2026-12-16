"""Actionable Messages (Outlook) on the approval e-mails - optional, off by default.

On when the admin sets `HUB_AM_ORIGINATOR` (the provider id from the Actionable Email Developer Dashboard),
`HUB_AM_AUDIENCE` (the provider's Application ID URI in Entra) and `HUB_AM_TENANT` (the tenant id). Then each
pending e-mail also carries an Adaptive Card (`<script type="application/adaptivecard+json">` in `<head>`):
Outlook refreshes it when the e-mail is opened and lets the approver approve or reject inside the e-mail. Both
calls come to `POST /am/approvals/{ticket}` (`approval_am_routes`) with Entra's token, checked here: RS256 under
the tenant's keys, `iss`/`tid` = the tenant, `aud` = the Application ID URI, `azp`/`appid` = Microsoft's
Actionable Messages app. The ticket is random per recipient and kept in the request: only that e-mail's recipient
acts. Other mail clients show the HTML body as before."""

from __future__ import annotations

import json
import os
import time
import unicodedata
from dataclasses import dataclass
from typing import Any

import httpx

from hub.auth.entra import SsoError, _split_jwt, rs256_ok
from hub.httpclients import external_client
from hub.storage.graph import Endpoints
from hub.ux.texts import t, tn

ACTION_APP = "48af08dc-f6d2-435f-b2a7-069abd99c086"  # Microsoft's Actionable Messages app (azp/appid)
SKEW = 120
KEYS_TTL = 3600.0
TRANSPORT: httpx.AsyncBaseTransport | None = None
KEYS: dict[str, Any] = {}  # kid -> JWK, plus "_at" (monotonic time of the fetch)
_STATUS = {"approved": "inbox.approved", "rejected": "inbox.rejected", "expired": "inbox.expired"}


@dataclass(frozen=True)
class AmConfig:
    originator: str
    audience: str
    tenant: str


class AmError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status, self.message = status, message


def config() -> AmConfig | None:
    v = [os.getenv(k, "").strip() for k in ("HUB_AM_ORIGINATOR", "HUB_AM_AUDIENCE", "HUB_AM_TENANT")]
    return AmConfig(*v) if all(v) else None


def _status_text(ap: dict[str, Any], lang: str) -> str:
    """The result and who decided it; while waiting, the stage it waits on (a staged request)."""
    text = t(_STATUS.get(ap["status"], "inbox.pending"), lang)
    if ap["status"] in _STATUS:
        return f"{text} · {tn('inbox.decided_by', ap['decided_by'], lang)}" if ap.get("decided_by") else text
    if stages := ap.get("stages"):
        stage = (
            t("approvals.stage_of", lang)
            .replace("{x}", str(ap["stage"] + 1))
            .replace("{n}", str(len(stages)))
        )
        return f"{stage} · {text}"
    return text


def _decide_action(title: str, url: str, decision: str) -> dict[str, Any]:
    body = '{"decision": "' + decision + '", "comment": "{{comment.value}}"}'
    headers = [{"name": "Content-Type", "value": "application/json"}]
    return {
        "type": "Action.Http",
        "title": title,
        "method": "POST",
        "url": url,
        "body": body,
        "headers": headers,
    }


def card(
    it: dict[str, Any], app_name: str, action_url: str, page_url: str, lang: str, decides: bool = True
) -> dict[str, Any]:
    """The request's card: what it is, its status, and Approve/Reject while it waits for this person's decision
    (`decides`: false once their stage is past, e.g. a staged request on its next stage)."""
    ap, cfg = it["approval"], config()
    open_ = decides and ap["status"] in ("pending", "error")
    body: list[dict[str, Any]] = [
        {"type": "TextBlock", "text": it["title"], "weight": "bolder", "size": "medium", "wrap": True},
        {
            "type": "TextBlock",
            "text": f"{app_name} · {tn('inbox.by', it['by'], lang)}",
            "isSubtle": True,
            "wrap": True,
        },
    ]
    if it.get("body"):
        body.append({"type": "TextBlock", "text": it["body"], "wrap": True})
    body.append({"type": "TextBlock", "text": _status_text(ap, lang), "weight": "bolder", "wrap": True})
    actions: list[dict[str, Any]] = []
    if open_:
        body.append(
            {
                "type": "Input.Text",
                "id": "comment",
                "placeholder": t("inbox.comment", lang),
                "isMultiline": True,
            }
        )
        actions += [
            _decide_action(t("inbox.approve", lang), action_url, "approve"),
            _decide_action(t("inbox.reject", lang), action_url, "reject"),
        ]
    actions.append({"type": "Action.OpenUrl", "title": t("mail.ap_open", lang), "url": page_url})
    auto = {"type": "Action.Http", "method": "POST", "url": action_url, "body": ""}
    return {
        "type": "AdaptiveCard",
        "version": "1.0",
        "originator": cfg.originator if cfg else "",
        "autoInvokeAction": auto,
        "body": body,
        "actions": actions,
    }


def with_card(html: str, c: dict[str, Any]) -> str:
    """The e-mail's HTML with the card in `<head>` (`</` escaped: the JSON never closes the script early)."""
    raw = json.dumps(c, ensure_ascii=False).replace("</", "<\\/")
    return f'<html><head><script type="application/adaptivecard+json">{raw}</script></head><body>{html}</body></html>'


async def _keys(tenant: str, refresh: bool) -> dict[str, Any]:
    if refresh or not KEYS or time.monotonic() - float(KEYS.get("_at", 0)) > KEYS_TTL:
        url = f"{Endpoints.from_env().login}/{tenant}/discovery/v2.0/keys"
        async with external_client(transport=TRANSPORT, timeout=10.0) as c:
            r = await c.get(url)
            r.raise_for_status()
        KEYS.clear()
        KEYS.update({k["kid"]: k for k in r.json().get("keys", []) if k.get("kty") == "RSA"})
        KEYS["_at"] = time.monotonic()
    return KEYS


def _claims_ok(claims: dict[str, Any], cfg: AmConfig) -> bool:
    now, tid = int(time.time()), cfg.tenant
    issuers = (f"https://login.microsoftonline.com/{tid}/v2.0", f"https://sts.windows.net/{tid}/")
    fresh = int(claims.get("exp", 0)) >= now - SKEW and int(claims.get("nbf", 0)) <= now + SKEW
    app = claims.get("azp") or claims.get("appid")
    return bool(
        fresh
        and claims.get("tid") == tid
        and claims.get("iss") in issuers
        and claims.get("aud") == cfg.audience
        and app == ACTION_APP
    )


async def acting_email(authorization: str, cfg: AmConfig) -> str:
    """The e-mail of who acted in Outlook, from Entra's token; `AmError(401)` for anything out of shape."""
    scheme, _, raw = authorization.partition(" ")
    if scheme.lower() != "bearer" or not raw:
        raise AmError(401, "Sem token.")
    try:
        h64, c64, s64, header, claims = _split_jwt(raw.strip())
        kid = str(header.get("kid", ""))
        key = (await _keys(cfg.tenant, False)).get(kid) or (await _keys(cfg.tenant, True)).get(kid)
    except (SsoError, httpx.HTTPError) as e:
        raise AmError(401, "Token inválido.") from e
    if not key or not rs256_ok(key, f"{h64}.{c64}".encode(), s64) or not _claims_ok(claims, cfg):
        raise AmError(401, "Token inválido.")
    email = str(claims.get("preferred_username") or claims.get("upn") or claims.get("email") or "")
    return email.strip().lower()


def status_header(message: str) -> dict[str, str]:
    """`CARD-ACTION-STATUS`: Outlook shows it to the person; plain ASCII (a header: accents folded, no markup)."""
    ascii_ = unicodedata.normalize("NFKD", message).encode("ascii", "ignore").decode()
    return {"CARD-ACTION-STATUS": "".join(c for c in ascii_ if c.isprintable())[:200]}
