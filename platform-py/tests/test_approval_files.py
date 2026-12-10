"""Approval attachments: upload through the broker (`POST /_hub/approvals/attachments`) into the hub's own bucket,
binding at the outbox ingest (same app, production only), download by participants only, the leader's sweep of
unbound / orphan files and a decision stuck in `sending` going back to `error` after 60 s."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any, cast

import httpx
import pytest
from admin_helper import add_user, make_hub
from fastapi.testclient import TestClient
from test_mail import S3, token_of

from hub.connections import broker as broker_mod
from hub.ops.outbox import Outbox
from hub.storage import StorageError
from hub.storage.s3 import S3Client, S3Config
from hub.ux import approval_files as files
from hub.ux import approval_mail
from hub.ux.approval_files import ApprovalFiles
from hub.ux.inbox import InboxStore, approval_of, item_of, now_ms

ME = "admin@demo.local"
TOKEN = "t" * 32
URL = "/_hub/approvals/attachments"


class FakeObjectStore:
    """The hub's MinIO in memory (path-style S3): buckets, objects with their content type."""

    def __init__(self) -> None:
        self.buckets: set[str] = set()
        self.objects: dict[str, tuple[bytes, str]] = {}

    def __call__(self, r: httpx.Request) -> httpx.Response:
        path = r.url.path
        bucket, _, key = path.lstrip("/").partition("/")
        if not key and r.method == "PUT":
            if bucket in self.buckets:
                return httpx.Response(409)  # BucketAlreadyOwnedByYou
            self.buckets.add(bucket)
            return httpx.Response(200)
        if bucket not in self.buckets:
            return httpx.Response(404)
        return self._object(r, path)

    def _object(self, r: httpx.Request, path: str) -> httpx.Response:
        if r.method == "PUT":
            self.objects[path] = (r.read(), r.headers.get("content-type", ""))
            return httpx.Response(200)
        if path not in self.objects:
            return httpx.Response(404)
        body, ctype = self.objects[path]
        if r.method == "DELETE":
            del self.objects[path]
            return httpx.Response(204)
        headers = {
            "content-type": ctype,
            "content-length": str(len(body)),
            "last-modified": "Mon, 01 Jan 2024 00:00:00 GMT",
        }
        return httpx.Response(200, headers=headers, content=b"" if r.method == "HEAD" else body)


class FakeApp:
    def __call__(self, req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"status": "approved"})


@pytest.fixture
def store() -> FakeObjectStore:
    return FakeObjectStore()


@pytest.fixture
def hub(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, store: FakeObjectStore) -> TestClient:
    monkeypatch.setenv("HUB_INTERNAL_TOKEN_SERVICEDESK", TOKEN)
    monkeypatch.setattr(approval_mail, "spawn", lambda *a: None)  # e-mails: test_approval_pages
    c = make_hub(tmp_path, monkeypatch, FakeApp())
    s3 = S3Client(
        S3Config("http://objstore:9000", files.BUCKET, "hubadmin", "s3-root-SECRET"),
        httpx.MockTransport(store),
    )
    c.app.state.approval_files = ApprovalFiles(inbox_of(c), s3)  # type: ignore[attr-defined]
    both = [{"app": "servicedesk", "env": "producao"}, {"app": "servicedesk", "env": "staging"}]
    assert (
        c.post("/api/admin/connections", json={**S3, "bindings": [*both, *S3["bindings"]]}).status_code < 300
    )
    return c


def inbox_of(c: TestClient) -> InboxStore:
    return cast(InboxStore, c.app.state.inbox)  # type: ignore[attr-defined]


def broker(c: TestClient) -> TestClient:
    st = c.app.state  # type: ignore[attr-defined]
    return TestClient(broker_mod.build_broker(st.conns, st.admin, b"k" * 32, st.approval_files))


def staging_token(c: TestClient) -> dict[str, str]:
    var = asyncio.run(c.app.state.admin.cfg.managed_var("HUB_STORAGE_TOKEN_SERVICEDESK_STAGING"))  # type: ignore[attr-defined]
    return {"authorization": f"Bearer {var['value']}"}


