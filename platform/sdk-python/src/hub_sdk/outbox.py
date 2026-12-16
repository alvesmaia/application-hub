"""Outbox transacional (``hub_outbox``).

The app writes the event **in the same transaction** as the business action (:func:`write`); if the
transaction does not commit, the event does not exist; if it commits, it stays pending until the hub fetches it
(``GET /{app}/_hub/outbox``) e confirmar (``POST /{app}/_hub/outbox/ack``). O hub deduplica
by ``event_id``: redeliveries have a single effect.

The confirmation carries the hub's receipt of each event, read with :meth:`Outbox.receipt`: ``recorded`` (audit),
``published`` (Inbox item; ``ref`` = ``"i:<id>"``), ``discarded`` (with the ``reason``: no allowed recipient,
invalid stages or attachments, flood limit) or ``ignored`` (unknown kind). Kept as long as the confirmed event
(7 days); ``None`` while the hub has not confirmed it, or when the hub predates receipts.

Without a DB, :meth:`Outbox.memory` keeps the events in memory (lost if the process
dies - only for apps without Postgres).
"""

from __future__ import annotations

import json
import logging
import threading
import time
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any

from hub_sdk.schema import new_id

log = logging.getLogger("hub_sdk.outbox")

AUDIT = "audit"
# Wave 9: hub Inbox (``meta`` with title, text, link and target).
NOTIFICATION = "notification"
APPROVAL_REQUEST = "approval_request"
# Maximum pending events kept in in-memory mode.
MEM_CAP = 10_000
# Maximum page requested from the outbox.
MAX_PENDING = 1000


@dataclass(frozen=True)
class Event:
    kind: str
    user: str
    action: str
    target: str = ""
    detail: str = ""
    # ``notification``/``approval_request`` types: title, text, link, target.
    meta: dict[str, Any] | None = None


@dataclass(frozen=True)
class Receipt:
    """What the hub did with an event (see the module's docstring)."""

    result: str  # "recorded" | "published" | "discarded" | "ignored"
    reason: str = ""
    ref: str = ""

    @classmethod
    def parse(cls, raw: Any) -> Receipt | None:
        """``None`` for anything but ``{"result": str, ...}``; long fields are cut."""
        if not isinstance(raw, dict) or not isinstance(raw.get("result"), str):
            return None
        return cls(
            _cut(raw["result"], 20), _cut(str(raw.get("reason", "")), 300), _cut(str(raw.get("ref", "")), 80)
        )


@dataclass(frozen=True)
class Stored:
    """Event as the hub receives it (JSON of ``GET /_hub/outbox``)."""

    id: int
    event_id: str
    kind: str
    user: str
    action: str
    target: str
    detail: str
    at: int
    meta: dict[str, Any] | None = None

    def to_json(self) -> dict[str, Any]:
        d = asdict(self)
        if d.get("meta") is None:
            d.pop("meta", None)
        return d


def _cut(s: str, n: int) -> str:
    return "".join(c for c in s if c.isprintable() or c == " ")[:n]


def audit(user: str, action: str, target: str = "", detail: str = "") -> Event:
    """Audit event (user ≤ 120, action ≤ 80, target ≤ 200, detail ≤ 500; without
    control characters)."""
    return Event(
        kind=AUDIT,
        user=_cut(user, 120),
        action=_cut(action, 80),
        target=_cut(target, 200),
        detail=_cut(detail, 500),
    )


def _list(v: list[str] | tuple[str, ...], n: int) -> list[str]:
    return [x for x in (_cut(s.strip(), 120) for s in v) if x][:n]


def _notice_meta(
    title: str,
    body: str,
    link: str,
    to_users: list[str] | tuple[str, ...],
    to_roles: list[str] | tuple[str, ...],
    level: str,
    approval_id: str | None = None,
) -> dict[str, Any]:
    m: dict[str, Any] = {
        "title": _cut(title, 120),
        "body": _cut(body, 500),
        "link": _cut(link, 300),
        "to_users": _list(to_users, 50),
        "to_roles": _list(to_roles, 20),
        "level": level if level in ("success", "warning", "error") else "info",
    }
    if approval_id is not None:
        m["approval_id"] = _cut(approval_id, 80)
    return m


def notification(
    user: str,
    title: str,
    body: str = "",
    link: str = "",
    to_users: list[str] | tuple[str, ...] = (),
    to_roles: list[str] | tuple[str, ...] = (),
    level: str = "info",
) -> Event:
    """Notification for the hub Inbox. ``link`` = path of the app itself (``/{id}/…``);
    ``to_users`` (logins) / ``to_roles`` (roles) empty → only whoever caused it (``user``)."""
    return Event(
        kind=NOTIFICATION,
        user=_cut(user, 120),
        action=_cut(title, 80),
        meta=_notice_meta(title, body, link, to_users, to_roles, level),
    )


