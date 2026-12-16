"""E-mail through Microsoft Graph: the single `mail` connection, the Graph client, the broker route `/_hub/mail`
(binding, hourly limit, audit without the body) and the hub-side `send` used by hub features."""

from __future__ import annotations

import asyncio
import base64
import json
from pathlib import Path
from typing import Any, cast

import httpx
import pytest
from admin_helper import make_hub
from fastapi.testclient import TestClient

from hub.connections import broker as broker_mod
from hub.connections import mail
from hub.connections.store import Backend, ConnStore
from hub.storage import StorageError
from hub.storage.graph import Endpoints, SharePointConfig
from hub.storage.graph_mail import MailClient

TENANT, CLIENT = "contoso.onmicrosoft.com", "11111111-2222-3333-4444-555555555555"
SECRET = "mail-client-secret-VALUE"
MAIL: dict[str, Any] = {
    "name": "avisos",
    "kind": "mail",
    "tenant_id": TENANT,
    "client_id": CLIENT,
    "secret": SECRET,
    "sender": "Avisos@Contoso.com",
    "bindings": [{"app": "inventory", "env": "producao"}],
}
S3 = {
    "name": "docs-s3",
    "kind": "s3",
    "endpoint": "http://objstore:9000",
    "bucket": "docs",
    "access_key": "AKEY",
    "secret": "s3-secret-key-ULTRA-7788",
    "bindings": [{"app": "collector", "env": "producao"}],
}
BODY = {"to": ["ana@externo.com"], "subject": "Pedido aprovado", "html": "<p>segredo do corpo</p>"}


class FakeGraph:
    """Graph + Entra ID login in memory: issues a token and records every sendMail request."""

    def __init__(self, status: int = 202) -> None:
        self.status = status
        self.sent: list[tuple[str, dict[str, Any]]] = []

    def __call__(self, r: httpx.Request) -> httpx.Response:
        if r.url.path.endswith("/oauth2/v2.0/token"):
            return httpx.Response(200, json={"access_token": "tok", "expires_in": 3600})
        assert r.headers["authorization"] == "Bearer tok"
        self.sent.append((r.url.path, json.loads(r.content)))
        if self.status == 403:
            return httpx.Response(403, json={"error": {"code": "ErrorAccessDenied", "message": "denied"}})
        return httpx.Response(self.status, headers={"request-id": "graph-req-1"})


def client(fg: FakeGraph, sender: str = "avisos@contoso.com") -> MailClient:
    cfg = SharePointConfig(TENANT, CLIENT, "SECRET-VALUE", "")
    ep = Endpoints("http://graph.test/login", "http://graph.test/v1.0")
    return MailClient(ep, cfg, sender, httpx.MockTransport(fg))


