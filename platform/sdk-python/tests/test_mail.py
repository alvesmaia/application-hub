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

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers.get("content-length", "0"))))
        _Broker.seen.append({"path": self.path, "auth": self.headers.get("authorization"), **body})
        ok = _Broker.status == 202
        out = json.dumps({"status": "sent"} if ok else {"error": "Limite de 1 e-mails por hora"}).encode()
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