MAX_MAIL_HTML = 200_000  # same ceiling as the hub's (larger: the hub sends its own e-mail)


def approval_request(
    user: str,
    approval_id: str,
    title: str,
    body: str = "",
    link: str = "",
    to_users: list[str] | tuple[str, ...] = (),
    to_roles: list[str] | tuple[str, ...] = (),
    level: str = "warning",
    stages: list[dict[str, Any]] | None = None,
    attachments: list[str] | tuple[str, ...] = (),
    mail_subject: str = "",
    mail_html: str = "",
    expires_at: datetime | int | None = None,
    open_in_app: bool = False,
) -> Event:
    """Approval request: the decision comes back at ``POST /{app}/_hub/approvals/{approval_id}``
    (ver :mod:`hub_sdk.approvals`). ``stages`` (from :func:`hub_sdk.approvals.stage`, at most 10, in order)
    makes it a multi-stage request: the hub validates them and ignores ``to_users``/``to_roles``.
    ``attachments``: ids from :func:`hub_sdk.approvals.upload_attachment` (at most 10); an id the hub does not
    know for this app makes it drop the request (with a warning in its logs).
    ``mail_html``/``mail_subject``: the app's own layout for the "pending" e-mail the hub sends to each approver,
    with ``{{link}}`` (the request's page in the hub), ``{{title}}``, ``{{body}}``, ``{{requester}}``, ``{{app}}``,
    ``{{stage}}``, ``{{stage_count}}`` (values HTML-escaped); without ``{{link}}`` the hub appends its button, an
    empty subject keeps the hub's. The hub still picks the recipients and sends the outcome e-mails.
    ``expires_at`` (an aware ``datetime`` or ms since the epoch, at most a year ahead): past it nobody may decide,
    the hub mails the requester and calls the app's decision endpoint with ``decision="expire"``.
    ``open_in_app``: the e-mail's button opens ``link`` (the app's own page) with ``?hub-approval=<approval_id>``,
    where the hub shows the request as a modal over that page; by default it opens the request's page in the hub.
    Any app page opens it the same way with that parameter."""
    if len(attachments) > 10:
        raise ValueError(f"at most 10 attachments per request, got {len(attachments)}")
    if len(mail_html) > MAX_MAIL_HTML:
        raise ValueError(f"mail_html has {len(mail_html)} characters, expected at most {MAX_MAIL_HTML}")
    meta = _notice_meta(title, body, link, to_users, to_roles, level, approval_id)
    if stages is not None:
        meta["stages"] = stages
    if attachments:
        meta["attachments"] = list(attachments)
    if mail_html.strip():
        meta["mail"] = {"subject": _cut(mail_subject, 255), "html": mail_html}
    if expires_at is not None:
        meta["expires_at"] = _ms(expires_at)
    if open_in_app:
        meta["open_in_app"] = True
    return Event(
        kind=APPROVAL_REQUEST,
        user=_cut(user, 120),
        action=_cut(title, 80),
        target=_cut(approval_id, 80),
        meta=meta,
    )


def _ms(at: datetime | int) -> int:
    if isinstance(at, int):
        return at
    if at.tzinfo is None:
        raise ValueError(
            f"expires_at {at.isoformat()} has no timezone: use an aware datetime (e.g. tzinfo=UTC)"
        )
    return int(at.timestamp() * 1000)


def _payload(ev: Event) -> dict[str, Any]:
    p: dict[str, Any] = {"action": ev.action, "target": ev.target, "detail": ev.detail}
    if ev.meta is not None:
        p["meta"] = ev.meta
    return p


async def write(conn: Any, ev: Event) -> str:
    """Writes ``ev`` with ``conn`` - usually the action's transaction. Returns the ``event_id``."""
    eid = new_id("evt")
    await conn.execute(
        "INSERT INTO hub_outbox (event_id, kind, user_name, payload) VALUES ($1, $2, $3, $4)",
        eid,
        ev.kind,
        ev.user,
        _payload(ev),
    )
    return eid


def write_sql(conn: Any, ev: Event) -> str:
    """:func:`write` for a SQLAlchemy ``Connection`` on Postgres (the template's ``db.engine()``): inside
    ``with engine.begin() as conn`` the event commits or rolls back with the action."""
    from sqlalchemy import text

    eid = new_id("evt")
    conn.execute(
        text(
            "INSERT INTO hub_outbox (event_id, kind, user_name, payload) "
            "VALUES (:eid, :kind, :user, CAST(:payload AS jsonb))"
        ),
        {"eid": eid, "kind": ev.kind, "user": ev.user, "payload": json.dumps(_payload(ev))},
    )
    return eid