@pytest.fixture
def hub(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    return make_hub(tmp_path, monkeypatch)


def run(coro: Any) -> Any:
    return asyncio.run(coro)


def audit_of(hub: TestClient) -> list[dict[str, Any]]:
    return run(hub.app.state.admin.cfg.read())["audit"]  # type: ignore[attr-defined]


def use_graph(hub: TestClient, fg: FakeGraph) -> None:
    store = cast(ConnStore, hub.app.state.conns)  # type: ignore[attr-defined]
    c = store.get("avisos")
    assert c is not None
    store.clients["avisos"] = (c["rev"], cast(Backend, client(fg, c["sender"])))


def token_of(hub: TestClient, app: str = "inventory") -> dict[str, str]:
    var = run(hub.app.state.admin.cfg.managed_var(f"HUB_STORAGE_TOKEN_{app.upper()}_PRODUCAO"))  # type: ignore[attr-defined]
    return {"authorization": f"Bearer {var['value']}"}


def broker(hub: TestClient) -> TestClient:
    return TestClient(broker_mod.build_broker(hub.app.state.conns, hub.app.state.admin, b"k" * 32))  # type: ignore[attr-defined]


# ---- the connection -------------------------------------------------------------------------------


def test_mail_connection_is_single_and_masks_the_secret(hub: TestClient) -> None:
    r = hub.post("/api/admin/connections", json=MAIL)
    assert r.status_code == 201, r.text
    v = r.json()
    assert v["sender"] == "avisos@contoso.com" and v["max_per_hour"] == 200 and v["allowed_ops"] == ["send"]
    assert v["secret"] == "••••••••" and SECRET not in r.text
    html = hub.get("/admin/connections").text
    assert "avisos@contoso.com" in html and 'data-conn-new="mail"' in html
    again = hub.post("/api/admin/connections", json={**MAIL, "name": "outra"})
    assert again.status_code == 400 and "uma única caixa" in again.json()["error"]
    assert hub.put("/api/admin/connections/avisos", json={"max_per_hour": 5}).json()["max_per_hour"] == 5


@pytest.mark.parametrize(
    ("patch", "msg"),
    [
        ({"sender": "sem-arroba"}, "Remetente"),
        ({"sender": "a@b@c.com"}, "Remetente"),
        ({"max_per_hour": 0}, "por hora"),
        ({"max_per_hour": 10_001}, "por hora"),
        ({"client_id": "x"}, "Client ID"),
        ({"secret": ""}, "segredo do cliente"),
    ],
)
def test_mail_connection_validation(hub: TestClient, patch: dict[str, Any], msg: str) -> None:
    r = hub.post("/api/admin/connections", json={**MAIL, **patch})
    assert r.status_code == 400 and msg in r.json()["error"], r.text


def test_mail_connection_test_only_fetches_a_token(hub: TestClient) -> None:
    hub.post("/api/admin/connections", json=MAIL)
    fg = FakeGraph()
    use_graph(hub, fg)
    r = hub.post("/api/admin/connections/avisos/test", json={})
    assert r.status_code == 200 and r.json()["ok"] is True
    assert [s["key"] for s in r.json()["steps"]] == ["token"] and fg.sent == []  # no real e-mail


# ---- Graph ----------------------------------------------------------------------------------------


async def test_graph_send_mail_posts_the_message_as_the_sender() -> None:
    fg = FakeGraph()
    assert await client(fg).send_mail({"subject": "Oi"}) == "graph-req-1"  # Graph's request-id, for support
    path, body = fg.sent[0]
    assert path == "/v1.0/users/avisos@contoso.com/sendMail"
    assert body == {"message": {"subject": "Oi"}, "saveToSentItems": False}


async def test_graph_send_mail_errors() -> None:
    with pytest.raises(StorageError) as e:
        await client(FakeGraph(403)).send_mail({"subject": "Oi"})
    assert e.value.kind == "forbidden" and "Mail.Send" in e.value.message and "denied" in e.value.detail
    big = {"attachments": [{"contentBytes": "A" * (3 * 1024 * 1024)}]}
    with pytest.raises(StorageError) as e:
        await client(FakeGraph()).send_mail(big)
    assert e.value.kind == "too_large" and "3 MB" in e.value.message


def test_message_model_builds_the_graph_message() -> None:
    m = mail.MailMessage.model_validate(
        {
            **BODY,
            "cc": ["b@x.com"],
            "bcc": ["c@x.com"],
            "reply_to": "r@x.com",
            "attachments": [{"name": "a.txt", "content_type": "text/plain", "content_b64": "aGk="}],
        }
    )
    g = m.graph()
    assert g["subject"] == "Pedido aprovado" and g["body"] == {"contentType": "HTML", "content": BODY["html"]}
    assert g["toRecipients"] == [{"emailAddress": {"address": "ana@externo.com"}}]
    assert g["ccRecipients"][0]["emailAddress"]["address"] == "b@x.com"
    assert g["bccRecipients"][0]["emailAddress"]["address"] == "c@x.com"
    assert g["replyTo"] == [{"emailAddress": {"address": "r@x.com"}}]
    assert g["attachments"] == [
        {
            "@odata.type": "#microsoft.graph.fileAttachment",
            "name": "a.txt",
            "contentType": "text/plain",
            "contentBytes": "aGk=",
        }
    ]
    text = mail.MailMessage.model_validate({"to": ["a@x.com"], "subject": "s", "text": "oi"}).graph()
    assert text["body"] == {"contentType": "Text", "content": "oi"} and "replyTo" not in text


@pytest.mark.parametrize(
    "patch",
    [
        {"to": []},
        {"to": ["x"]},
        {"to": ["a@x.com"] * 51},
        {"cc": ["a@x.com"] * 50, "bcc": ["a@x.com"] * 50},
        {"subject": ""},
        {"subject": "a\nb"},
        {"subject": "x" * 256},
        {"html": None},
        {"reply_to": "nope"},
        {"attachments": [{"name": "a", "content_b64": "não é base64!"}]},
        {"extra": 1},
    ],
)
def test_message_model_rejects(patch: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        mail.MailMessage.model_validate({**BODY, **patch})


# ---- broker -----------------------------------------------------------------------------------------


def test_broker_sends_for_a_bound_app_and_audits_without_the_body(hub: TestClient) -> None:
    hub.post("/api/admin/connections", json=MAIL)
    fg = FakeGraph()
    use_graph(hub, fg)
    att = {
        "name": "r.pdf",
        "content_type": "application/pdf",
        "content_b64": base64.b64encode(b"PDF").decode(),
    }
    r = broker(hub).post("/_hub/mail", json={**BODY, "attachments": [att]}, headers=token_of(hub))
    assert r.status_code == 202
    receipt = r.json()["receipt"]
    assert r.json()["status"] == "sent" and receipt["id"].startswith("mail-")
    assert receipt["provider_status"] == 202 and receipt["provider_request_id"] == "graph-req-1"
    assert receipt["recipients"] == 1 and receipt["sent_at"] > 0
    path, sent = fg.sent[0]
    assert path.endswith("/users/avisos@contoso.com/sendMail") and sent["saveToSentItems"] is False
    assert sent["message"]["toRecipients"][0]["emailAddress"]["address"] == "ana@externo.com"
    mine = [e for e in audit_of(hub) if e["title"].startswith("E-mail")]
    assert mine[-1]["title"] == "E-mail enviado" and mine[-1]["scope"] == "inventory"
    assert "1 destinatário" in mine[-1]["detail"] and "Pedido aprovado" in mine[-1]["detail"]
    assert receipt["id"] in mine[-1]["detail"]  # the receipt ties the app's record to the audit trail
    blob = json.dumps(audit_of(hub))
    assert "segredo do corpo" not in blob and att["content_b64"] not in blob and SECRET not in blob


def test_broker_refuses_unbound_apps_bad_tokens_and_bodies(hub: TestClient) -> None:
    hub.post("/api/admin/connections", json=S3)  # collector gets a broker token, but no mail binding
    b = broker(hub)
    assert b.post("/_hub/mail", json=BODY).status_code == 401
    assert b.post("/_hub/mail", json=BODY, headers=token_of(hub, "collector")).status_code == 403
    hub.post("/api/admin/connections", json=MAIL)
    use_graph(hub, FakeGraph())
    r = b.post("/_hub/mail", json={**BODY, "to": ["x"]}, headers=token_of(hub))
    assert r.status_code == 400 and "to" in r.json()["error"]
    assert b.post("/_hub/mail", content=b"{", headers=token_of(hub)).status_code == 400
    big = {**token_of(hub), "content-length": str(7 * 1024 * 1024)}
    assert b.post("/_hub/mail", content=b"{}", headers=big).status_code == 413
    assert any(e["title"] == "E-mail: acesso negado" for e in audit_of(hub))


def test_broker_hourly_limit_per_app(hub: TestClient) -> None:
    hub.post("/api/admin/connections", json={**MAIL, "max_per_hour": 1})
    use_graph(hub, FakeGraph())
    b, auth = broker(hub), token_of(hub)
    assert b.post("/_hub/mail", json=BODY, headers=auth).status_code == 202
    r = b.post("/_hub/mail", json=BODY, headers=auth)
    assert (
        r.status_code == 429
        and int(r.headers["retry-after"]) >= 1
        and "1 e-mails por hora" in r.json()["error"]
    )


def test_broker_maps_graph_403(hub: TestClient) -> None:
    hub.post("/api/admin/connections", json=MAIL)
    use_graph(hub, FakeGraph(403))
    r = broker(hub).post("/_hub/mail", json=BODY, headers=token_of(hub))
    assert r.status_code == 502 and "Mail.Send" in r.json()["error"]
    assert any(e["title"] == "E-mail: falhou" for e in audit_of(hub))


# ---- hub-side send ------------------------------------------------------------------------------


def test_hub_side_send_needs_no_binding(hub: TestClient) -> None:
    store = cast(ConnStore, hub.app.state.conns)  # type: ignore[attr-defined]
    msg = mail.MailMessage.model_validate(BODY)
    with pytest.raises(mail.ConnError) as e:
        run(mail.send(store, msg))
    assert e.value.status == 503
    hub.post("/api/admin/connections", json={**MAIL, "bindings": []})
    fg = FakeGraph()
    use_graph(hub, fg)
    sent = run(mail.send(store, msg))
    assert (
        sent["connection"]["name"] == "avisos" and sent["request_id"] == "graph-req-1" and len(fg.sent) == 1
    )
