"""Inbox (`/inbox`, `/api/me/inbox*`, SSE `/api/me/stream`) and access requests."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import Any, cast

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, ValidationError, field_validator

from hub.gateway.identity import Identity
from hub.ux import approval_flow as flow
from hub.ux import approval_mail
from hub.ux.applink import internal_token
from hub.ux.approval_view import inbox_row, inbox_tabs
from hub.ux.inbox import InboxError, InboxStore, Who
from hub.ux.pager import paginate
from hub.ux.store import KINDS, UxStore

MAX_STREAMS = 12
FILTERS = ("all", "unread", "approvals", "notifications", "alerts", "archived")


class IdsIn(BaseModel):
    ids: list[str] | None = None
    archived: bool | None = None


class DecideIn(BaseModel):
    decision: str
    comment: str = ""


class AccessIn(BaseModel):
    app: str
    reason: str = ""


class RevokeIn(BaseModel):
    item: int

    @field_validator("item", mode="before")
    @classmethod
    def _item_id(cls, v: object) -> object:
        """Accepts the id as the Inbox shows it (`"i:16"`) or just the number."""
        return int(v.removeprefix("i:")) if isinstance(v, str) and v.removeprefix("i:").isdigit() else v


def err(status: int, msg: str, **headers: str) -> JSONResponse:
    return JSONResponse({"error": msg}, status_code=status, headers=headers)


def who_of(request: Request) -> Who:
    u = request.state.user
    return Who(
        id=u["id"],
        email=u.get("email", ""),
        name=u["name"],
        roles=u["roles"],
        perms=request.state.permissions,
        apps=request.state.apps,
        session=request.state.token is None,
    )


def entries_of(request: Request) -> list[dict[str, Any]]:
    """Inbox items of the requester (with channel preferences and app names)."""
    st = cast(UxStore, request.app.state.ux)
    inbox = cast(InboxStore, request.app.state.inbox)
    who, prefs = who_of(request), st.prefs(request.state.user["id"])
    reg = request.app.state.gateway.registry

    def name(app_id: str) -> str:
        e = reg.get(app_id)
        return str(e.name) if e else app_id

    return inbox.entries(who, request.state.lang, lambda k: prefs.channel(k).in_app, name)


def filter_entries(entries: list[dict[str, Any]], f: str) -> list[dict[str, Any]]:
    keep: dict[str, Callable[[dict[str, Any]], bool]] = {
        "archived": lambda e: e["archived"],
        "unread": lambda e: not e["archived"] and not e["read"],
        "approvals": lambda e: not e["archived"] and e["approval"] is not None,
        "alerts": lambda e: not e["archived"] and e["kind"] == "alert",
        "notifications": lambda e: not e["archived"] and e["kind"] == "notification",
    }
    return [e for e in entries if keep.get(f, lambda x: not x["archived"])(e)]


def bell_of(request: Request, app: str | None = None) -> tuple[int, list[dict[str, Any]]]:
    """Bell counter and items (up to 8, excluding archived ones and those with the channel off); inside an app
    (`app`), only that app's."""
    entries = [e for e in entries_of(request) if app is None or e["app"] == app]
    return InboxStore.unread(entries), [e for e in entries if not e["archived"] and e["in_app"]][:8]


async def _woken(wake: asyncio.Queue[None], debounce: float, keepalive: float) -> bool:
    """False on keepalive timeout; True once woken, after a burst of wake-ups is drained."""
    try:
        await asyncio.wait_for(wake.get(), keepalive)
    except TimeoutError:
        return False
    await asyncio.sleep(debounce)  # junta rajadas
    while not wake.empty():
        wake.get_nowait()
    return True