class Outbox:
    """Outbox in Postgres (``pool``) or in memory (``pool=None``)."""

    def __init__(self, pool: Any | None) -> None:
        self.pool = pool
        self._lock = threading.Lock()
        self._next = 0
        self._mem: list[tuple[Stored, bool]] = []
        self._receipts: dict[str, Receipt] = {}  # memory mode; bounded by MEM_CAP

    @classmethod
    def postgres(cls, pool: Any) -> Outbox:
        return cls(pool)

    @classmethod
    def memory(cls) -> Outbox:
        return cls(None)

    @property
    def durable(self) -> bool:
        return self.pool is not None

    async def emit(self, ev: Event) -> str | None:
        """Publishes outside a transaction (actions without a DB: export, query). Failure
        only goes to the log."""
        if self.pool is not None:
            try:
                async with self.pool.acquire() as c:
                    return await write(c, ev)
            except Exception as e:
                log.error("outbox: evento não gravado (%s): %s", e, ev.action)
                return None
        return self._remember(ev)

    def in_transaction(self, conn: Any, ev: Event) -> str:
        """Writes ``ev`` in the action's SQLAlchemy transaction (``with engine.begin() as conn:``), so an
        action that commits always has its audit/notification and one that fails has none. With SQLite
        (``hub dev``) there is no ``hub_outbox``: the event goes to the in-memory outbox the hub reads there."""
        if conn.dialect.name == "postgresql":
            return write_sql(conn, ev)
        return self._remember(ev)

    def _remember(self, ev: Event) -> str:
        with self._lock:
            self._next += 1
            st = Stored(
                id=self._next,
                event_id=new_id("evt"),
                kind=ev.kind,
                user=ev.user,
                action=ev.action,
                target=ev.target,
                detail=ev.detail,
                at=int(time.time() * 1000),
                meta=ev.meta,
            )
            self._mem.append((st, False))
            if len(self._mem) > MEM_CAP:
                del self._mem[: len(self._mem) - MEM_CAP]
            return st.event_id

    async def pending(self, after: int, limit: int) -> list[Stored]:
        """Unconfirmed events with ``id > after``, in order."""
        limit = max(1, min(limit, MAX_PENDING))
        if self.pool is not None:
            async with self.pool.acquire() as c:
                rows = await c.fetch(
                    "SELECT id, event_id, kind, user_name, payload, "
                    "(extract(epoch FROM created_at) * 1000)::int8 AS at "
                    "FROM hub_outbox WHERE acked_at IS NULL AND id > $1 ORDER BY id LIMIT $2",
                    after,
                    limit,
                )
            out = []
            for r in rows:
                p = r["payload"] if isinstance(r["payload"], dict) else {}
                out.append(
                    Stored(
                        id=r["id"],
                        event_id=r["event_id"],
                        kind=r["kind"],
                        user=r["user_name"],
                        action=str(p.get("action", "")),
                        target=str(p.get("target", "")),
                        detail=str(p.get("detail", "")),
                        at=r["at"],
                        meta=p.get("meta") if isinstance(p.get("meta"), dict) else None,
                    )
                )
            return out
        with self._lock:
            return [e for e, acked in self._mem if not acked and e.id > after][:limit]

    async def ack(self, event_ids: list[str], receipts: dict[str, Any] | None = None) -> int:
        """Confirms; returns how many became confirmed (repeating is harmless). ``receipts``: the hub's receipt of
        each event (by ``event_id``), kept for :meth:`receipt`."""
        kept = {k: r for k in event_ids if (r := Receipt.parse((receipts or {}).get(k)))}
        if self.pool is not None:
            return await self._ack_pg(self.pool, event_ids, kept)
        return self._ack_mem(event_ids, kept)

    @staticmethod
    async def _ack_pg(pool: Any, event_ids: list[str], kept: dict[str, Receipt]) -> int:
        async with pool.acquire() as c:
            status = await c.execute(
                "UPDATE hub_outbox SET acked_at = now(), receipt = $2::jsonb -> event_id "
                "WHERE event_id = ANY($1::text[]) AND acked_at IS NULL",
                event_ids,
                {k: asdict(r) for k, r in kept.items()},
            )
        try:
            return int(str(status).rsplit(" ", 1)[-1])
        except ValueError:
            return 0

    def _ack_mem(self, event_ids: list[str], kept: dict[str, Receipt]) -> int:
        wanted = set(event_ids)
        with self._lock:
            n = 0
            keep: list[tuple[Stored, bool]] = []
            for e, acked in self._mem:
                if not acked and e.event_id in wanted:
                    n += 1
                    continue
                keep.append((e, acked))
            self._mem = keep
            self._receipts.update(kept)
            while len(self._receipts) > MEM_CAP:
                del self._receipts[next(iter(self._receipts))]
            return n

    async def receipt(self, event_id: str) -> Receipt | None:
        """The hub's receipt of ``event_id`` (the id :func:`write` returned); ``None`` until it confirms."""
        if self.pool is None:
            with self._lock:
                return self._receipts.get(event_id)
        async with self.pool.acquire() as c:
            raw = await c.fetchval("SELECT receipt FROM hub_outbox WHERE event_id = $1", event_id)
        return Receipt.parse(raw)