def upload(c: TestClient, name: str = "Orçamento v2.pdf", body: bytes = b"%PDF-1", app: str = "servicedesk",
           headers: dict[str, str] | None = None) -> httpx.Response:  # fmt: skip
    h = (headers or token_of(c, app)) | {"content-type": "application/pdf"}
    return cast(httpx.Response, broker(c).post(URL, params={"name": name}, content=body, headers=h))


def audit_of(c: TestClient) -> list[dict[str, Any]]:
    return cast(list[dict[str, Any]], asyncio.run(c.app.state.admin.cfg.read())["audit"])  # type: ignore[attr-defined]


def ingest(c: TestClient, ids: Any, eid: str = "evt-1", app: str = "servicedesk") -> int | None:
    """The outbox ingest of a staged request whose only approver is the test session; the new item's id."""
    meta = {
        "approval_id": f"ap-{eid}",
        "title": "Compra",
        "stages": [{"approvers": [{"user": ME}]}],
        "attachments": ids,
    }
    ev = {"event_id": eid, "kind": "approval_request", "user": "req@fora.com", "meta": meta}
    before = int(inbox_of(c).next_id)
    Outbox(c.app, cast(Any, None), cast(Any, None), cast(Any, None))._notice(app, ev)  # type: ignore[arg-type]
    return before if inbox_of(c).next_id > before else None


def warned(c: TestClient, bit: str) -> bool:
    return any(bit in ln["message"] for ln in c.app.state.admin.logs.recent())  # type: ignore[attr-defined]


# ---- upload ---------------------------------------------------------------------------------------


def test_upload_goes_to_the_hub_bucket_and_is_audited(hub: TestClient, store: FakeObjectStore) -> None:
    r = upload(hub)
    assert r.status_code == 201, r.text
    got = r.json()
    assert got["id"].startswith("att_") and got["name"] == "Orçamento v2.pdf"
    assert got["size"] == 6 and got["content_type"] == "application/pdf"
    assert store.objects[f"/hub-approvals/servicedesk/producao/{got['id']}"] == (b"%PDF-1", "application/pdf")
    assert inbox_of(hub).uploads[got["id"]]["item"] == 0
    last = [e for e in audit_of(hub) if e["title"].startswith("Aprovações")][-1]
    assert last["title"] == "Aprovações: anexo enviado" and last["scope"] == "servicedesk"
    assert "Orçamento v2.pdf" in last["detail"] and "s3-root-SECRET" not in str(audit_of(hub))
    assert upload(hub, "b.txt").status_code == 201  # the bucket already exists (409 from the store) is fine


@pytest.mark.parametrize(
    "name", ["", "../x.pdf", "a/b.pdf", "a\\b.pdf", ".env", "x" * 121, "a\nb", "nome.pdf "]
)
def test_upload_refuses_bad_names(hub: TestClient, name: str) -> None:
    r = upload(hub, name)
    assert r.status_code == 400 and "nome" in r.json()["error"].lower()