async def stream_events(
    inbox: InboxStore,
    count: Callable[[], int],
    *,
    debounce: float = 0.25,
    keepalive: float = 15.0,
) -> AsyncIterator[str]:
    """SSE: `ready` and `inbox {"unread": n}`; only resends when the counter changes."""
    wake: asyncio.Queue[None] = asyncio.Queue(maxsize=1)
    inbox.watchers.add(wake)
    try:
        last = count()
        yield "event: ready\ndata: {}\n\n"
        yield f"event: inbox\ndata: {json.dumps({'unread': last})}\n\n"
        while True:
            if not await _woken(wake, debounce, keepalive):
                yield ": keepalive\n\n"
                continue
            if (n := count()) != last:
                last = n
                yield f"event: inbox\ndata: {json.dumps({'unread': n})}\n\n"
    finally:
        inbox.watchers.discard(wake)


@dataclass
class InboxCtx:
    """Inbox dependencies (`app.state.inbox_ctx`); route handlers get it with `Depends(ctx)`."""

    app: FastAPI
    templates: Jinja2Templates
    page_ctx: Callable[[Request], dict[str, Any]]
    client: httpx.AsyncClient
    inbox: InboxStore
    store: UxStore

    async def audit(self, request: Request, title: str, detail: str) -> None:
        if admin := getattr(self.app.state, "admin", None):
            await admin.audit(request.state.user["name"], title, detail, icon="users")

    async def call_app(self, it: dict[str, Any], request: Request, who: Who) -> str:
        """Delivers the final result to the app (`POST /_hub/approvals/{id}`); returns what the app recorded or
        raises `InboxError`."""
        entry = self.app.state.gateway.registry.get(it["app"])
        token = internal_token(it["app"])
        if entry is None or token is None:
            raise InboxError(502, "Aplicação sem token interno.")
        url = f"{entry.upstream.rstrip('/')}/{entry.id}/_hub/approvals/{it['approval']['ext_id']}"
        try:
            r = await self.client.post(
                url,
                json=callback_body(it),
                timeout=8,
                headers={
                    "x-hub-internal-token": token,
                    "x-hub-user": identity_of(who, request).header_value(),
                },
            )
            data = r.json()
        except (httpx.HTTPError, ValueError) as e:
            raise InboxError(502, f"o app não respondeu ({type(e).__name__})") from e
        status = str(data.get("status", "")) if isinstance(data, dict) else ""
        if r.status_code in (200, 409) and status in ("approved", "rejected"):
            return status
        raise InboxError(
            502,
            f"o app respondeu {r.status_code}: {data.get('error', 'resposta inesperada') if isinstance(data, dict) else ''}",
        )

    async def deliver(self, it: dict[str, Any], request: Request, who: Who, item_id: int) -> None:
        """The final result reserved (`sending`) goes to the app; a failure or a divergence goes back to `error`."""
        try:
            final = await self.call_app(it, request, who)
        except InboxError as e:
            self.inbox.finish(item_id, None, e.message)
            raise
        self.inbox.finish(item_id, final)
        if final != it["approval"]["outcome"]:
            self.inbox.finish(item_id, None, "O resultado registrado pelo app diverge da sua decisão.")
            raise InboxError(502, "O resultado registrado pelo app diverge da sua decisão.")

    async def decide(self, request: Request, who: Who, item_id: int, b: DecideIn) -> str:
        comment = "".join(c for c in b.comment if c.isprintable())[:500]
        target = self.inbox.items.get(item_id)
        entry = request.app.state.gateway.registry.get(target["app"]) if target else None
        it = self.inbox.begin(who, item_id, b.decision, comment, entry.name if entry else "")
        if it["approval"]["status"] == "sending":
            await self.deliver(it, request, who, item_id)
        status = str(self.inbox.items[item_id]["approval"]["status"])
        self.inbox.set_state(who, [item_id], True, None)
        own = " · auto-aprovação (HUB_APPROVALS_ALLOW_SELF)" if flow.requester(it, who) else ""
        await self.audit(request, AUDIT_TITLES.get(status, AUDIT_TITLES["rejected"]), it["title"] + own)
        return status


