"""`hub_sdk.mail.send`: posts the message to the hub's broker (`POST /_hub/mail`) and raises `MailError`."""

from __future__ import annotations

import asyncio
import base64
import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, ClassVar

import pytest
from typing_extensions import override

from hub_sdk import mail


class _Broker(BaseHTTPRequestHandler):
    seen: ClassVar[list[dict[str, Any]]] = []
    status = 202
    receipt: ClassVar[dict[str, Any] | None] = {
        "id": "mail-abc123", "provider_status": 202, "provider_request_id": "graph-req-1", "recipients": 2,
        "sent_at": 1765886400000,
    }  # fmt: skip

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers.get("content-length", "0"))))
        _Broker.seen.append({"path": self.path, "auth": self.headers.get("authorization"), **body})
        ok = _Broker.status == 202
        sent = {"status": "sent"} | ({"receipt": _Broker.receipt} if _Broker.receipt is not None else {})
        out = json.dumps(sent if ok else {"error": "Limite de 1 e-mails por hora"}).encode()
        self.send_response(_Broker.status)
        if not ok:
            self.send_header("retry-after", "30")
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
    _Broker.status = 202
    srv.shutdown()


def test_send_posts_the_message(broker: None) -> None:
    att = mail.Attachment("r.pdf", b"PDF", "application/pdf")
    asyncio.run(
        mail.send(["a@x.com"], "Oi", html="<p>x</p>", cc=["b@x.com"], reply_to="r@x.com", attachments=[att])
    )
    got = _Broker.seen[-1]
    assert got["path"] == "/_hub/mail" and got["auth"] == "Bearer " + "t" * 32
    assert got["to"] == ["a@x.com"] and got["cc"] == ["b@x.com"] and got["bcc"] == [] and got["text"] is None
    assert got["reply_to"] == "r@x.com" and got["subject"] == "Oi" and got["html"] == "<p>x</p>"
    assert got["attachments"] == [
        {"name": "r.pdf", "content_type": "application/pdf", "content_b64": base64.b64encode(b"PDF").decode()}
    ]
    asyncio.run(mail.send("c@x.com", "Só texto", text="oi"))
    assert _Broker.seen[-1]["to"] == ["c@x.com"] and "reply_to" not in _Broker.seen[-1]


def test_send_returns_the_receipt(broker: None) -> None:
    r = asyncio.run(mail.send(["a@x.com", "b@x.com"], "Oi", text="x"))
    assert r == mail.MailReceipt(
        id="mail-abc123", status=202, provider_status=202, provider_request_id="graph-req-1", recipients=2,
        sent_at=1765886400000,
    )  # fmt: skip


def test_receipt_from_an_older_hub_has_only_the_status(broker: None) -> None:
    saved, _Broker.receipt = _Broker.receipt, None
    try:
        r = asyncio.run(mail.send(["a@x.com"], "Oi", text="x"))
    finally:
        _Broker.receipt = saved
    assert r.status == 202 and r.id == "" and r.recipients == 0


def test_send_raises_the_hubs_message(broker: None) -> None:
    _Broker.status = 429
    with pytest.raises(mail.MailError) as e:
        asyncio.run(mail.send(["a@x.com"], "Oi", text="x"))
    assert e.value.status == 429 and "por hora" in e.value.message and e.value.retry_after == 30


def test_send_without_broker_or_body(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("HUB_STORAGE_URL", raising=False)
    with pytest.raises(mail.MailError) as e:
        asyncio.run(mail.send(["a@x.com"], "Oi", text="x"))
    assert e.value.status == 503 and "vincule" in e.value.message
    monkeypatch.setenv("HUB_STORAGE_URL", "http://127.0.0.1:9")  # nothing listens there
    with pytest.raises(mail.MailError) as e:
        asyncio.run(mail.send(["a@x.com"], "Oi", text="x"))
    assert e.value.status == 503
    with pytest.raises(ValueError, match="html ou text"):
        asyncio.run(mail.send(["a@x.com"], "Oi"))
