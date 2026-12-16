"""`hub_sdk.approvals.upload_attachment` (`POST /_hub/approvals/attachments` on the broker) and
`approval_request(attachments=...)`."""

from __future__ import annotations

import asyncio
import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, ClassVar

import pytest
from typing_extensions import override

from hub_sdk import approvals, outbox
from hub_sdk.storage import StorageError

ATT_ID = "att_" + "a" * 32


class _Broker(BaseHTTPRequestHandler):
    seen: ClassVar[list[dict[str, Any]]] = []
    status = 201

    def do_POST(self) -> None:
        body = self.rfile.read(int(self.headers.get("content-length", "0")))
        _Broker.seen.append(
            {
                "path": self.path,
                "auth": self.headers.get("authorization"),
                "ctype": self.headers.get("content-type"),
                "body": body,
            }
        )
        ok = _Broker.status == 201
        reply = {"id": ATT_ID, "name": "a.pdf", "size": len(body), "content_type": "application/pdf"}
        out = json.dumps(reply if ok else {"error": "Anexo acima do limite (25 MB)."}).encode()
        self.send_response(_Broker.status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def do_GET(self) -> None:
        _Broker.seen.append({"path": self.path, "auth": self.headers.get("authorization")})
        known = self.path == "/_hub/approvals/ct-1"
        mails = [
            {"event": "pending", "to": "ana@x", "status": 202, "request_id": "r-1", "error": "", "at": 5},
            {
                "event": "approved",
                "to": "req@x",
                "status": 502,
                "request_id": "",
                "error": "Graph recusou",
                "at": 9,
            },
        ]
        reply = {"approval_id": "ct-1", "ref": "i:7", "status": "approved", "stage": None, "mails": mails}
        out = json.dumps(reply if known else {"error": "Pedido de aprovação desconhecido"}).encode()
        self.send_response(200 if known else 404)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    @override
    def log_message(self, format: str, *args: Any) -> None:
        pass


@pytest.fixture
def broker(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Broker)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setenv("HUB_STORAGE_URL", f"http://127.0.0.1:{srv.server_port}")
    monkeypatch.setenv("HUB_STORAGE_TOKEN", "t" * 32)
    yield
    _Broker.status = 201
    srv.shutdown()


def test_upload_attachment_returns_the_id(broker: None) -> None:
    got = asyncio.run(approvals.upload_attachment("Orçamento v2.pdf", b"%PDF-1", "application/pdf"))
    assert got == ATT_ID
    seen = _Broker.seen[-1]
    assert seen["path"] == "/_hub/approvals/attachments?name=Or%C3%A7amento%20v2.pdf"
    assert (
        seen["auth"] == "Bearer " + "t" * 32
        and seen["ctype"] == "application/pdf"
        and seen["body"] == b"%PDF-1"
    )


def test_upload_attachment_raises_the_hubs_message(broker: None, monkeypatch: pytest.MonkeyPatch) -> None:
    _Broker.status = 413
    with pytest.raises(StorageError) as e:
        asyncio.run(approvals.upload_attachment("a.pdf", b"x"))
    assert e.value.status == 413 and "limite" in e.value.message
    monkeypatch.delenv("HUB_STORAGE_URL")
    with pytest.raises(StorageError) as e:
        asyncio.run(approvals.upload_attachment("a.pdf", b"x"))
    assert e.value.status == 503 and "broker" in e.value.message


def test_approval_request_carries_the_attachment_ids() -> None:
    e = outbox.approval_request("ana@x", "ct-1", "Compra", attachments=[ATT_ID])
    assert e.meta is not None and e.meta["attachments"] == [ATT_ID]
    plain = outbox.approval_request("ana@x", "ct-2", "Compra")
    assert plain.meta is not None and "attachments" not in plain.meta
    with pytest.raises(ValueError, match="10"):
        outbox.approval_request("ana@x", "ct-3", "Compra", attachments=[ATT_ID] * 11)


def test_status_returns_the_request_and_its_mails(broker: None) -> None:
    st = asyncio.run(approvals.status("ct-1"))
    assert _Broker.seen[-1]["auth"] == "Bearer " + "t" * 32
    assert (st.approval_id, st.ref, st.status, st.stage) == ("ct-1", "i:7", "approved", None)
    pending, done = st.mails
    assert pending == approvals.MailStatus("pending", "ana@x", 202, "r-1", "", 5)
    assert done.status == 502 and done.error == "Graph recusou" and not done.ok and pending.ok


def test_status_of_an_unknown_request_raises_not_found(broker: None) -> None:
    with pytest.raises(approvals.NotFound):
        asyncio.run(approvals.status("nao-existe"))
    with pytest.raises(ValueError):
        asyncio.run(approvals.status("id inválido/../x"))