AUDIT_TITLES = {
    "approved": "Pedido aprovado pela Inbox",
    "rejected": "Pedido recusado pela Inbox",
    "pending": "Etapa de aprovação decidida pela Inbox",
}


def identity_of(who: Who, request: Request) -> Identity:
    return Identity(
        user=who.email or who.name,
        roles=who.roles,
        id=who.id,
        name=who.name,
        email=who.email,
        permissions=who.perms,
        locale=request.state.lang,
    )


def callback_body(it: dict[str, Any]) -> dict[str, Any]:
    """What the app receives: the final decision; a staged request adds every decision (`history`)."""
    ap = it["approval"]
    body: dict[str, Any] = {
        "decision": "approve" if ap["outcome"] == "approved" else "reject",
        "comment": ap["comment"],
        "event_id": it["source"].partition(":")[2],
        "decided_at": ap["decided_at"],
    }
    if flow.is_staged(ap):
        body["history"] = [{k: h[k] for k in HISTORY_FIELDS} for h in ap["history"]]
    return body


HISTORY_FIELDS = ("stage", "email", "name", "decision", "comment", "at")


def ctx(request: Request) -> InboxCtx:
    return cast(InboxCtx, request.app.state.inbox_ctx)


def ids_of(raw: list[str] | None) -> list[int]:
    return [int(s[2:]) for s in (raw or [])[:1000] if s.startswith("i:") and s[2:].isdigit()]


async def body_of(request: Request, model: type[BaseModel]) -> Any:
    try:
        return model.model_validate(await request.json())
    except (ValidationError, ValueError):
        return None


router = APIRouter()


# ---- pages ------------------------------------------------------------------------------
@router.get("/inbox", response_class=HTMLResponse)
async def inbox_page(request: Request, filter: str = "all", c: InboxCtx = Depends(ctx)) -> Response:
    entries = entries_of(request)
    prefs = c.store.prefs(request.state.user["id"])
    items, pager = paginate(request, filter_entries(entries, filter))
    page = c.page_ctx(request) | {
        "items": [inbox_row(e, request.state.lang) for e in items],
        "pager": pager,
        "filter": filter,
        "filters": [(f, f"inbox.{f}") for f in FILTERS],
        "unread_all": InboxStore.unread(entries),
        "channels": [(k, prefs.channel(k).in_app) for k in KINDS],
        "opt_out": prefs.analytics_opt_out,
        "tabs": inbox_tabs(False),
    }
    return c.templates.TemplateResponse(request, "inbox.html", page)


@router.post("/account/notifications/read")
async def read_form(request: Request, next: str = "/inbox", c: InboxCtx = Depends(ctx)) -> Response:
    ids = [int(e["id"][2:]) for e in entries_of(request) if not e["archived"]]
    c.inbox.set_state(who_of(request), ids, True, None)
    return RedirectResponse(next if next.startswith("/") and not next.startswith("//") else "/inbox", 303)


# ---- API: Inbox ---------------------------------------------------------------------------
@router.get("/api/me/inbox")
async def inbox_list(request: Request, filter: str = "all") -> Response:
    entries = entries_of(request)
    return JSONResponse(
        {"unread": InboxStore.unread(entries), "items": filter_entries(entries, filter)[:200]}
    )


@router.post("/api/me/inbox/read")
async def inbox_read(request: Request, c: InboxCtx = Depends(ctx)) -> Response:
    b = await body_of(request, IdsIn)
    ids = ids_of(b.ids) if b and b.ids is not None else [int(e["id"][2:]) for e in entries_of(request)]
    return JSONResponse({"marked": c.inbox.set_state(who_of(request), ids, True, None)})


@router.post("/api/me/inbox/archive")
async def inbox_archive(request: Request, c: InboxCtx = Depends(ctx)) -> Response:
    b = await body_of(request, IdsIn)
    if b is None:
        return err(400, "Dados inválidos.")
    on = True if b.archived is None else b.archived
    return JSONResponse({"changed": c.inbox.set_state(who_of(request), ids_of(b.ids), None, on)})


