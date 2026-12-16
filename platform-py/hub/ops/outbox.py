"""Collects the apps' outbox (`GET {upstream}/{id}/_hub/outbox`, internal token, internal network): `audit` events go to the
audit log, `notification`/`approval_request` to the Inbox (and the SSE). Effect exactly once, in this order per page:
1. writes to the audit log (durable, with `source`); 2. records the ids "written, awaiting confirmation"; 3. confirms to the app
(`POST …/ack`, only the leader with a valid fence). A redelivery (a drop between 1 and 3) is deduplicated by the record and by `source`.
Only the leader collects."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable
from typing import Any

import httpx
from fastapi import FastAPI

from hub.admin.store import OutboxIngest, Receipt
from hub.ops.leader import Leader
from hub.ops.outbox_rate import InboxRate
from hub.ux import approval_expiry as expiry
from hub.ux import approval_files, approval_mail
from hub.ux import approval_flow as flow
from hub.ux.applink import safe_app_link
from hub.ux.inbox import InboxError, approval_of, item_of, now_ms

TOKEN_HEADER, PAGE, MAX_BODY = "x-hub-internal-token", 200, 1 << 20
_ADMIN_PERMS = (1, 2, 3, 4)  # Users, Settings, Audit, Variables
_APPROVAL_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,80}$")
RoleFilter = Callable[[list[str]], list[str]]


def valid_event_id(i: str) -> bool:
    return 0 < len(i) <= 80 and i.isascii() and i.isprintable() and " " not in i


def cut(s: Any, n: int) -> str:
    return "".join(c for c in str(s or "") if c.isprintable())[:n]


def str_list(v: Any, n: int) -> list[str]:
    return [
        t for x in (v if isinstance(v, list) else []) if isinstance(x, str) and (t := cut(x.strip(), 120))
    ][:n]


def allowed_roles(asked: list[str], declared: list[str], admin: list[str]) -> list[str]:
    """Roles an app can address: those in the manifest (`notify_roles`) or, with no declaration, any non-administrative one."""

    def norm(s: str) -> str:
        return s.strip().lower()

    pool = {norm(d) for d in declared}
    blocked = {norm(a) for a in admin}
    return [r for r in asked if (norm(r) in pool if pool else norm(r) not in blocked)]


def approval_from(ev: dict[str, Any], allow_roles: RoleFilter) -> dict[str, Any] | bool | None:
    """The item's `approval`: `None` for a notice, `False` when its `stages` or `attachments` (upload ids, bound
    by `InboxStore.push`) are invalid (the item is dropped)."""
    m: dict[str, Any] = ev["meta"] if isinstance(ev.get("meta"), dict) else {}
    aid = str(m.get("approval_id") or "")
    if ev.get("kind") != "approval_request" or not _APPROVAL_ID.match(aid):
        return None
    ids = approval_files.ids_of(m.get("attachments"))
    ap = (
        approval_of(aid)
        if "stages" not in m
        else flow.staged_approval(approval_of(aid), m["stages"], allow_roles)
    )
    deadline = expiry.deadline_of(m.get("expires_at"), now_ms())
    if ap is None or ids is None or deadline is False:
        return False
    if deadline:
        ap = ap | {"expires_at": deadline}
    if m.get("open_in_app") is True:  # the e-mail opens the app's link with the request as a modal
        ap = ap | {"open_in_app": True}
    if tpl := approval_mail.template_of(m.get("mail")):
        ap = ap | {"mail": tpl}
    return ap | {"attachments": ids} if ids else ap


def item_from_notice(
    app: str, ev: dict[str, Any], roles: list[str], allow_roles: RoleFilter = list
) -> dict[str, Any] | None:
    """Inbox item; `None` when all requested recipients were refused (never falls back to "who caused it" by mistake)
    or the stages are invalid; `allow_roles` keeps the stage roles the app may address."""
    m: dict[str, Any] = ev["meta"] if isinstance(ev.get("meta"), dict) else {}
    to_users = str_list(m.get("to_users"), 50)
    if str_list(m.get("to_roles"), 20) and not roles and not to_users:
        return None
    level = m.get("level") if m.get("level") in ("success", "warning", "error") else "info"
    approval = approval_from(ev, allow_roles)
    if approval is False:
        return None
    return item_of(
        "notification" if approval is None else "approval",
        app,
        cut(m.get("title"), 120).strip() or "Notificação",
        body=cut(m.get("body"), 500),
        link=safe_app_link(app, str(m.get("link") or "")),
        level=level,
        at=int(ev["at"]) if int(ev.get("at") or 0) > 0 else now_ms(),
        source=f"{app}:{ev['event_id']}",
        by=cut(ev.get("user"), 120),
        to_users=to_users,
        to_roles=roles,
        approval=approval,
    )


class Outbox:
    def __init__(self, app: FastAPI, client: httpx.AsyncClient, leader: Leader, ingest: OutboxIngest) -> None:
        self.app, self.client, self.leader, self.ingest = app, client, leader, ingest
        self.last_err: dict[str, str] = {}
        self.task: asyncio.Task[None] | None = None
        self.rate = InboxRate.from_env()

    def _warn(self, app_id: str, msg: str) -> None:
        self.app.state.admin.logs.add("WARN", app_id, "plataforma", msg, "hub")

    def _roles(self, app_id: str, asked: list[str]) -> list[str]:
        e = self.app.state.gateway.registry.get(app_id)
        mf = e.manifest if e else None
        declared = list(
            getattr(mf, "notify_roles", None)
            or ((mf.model_extra or {}).get("notify_roles") if mf else None)
            or []
        )
        admin = [
            r["name"]
            for r in self.app.state.roles
            if any(len(r.get("permissions", [])) > i and r["permissions"][i] for i in _ADMIN_PERMS)
        ]
        return allowed_roles(asked, declared, admin)

    def _discard(self, app_id: str, reason: str) -> Receipt:
        self._warn(app_id, f"[inbox] {reason}; descartado")
        return {"result": "discarded", "reason": reason}

    def _notice(self, app_id: str, ev: dict[str, Any]) -> Receipt:
        meta: dict[str, Any] = ev["meta"] if isinstance(ev.get("meta"), dict) else {}
        roles = self._roles(app_id, str_list(meta.get("to_roles"), 20))
        item = item_from_notice(app_id, ev, roles, lambda asked: self._roles(app_id, asked))
        if item is None:
            return self._discard(app_id, "item sem destinatário permitido ou com etapas/anexos inválidos")
        refused = self.rate.allow(app_id, [*item["to_users"], *(f"@{r}" for r in item["to_roles"])])
        if refused:
            return self._discard(app_id, f"limite de {refused} atingido")
        before = self.app.state.inbox.next_id
        try:
            item_id = self.app.state.inbox.push(item)
        except InboxError as e:
            return self._discard(app_id, f"pedido com anexos inválidos: {cut(e.message, 300)}")
        if item["approval"] and item_id >= before:  # new (a repeated event returns the existing, older id)
            approval_mail.spawn(self.app, item_id, "pending")
        return {"result": "published", "ref": f"i:{item_id}"}

    async def pull_app(self, app_id: str, upstream: str, token: str, after: int) -> dict[str, Any]:
        base = f"{upstream.rstrip('/')}/{app_id}/_hub/outbox"
        events = await self._fetch(base, token, after)
        out = {
            "fetched": len(events),
            "recorded": 0,
            "last_seq": max((int(e["id"]) for e in events), default=after),
        }
        pending, seen = set(await self.ingest.pending(app_id)), []
        results: dict[str, Receipt] = {}
        async with self.app.state.admin.locked() as data:
            in_audit = {
                e["source"] for e in data.get("audit", []) if e.get("scope") == app_id and e.get("source")
            }
        for ev in events:
            eid = str(ev.get("event_id", ""))
            if not valid_event_id(eid):
                self._warn(
                    app_id,
                    f"[auditoria] evento #{ev.get('id')} do outbox com event_id inválido: não gravado nem confirmado",
                )
                continue
            if any(s == eid for s, _ in seen):
                continue
            seen.append((eid, int(ev["id"])))
            if eid not in pending and eid not in in_audit:
                results[eid] = await self._apply(app_id, eid, ev)
                out["recorded"] += results[eid].get("result") == "recorded"
        await self.ingest.recorded(app_id, seen, out["recorded"], results)
        await self._ack(app_id, base, token)
        return out

    async def _fetch(self, base: str, token: str, after: int) -> list[dict[str, Any]]:
        r = await self.client.get(
            f"{base}?after={after}&limit={PAGE}", headers={TOKEN_HEADER: token}, timeout=10
        )
        if r.status_code >= 300:
            raise OSError(f"outbox respondeu {r.status_code}")
        if len(r.content) > MAX_BODY:
            raise OSError(f"resposta maior que {MAX_BODY // 1024} KiB")
        return list(r.json()["events"])[:PAGE]

    async def _apply(self, app_id: str, eid: str, ev: dict[str, Any]) -> Receipt:
        """Delivers one new event; returns what became of it (the app gets it with the ack)."""
        if ev.get("kind") in ("notification", "approval_request"):
            return self._notice(app_id, ev)
        if ev.get("kind") != "audit":
            return {"result": "ignored", "reason": f"tipo desconhecido: {cut(ev.get('kind'), 40)}"}
        tgt, det = cut(ev.get("target"), 200), cut(ev.get("detail"), 500)
        user = cut(ev.get("user"), 120).strip() or "desconhecido"
        detail = f"{tgt} · {det}" if tgt and det else tgt or det
        await self.app.state.admin.audit(
            user, cut(ev.get("action"), 80), detail, icon="clock", scope=app_id, source=eid
        )
        return {"result": "recorded"}

    async def _ack(self, app_id: str, base: str, token: str) -> None:
        ids = await self.ingest.pending(app_id)
        if not ids or not await self.leader.checked():
            return
        receipts = await self.ingest.results(app_id)
        for i in range(0, len(ids), 1000):
            chunk = ids[i : i + 1000]
            body = {"ids": chunk, "results": {k: receipts[k] for k in chunk if k in receipts}}
            a = await self.client.post(f"{base}/ack", headers={TOKEN_HEADER: token}, json=body, timeout=10)
            if a.status_code >= 300:
                break
            await self.ingest.acked(app_id, chunk)

    async def tick(self) -> None:
        """One round: each app with an internal token, several pages if there is a backlog."""
        for e in self.app.state.gateway.registry.entries():
            if token := self.app.state.admin.tokens.get(e.id):
                await self._drain(e.id, e.upstream, token)

    async def _drain(self, app_id: str, upstream: str, token: str) -> None:
        after = 0
        for _ in range(20):
            try:
                p = await self.pull_app(app_id, upstream, token, after)
                self.last_err.pop(app_id, None)
                if p["fetched"] < PAGE or p["last_seq"] <= after:
                    break
                after = p["last_seq"]
            except (httpx.HTTPError, OSError, ValueError, KeyError) as ex:
                msg = f"sem resposta ({ex})" if isinstance(ex, httpx.HTTPError) else str(ex)
                if self.last_err.get(app_id) != msg:  # one warning per state change
                    self._warn(app_id, f"[auditoria] outbox indisponível: {msg}")
                    self.last_err[app_id] = msg
                break

    def start(self, every: float) -> None:
        async def loop() -> None:
            while True:
                await asyncio.sleep(every)
                if await self.leader.checked():
                    self.leader.ran("outbox")
                    await self.tick()

        self.task = asyncio.create_task(loop())

    async def stop(self) -> None:
        if self.task:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
