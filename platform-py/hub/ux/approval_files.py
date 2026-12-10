"""Approval attachments: the bytes live in the hub's own object store (bucket `hub-approvals`, key
`<app>/<env>/<id>`, reached with `HUB_S3_ADMIN_URL`); the index (uploader app × environment, name, size, type,
bound Inbox item) lives in `inbox.json` (`uploads`), so binding at the outbox ingest is atomic with the item.

Rules: an app uploads through the broker and gets an id; its approval request lists the ids; at ingest every id
must have been uploaded by the same app in production (the outbox only collects production) and not be bound
yet, else the request is dropped (safer than showing it without the files the requester meant to send). The
leader's minute sweep removes uploads left unbound for 24 h and the files of Inbox items that are gone."""

from __future__ import annotations

import os
import re
import secrets
import time
from collections.abc import AsyncIterator
from typing import TYPE_CHECKING, Any
from urllib.parse import unquote, urlsplit

from hub.storage import Body, StorageError
from hub.storage.s3 import S3Client, S3Config

if TYPE_CHECKING:
    from hub.ux.inbox import InboxStore

BUCKET = "hub-approvals"
MAX_FILE = 25 * 1024 * 1024  # per file
MAX_FILES = 10  # per approval request
MAX_UNBOUND = 100  # per app × environment, waiting to be bound
UNBOUND_MS = 24 * 3600 * 1000
INGEST_ENV = "producao"
SHOWN = ("id", "name", "size", "content_type")
_NAME = re.compile(r"\w[\w .,()+-]{0,119}")
_ID = re.compile(r"att_[0-9a-f]{32}")


def valid_name(name: str) -> bool:
    return bool(_NAME.fullmatch(name)) and not name.endswith((" ", "."))


def object_key(u: dict[str, Any]) -> str:
    return f"{u['app']}/{u['env']}/{u['id']}"


def ids_of(raw: object) -> list[str] | None:
    """The `attachments` of an outbox approval (upload ids, at most MAX_FILES); `None` when malformed."""
    if raw is None:
        return []
    if not isinstance(raw, list) or len(raw) > MAX_FILES:
        return None
    if not all(isinstance(x, str) and _ID.fullmatch(x) for x in raw):
        return None
    return list(dict.fromkeys(raw))


def bind(
    uploads: dict[str, dict[str, Any]], ids: list[str], app: str, item_id: int
) -> list[dict[str, Any]] | None:
    """Marks the uploads as the item's and returns what the item shows; `None` (nothing marked) when an id is
    unknown, from another app or environment, or already bound."""
    found = [
        u
        for i in ids
        if (u := uploads.get(i)) and u["app"] == app and u["env"] == INGEST_ENV and not u["item"]
    ]
    if len(found) != len(ids):
        return None
    for u in found:
        u["item"] = item_id
    return [{k: u[k] for k in SHOWN} for u in found]


def stale(uploads: dict[str, dict[str, Any]], items: dict[int, Any], now: int) -> list[str]:
    """Uploads to remove: unbound for 24 h, or bound to an item no longer in the Inbox."""
    return [
        i
        for i, u in uploads.items()
        if (u["item"] and u["item"] not in items) or (not u["item"] and now - u["at"] > UNBOUND_MS)
    ]


def s3_from_env() -> S3Client | None:
    """Client of the hub's bucket with the object store's administration credential (`HUB_S3_ADMIN_URL`)."""
    url = os.getenv("HUB_S3_ADMIN_URL", "").strip()
    if not url:
        return None
    u = urlsplit(url)
    endpoint = f"{u.scheme}://{u.hostname}{f':{u.port}' if u.port else ''}"
    return S3Client(S3Config(endpoint, BUCKET, unquote(u.username or ""), unquote(u.password or "")))


class ApprovalFiles:
    """One per hub (`app.state.approval_files`), shared by the broker (upload) and the shell (download, sweep)."""

    def __init__(self, inbox: InboxStore, s3: S3Client | None = None) -> None:
        self.inbox, self._s3, self._bucket_ok = inbox, s3, False

    async def client(self) -> S3Client:
        self._s3 = self._s3 or s3_from_env()
        if self._s3 is None:
            raise StorageError("unavailable", "Object store do hub não configurado (HUB_S3_ADMIN_URL).")
        if not self._bucket_ok:
            await self._s3.make_bucket()
            self._bucket_ok = True
        return self._s3

    def full(self, app: str, env: str) -> bool:
        waiting = [
            u for u in self.inbox.uploads.values() if u["app"] == app and u["env"] == env and not u["item"]
        ]
        return len(waiting) >= MAX_UNBOUND

    async def put(self, app: str, env: str, name: str, ctype: str, length: int, body: Body) -> dict[str, Any]:
        meta = {"id": f"att_{secrets.token_hex(16)}", "app": app, "env": env, "name": name, "size": length}
        meta |= {"content_type": ctype, "at": time.time_ns() // 1_000_000, "item": 0}
        await (await self.client()).upload(object_key(meta), length, ctype, body)
        self.inbox.add_upload(meta)
        return {k: meta[k] for k in SHOWN}

    async def open(self, att_id: str) -> tuple[int | None, AsyncIterator[bytes]]:
        u = self.inbox.uploads.get(att_id)
        if u is None:
            raise StorageError("not_found", "Anexo não encontrado.")
        _, length, stream = await (await self.client()).download(object_key(u))
        return length, stream

    async def sweep(self, now: int) -> None:
        """Removes the stale uploads' files, then their index entries (a file the store cannot delete now stays
        listed, for the next sweep)."""
        gone = stale(self.inbox.uploads, self.inbox.items, now)
        if not gone:
            return
        s3, done = await self.client(), []
        for i in gone:
            try:
                await s3.delete(object_key(self.inbox.uploads[i]))
            except StorageError as e:
                if e.kind != "not_found":
                    continue
            done.append(i)
        self.inbox.drop_uploads(done)