@router.post("/api/me/inbox/{item_id}/decide")
async def inbox_decide(
    request: Request, item_id: str, background: BackgroundTasks, c: InboxCtx = Depends(ctx)
) -> Response:
    b = await body_of(request, DecideIn)
    n = item_id.removeprefix("i:")
    if not n.isdigit():
        return err(400, "Id inválido.")
    if b is None:
        return err(400, "Dados inválidos.")
    return await decide_item(request, c, int(n), b, background)


async def decide_item(
    request: Request, c: InboxCtx, n: int, b: DecideIn, background: BackgroundTasks
) -> JSONResponse:
    """A decision from the Inbox, the request's page or its modal over the app."""
    try:
        status = await decide_and_mail(request, c, n, b, background)
    except InboxError as e:
        return err(e.status, e.message)
    return JSONResponse({"ok": True, "status": status})


async def decide_and_mail(
    request: Request, c: InboxCtx, n: int, b: DecideIn, background: BackgroundTasks
) -> str:
    """The decision (raises `InboxError`); the e-mail it calls for goes after the response (it never delays or
    fails the decision)."""
    before = (c.inbox.items.get(n) or {}).get("approval") or {}
    status = await c.decide(request, who_of(request), n, b)
    if event := approval_mail.event_after(before.get("stage"), c.inbox.items[n]):
        background.add_task(approval_mail.deliver, c.app, n, event, str(request.base_url))
    return status


@router.get("/api/me/stream")
async def stream(request: Request, c: InboxCtx = Depends(ctx)) -> Response:
    uid = request.state.user["id"]
    if c.inbox.streams.get(uid, 0) >= MAX_STREAMS:
        return err(429, "Muitas conexões ao vivo abertas para este usuário.")
    c.inbox.streams[uid] = c.inbox.streams.get(uid, 0) + 1

    async def events() -> AsyncIterator[str]:
        try:
            async for ev in stream_events(c.inbox, lambda: InboxStore.unread(entries_of(request))):
                yield ev
        finally:
            c.inbox.streams[uid] -= 1

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"cache-control": "no-cache", "x-accel-buffering": "no"},
    )


@router.post("/api/me/access-requests")
async def access_request(request: Request, c: InboxCtx = Depends(ctx)) -> Response:
    b = await body_of(request, AccessIn)
    if b is None:
        return err(400, "Dados inválidos.")
    entry = request.app.state.gateway.registry.get(b.app)
    if entry is None:
        return err(404, "Aplicação desconhecida.")
    who = who_of(request)
    if who.can_app(entry.id):
        return err(409, "Você já tem acesso a esta aplicação.")
    try:
        item_id = c.inbox.request_access(who, entry.id, entry.name, b.reason)
    except InboxError as e:
        return err(e.status, e.message)
    return JSONResponse({"ok": True, "id": f"i:{item_id}"}, status_code=201)


@router.post("/api/admin/grants/revoke")
async def revoke_grant(request: Request, c: InboxCtx = Depends(ctx)) -> Response:
    b = await body_of(request, RevokeIn)
    if b is None:
        return err(400, "Dados inválidos.")
    if "gerenciar_usuarios" not in request.state.permissions or not c.inbox.revoke_grant(b.item):
        return err(404, "Concessão não encontrada.")
    await c.audit(request, "Acesso concedido por pedido revogado", f"pedido i:{b.item}")
    return JSONResponse({"ok": True})


def mount_inbox(
    app: FastAPI,
    templates: Jinja2Templates,
    page_ctx: Callable[[Request], dict[str, Any]],
    client: httpx.AsyncClient,
) -> None:
    c = InboxCtx(
        app, templates, page_ctx, client, cast(InboxStore, app.state.inbox), cast(UxStore, app.state.ux)
    )
    app.state.inbox_ctx = c
    app.state.inbox_decide = c.decide
    app.include_router(router)