def test_upload_refusals(hub: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    assert upload(hub, headers={"authorization": "Bearer " + "x" * 40}).status_code == 401
    monkeypatch.setattr(files, "MAX_FILE", 4)
    assert upload(hub).status_code == 413
    monkeypatch.setattr(files, "MAX_FILE", 1 << 20)
    monkeypatch.setattr(files, "MAX_UNBOUND", 1)
    assert upload(hub).status_code == 201
    assert upload(hub).status_code == 429  # too many uploads waiting to be bound
    hub.app.state.approval_files = ApprovalFiles(inbox_of(hub))  # type: ignore[attr-defined]  # no HUB_S3_ADMIN_URL
    monkeypatch.setattr(files, "MAX_UNBOUND", 100)
    assert upload(hub).status_code == 503


# ---- ingest ---------------------------------------------------------------------------------------


def test_ingest_binds_uploads_of_the_same_app(hub: TestClient) -> None:
    a, b = upload(hub).json(), upload(hub, "planilha.xlsx").json()
    item = ingest(hub, [a["id"], b["id"]])
    assert item is not None
    shown = inbox_of(hub).items[item]["approval"]["attachments"]
    assert shown == [a, b]
    assert inbox_of(hub).uploads[a["id"]]["item"] == item
    assert ingest(hub, [a["id"], b["id"]]) is None  # the same event again: deduplicated, no error


@pytest.mark.parametrize("case", ["foreign", "staging", "unknown", "reused", "malformed", "too_many"])
def test_ingest_drops_requests_with_bad_attachments(hub: TestClient, case: str) -> None:
    """Safer to drop the request (with a WARN) than to show it without the files the requester meant to send."""
    own = upload(hub).json()["id"]
    ids: Any = {
        "foreign": [upload(hub, app="collector").json()["id"]],
        "staging": [upload(hub, headers=staging_token(hub)).json()["id"]],
        "unknown": ["att_" + "0" * 32],
        "reused": [own],
        "malformed": "att_x",
        "too_many": [own] * (files.MAX_FILES + 1),
    }[case]
    if case == "reused":
        assert ingest(hub, [own], "evt-first") is not None
    assert ingest(hub, ids, "evt-bad") is None
    assert warned(hub, "descartado")


# ---- download and page ----------------------------------------------------------------------------


def test_download_by_participants_only(hub: TestClient) -> None:
    att = upload(hub, "Orçamento v2.pdf").json()
    item = ingest(hub, [att["id"]])
    url = f"/approvals/i:{item}/attachments/{att['id']}"
    r = hub.get(url)
    assert r.status_code == 200 and r.content == b"%PDF-1"
    assert r.headers["content-disposition"] == "attachment; filename*=UTF-8''Or%C3%A7amento%20v2.pdf"
    assert r.headers["x-content-type-options"] == "nosniff"
    last = [e for e in audit_of(hub) if e["title"] == "Aprovações: anexo baixado"][-1]
    assert (
        "Compra" in last["detail"] and "Orçamento v2.pdf" in last["detail"] and last["scope"] == "servicedesk"
    )
    other = add_user(hub, "leitor", ["User"])
    assert other.get(url).status_code == 404
    loose = upload(hub, "solto.pdf").json()["id"]  # uploaded, but not part of this request
    assert hub.get(f"/approvals/i:{item}/attachments/{loose}").status_code == 404
    assert hub.get(f"/approvals/i:999/attachments/{att['id']}").status_code == 404


def test_detail_page_and_api_list_the_attachments(hub: TestClient) -> None:
    att = upload(hub, "planilha.xlsx", b"x" * 2048).json()
    item = ingest(hub, [att["id"]])
    page = hub.get(f"/approvals/i:{item}").text
    assert "Anexos" in page and "planilha.xlsx" in page and "2 KB" in page
    assert f'href="/approvals/i:{item}/attachments/{att["id"]}"' in page
    assert hub.get(f"/api/me/approvals/i:{item}").json()["attachments"] == [att]


# ---- sweep ----------------------------------------------------------------------------------------


def test_sweep_removes_old_unbound_and_orphan_files(hub: TestClient, store: FakeObjectStore) -> None:
    old, fresh = upload(hub, "old.pdf").json()["id"], upload(hub, "fresh.pdf").json()["id"]
    kept, orphan = upload(hub, "kept.pdf").json()["id"], upload(hub, "orphan.pdf").json()["id"]
    inbox = inbox_of(hub)
    inbox.uploads[old]["at"] -= files.UNBOUND_MS + 1
    alive, gone = ingest(hub, [kept], "evt-k"), ingest(hub, [orphan], "evt-o")
    assert alive and gone
    del inbox.items[gone]  # pruned from the Inbox (MAX_ITEMS)
    asyncio.run(hub.app.state.approval_files.sweep(now_ms()))  # type: ignore[attr-defined]
    assert set(inbox.uploads) == {fresh, kept}
    assert {p.rsplit("/", 1)[-1] for p in store.objects} == {fresh, kept}
    assert InboxStore(inbox.path).uploads.keys() == {fresh, kept}  # persisted


# ---- stuck `sending` ------------------------------------------------------------------------------


def _sending(c: TestClient, since: int, src: str = "s") -> int:
    ap = approval_of(f"ap-{src}") | {
        "status": "sending",
        "outcome": "approved",
        "decided_at": since,
        "sending_since": since,
    }
    it = item_of(
        "approval",
        "servicedesk",
        "Férias",
        by="req@fora.com",
        source=f"servicedesk:{src}",
        to_roles=["Administrador"],
        approval=ap,
    )
    return inbox_of(c).push(it)


def test_sending_without_answer_for_60s_goes_back_to_error(hub: TestClient) -> None:
    inbox = inbox_of(hub)
    item = _sending(hub, now_ms() - 30_000)
    assert inbox.unstick(now_ms()) == 0 and inbox.items[item]["approval"]["status"] == "sending"
    assert inbox.unstick(now_ms() + 31_000) == 1
    ap = inbox.items[item]["approval"]
    assert ap["status"] == "error" and "60 s" in ap["error"]
    assert InboxStore(inbox.path).items[item]["approval"]["status"] == "error"


def test_stuck_sending_can_be_decided_again(hub: TestClient) -> None:
    item = _sending(hub, now_ms() - 61_000)  # no sweep ran yet: the decision itself sees it is stuck
    r = hub.post(f"/api/me/inbox/i:{item}/decide", json={"decision": "approve"})
    assert r.json() == {"ok": True, "status": "approved"}
    busy = _sending(hub, now_ms(), "b")  # still within the 60 s: another decision waits for the app
    assert hub.post(f"/api/me/inbox/i:{busy}/decide", json={"decision": "approve"}).status_code == 409


def test_a_decision_records_when_sending_began(hub: TestClient) -> None:
    it = item_of(
        "approval",
        "servicedesk",
        "X",
        by="req@fora.com",
        source="servicedesk:x",
        to_roles=["Administrador"],
        approval=approval_of("ap-x"),
    )
    item = inbox_of(hub).push(it)
    t0 = now_ms()
    hub.post(f"/api/me/inbox/i:{item}/decide", json={"decision": "approve"})
    assert inbox_of(hub).items[item]["approval"]["sending_since"] >= t0


def test_sweep_keeps_the_entry_when_the_store_cannot_delete(hub: TestClient, store: FakeObjectStore) -> None:
    old = upload(hub, "old.pdf").json()["id"]
    inbox_of(hub).uploads[old]["at"] -= files.UNBOUND_MS + 1
    down = S3Client(
        S3Config("http://objstore:9000", files.BUCKET, "a", "b"),
        httpx.MockTransport(lambda r: httpx.Response(409 if r.method == "PUT" else 503)),
    )
    asyncio.run(ApprovalFiles(inbox_of(hub), down).sweep(now_ms()))
    assert old in inbox_of(hub).uploads  # the next sweep tries again


def test_bucket_client_comes_from_the_admin_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HUB_STORAGE_ALLOW_HOSTS", "app-hub-objstore")
    monkeypatch.setenv("HUB_S3_ADMIN_URL", "http://hubadmin:p%40ss@app-hub-objstore:9000")
    c = files.s3_from_env()
    assert c is not None and c.cfg.endpoint == "http://app-hub-objstore:9000" and c.cfg.bucket == files.BUCKET
    assert (c.cfg.access_key, c.cfg.secret_key) == ("hubadmin", "p@ss")
    monkeypatch.delenv("HUB_S3_ADMIN_URL")
    assert files.s3_from_env() is None


async def test_make_bucket_only_tolerates_an_existing_bucket() -> None:
    denied = S3Client(
        S3Config("http://objstore:9000", "b-x", "a", "b"), httpx.MockTransport(lambda r: httpx.Response(403))
    )
    with pytest.raises(StorageError):
        await denied.make_bucket()
