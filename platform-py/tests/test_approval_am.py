"""Actionable Messages (Outlook) on the approval e-mails: off by default; with `HUB_AM_ORIGINATOR` and
`HUB_AM_AUDIENCE` the pending e-mail carries an Adaptive Card whose refresh and Approve/Reject come back to
`POST /am/approvals/{ticket}` with Entra's token - only the e-mail's own recipient decides, by the Inbox rules."""

from __future__ import annotations

import base64
import json
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

import httpx
import pytest
import test_mail as tm
from admin_helper import make_hub
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from fastapi.testclient import TestClient
from pydantic import ValidationError
from test_mail import MAIL, FakeGraph, use_graph

from hub.models import AppApprovals, AppManifest, approvals_error
from hub.ops import package_checks
from hub.ux import approval_am as am
from hub.ux import approval_flow as flow
from hub.ux import approval_mail
from hub.ux.inbox import approval_of, item_of

ME = "admin@demo.local"
TID = "7e452fae-128d-4f20-8c93-4bdbec12cf35"
AUD = "api://auth-am-test/0000"
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def jwks() -> dict[str, Any]:
    n = KEY.public_key().public_numbers()
    raw = lambda i: i.to_bytes((i.bit_length() + 7) // 8, "big")  # noqa: E731
    return {"keys": [{"kty": "RSA", "kid": "k1", "n": _b64(raw(n.n)), "e": _b64(raw(n.e))}]}


def token(**over: Any) -> str:
    now = int(time.time())
    claims = {
        "iss": f"https://login.microsoftonline.com/{TID}/v2.0",
        "aud": AUD,
        "azp": am.ACTION_APP,
        "tid": TID,
        "preferred_username": ME,
        "exp": now + 600,
        "nbf": now - 10,
    } | over
    head = _b64(json.dumps({"alg": "RS256", "kid": "k1", "typ": "JWT"}).encode())
    body = _b64(json.dumps(claims).encode())
    sig = KEY.sign(f"{head}.{body}".encode(), padding.PKCS1v15(), hashes.SHA256())
    return f"{head}.{body}.{_b64(sig)}"


class FakeApp:
    """The app's decision endpoint (approves) and Entra's signing keys."""

    def __call__(self, req: httpx.Request) -> httpx.Response:
        if req.url.path.endswith("/discovery/v2.0/keys"):
            return httpx.Response(200, json=jwks())
        return httpx.Response(200, json={"status": "approved"})


@pytest.fixture
def hub(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("HUB_INTERNAL_TOKEN_SERVICEDESK", "t" * 32)
    monkeypatch.setenv("HUB_PUBLIC_URL", "https://hub.corp.com")
    fake = FakeApp()
    monkeypatch.setattr(am, "TRANSPORT", httpx.MockTransport(fake))
    am.KEYS.clear()
    return make_hub(tmp_path, monkeypatch, fake)


def hub_am(monkeypatch: pytest.MonkeyPatch) -> None:
    """The admin turned Actionable Messages on in the hub."""
    monkeypatch.setenv("HUB_AM_ORIGINATOR", "11111111-aaaa-bbbb-cccc-222222222222")
    monkeypatch.setenv("HUB_AM_AUDIENCE", AUD)
    monkeypatch.setenv("HUB_AM_TENANT", TID)


def opt_in(c: TestClient, app_id: str = "servicedesk") -> None:
    """The app's manifest asks for the Outlook card (`approvals.outlook_card`)."""
    reg = c.app.state.gateway.registry  # type: ignore[attr-defined]
    entry = reg.get(app_id)
    reg.add(replace(entry, manifest=AppManifest(id=app_id, approvals=AppApprovals(outlook_card=True))))


@pytest.fixture
def am_on(hub: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    hub_am(monkeypatch)
    opt_in(hub)


def pending(c: TestClient) -> tuple[int, FakeGraph]:
    assert c.post("/api/admin/connections", json={**MAIL, "bindings": []}).status_code < 300
    fg = FakeGraph()
    use_graph(c, fg)
    it = item_of(
        "approval", "servicedesk", "Comprar monitor", by="req@fora.com", to_users=[ME], source="sd:e1"
    )
    n = int(c.app.state.inbox.push(it | {"approval": approval_of("sd-1")}))  # type: ignore[attr-defined]
    tm.run(approval_mail.deliver(c.app, n, "pending"))  # type: ignore[arg-type]
    return n, fg


def card_of(html: str) -> dict[str, Any]:
    raw = html.split('<script type="application/adaptivecard+json">')[1].split("</script>")[0]
    return json.loads(raw)


def sent_html(fg: FakeGraph) -> str:
    return str(fg.sent[-1][1]["message"]["body"]["content"])


def ticket_of(fg: FakeGraph) -> str:
    return str(card_of(sent_html(fg))["autoInvokeAction"]["url"]).rsplit("/", 1)[1]


def test_off_by_default_the_email_has_no_card(hub: TestClient) -> None:
    _, fg = pending(hub)
    assert "adaptivecard" not in sent_html(fg)


def test_on_in_the_hub_but_the_app_did_not_ask_no_card(
    hub: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    hub_am(monkeypatch)
    _, fg = pending(hub)
    assert "adaptivecard" not in sent_html(fg)


def test_the_app_asks_but_the_hub_is_off_no_card(hub: TestClient) -> None:
    opt_in(hub)
    _, fg = pending(hub)
    assert "adaptivecard" not in sent_html(fg)


def test_the_manifest_key_is_a_bool_and_nothing_else() -> None:
    assert AppManifest(id="x").approvals.outlook_card is False
    assert AppManifest.model_validate({"id": "x", "approvals": {"outlook_card": True}}).approvals.outlook_card
    for bad in ({"outlook_card": "sim"}, {"outlook_cards": True}):
        with pytest.raises(ValidationError):
            AppManifest.model_validate({"id": "x", "approvals": bad})


def test_the_deploy_and_the_cli_refuse_a_bad_approvals_key() -> None:
    assert approvals_error(None) is None and approvals_error({"outlook_card": True}) is None
    assert (
        approvals_error({"outlook_card": "sim"}) == "approvals.outlook_card: Input should be a valid boolean"
    )
    assert str(approvals_error({"cards": True})).startswith("approvals.cards:")
    assert package_checks._policy_error({"approvals": {"outlook_card": 1}}).startswith(
        "approvals.outlook_card"
    )


def test_on_the_pending_email_carries_the_card(hub: TestClient, am_on: None) -> None:
    _, fg = pending(hub)
    html = sent_html(fg)
    assert (
        html.startswith("<html><head>") and "Comprar monitor" in html
    )  # the HTML body stays for other clients
    card = card_of(html)
    assert card["type"] == "AdaptiveCard" and card["originator"] == "11111111-aaaa-bbbb-cccc-222222222222"
    url = card["autoInvokeAction"]["url"]
    assert (
        url.startswith("https://hub.corp.com/am/approvals/") and card["autoInvokeAction"]["method"] == "POST"
    )
    acts = {a["title"]: a for a in card["actions"] if a["type"] == "Action.Http"}
    assert set(acts) == {"Aprovar", "Recusar"} and acts["Aprovar"]["url"] == url
    assert json.loads(acts["Aprovar"]["body"].replace("{{comment.value}}", "x")) == {
        "decision": "approve",
        "comment": "x",
    }


def test_approving_from_outlook(hub: TestClient, am_on: None) -> None:
    n, fg = pending(hub)
    tk = ticket_of(fg)
    auth = {"authorization": f"Bearer {token()}"}
    refresh = hub.post(f"/am/approvals/{tk}", content="", headers=auth)
    assert refresh.status_code == 200 and refresh.headers["card-update-in-body"] == "true"
    assert any(a["type"] == "Action.Http" for a in refresh.json()["actions"])
    r = hub.post(f"/am/approvals/{tk}", json={"decision": "approve", "comment": "ok"}, headers=auth)
    assert r.status_code == 200, r.text
    assert hub.app.state.inbox.items[n]["approval"]["status"] == "approved"  # type: ignore[attr-defined]
    assert not any(a["type"] == "Action.Http" for a in r.json().get("actions", []))  # decided: no buttons
    assert "Aprovado" in json.dumps(r.json(), ensure_ascii=False)


@pytest.mark.parametrize(
    "bad",
    [
        {"aud": "api://outro"},
        {"azp": "outro-app"},
        {
            "tid": "00000000-0000-0000-0000-000000000000",
            "iss": "https://login.microsoftonline.com/00000000-0000-0000-0000-000000000000/v2.0",
        },
        {"exp": 10},
        {"iss": "https://evil.example/v2.0"},
    ],
)
def test_a_token_out_of_shape_is_refused(hub: TestClient, am_on: None, bad: dict[str, Any]) -> None:
    _, fg = pending(hub)
    r = hub.post(
        f"/am/approvals/{ticket_of(fg)}",
        json={"decision": "approve"},
        headers={"authorization": f"Bearer {token(**bad)}"},
    )
    assert r.status_code == 401 and r.headers["card-action-status"]


def test_only_the_emails_recipient_decides(hub: TestClient, am_on: None) -> None:
    n, fg = pending(hub)
    tk = ticket_of(fg)
    other = {"authorization": f"Bearer {token(preferred_username='outro@fora.com')}"}
    r = hub.post(f"/am/approvals/{tk}", json={"decision": "approve"}, headers=other)
    assert r.status_code == 403 and r.headers["card-action-status"]
    assert hub.app.state.inbox.items[n]["approval"]["status"] == "pending"  # type: ignore[attr-defined]
    assert hub.post(f"/am/approvals/{tk}", json={"decision": "approve"}).status_code == 401  # no token
    bogus = hub.post(
        "/am/approvals/nao-existe",
        json={"decision": "approve"},
        headers={"authorization": f"Bearer {token()}"},
    )
    assert bogus.status_code == 404


def test_off_the_route_answers_404(hub: TestClient) -> None:
    assert hub.post("/am/approvals/qualquer", json={"decision": "approve"}).status_code == 404


def test_staged_the_next_stage_gets_its_card_and_the_first_loses_the_buttons(
    hub: TestClient, am_on: None
) -> None:
    assert hub.post("/api/admin/connections", json={**MAIL, "bindings": []}).status_code < 300
    fg = FakeGraph()
    use_graph(hub, fg)
    stages = [{"approvers": [{"user": ME}]}, {"approvers": [{"user": "dois@fora.com"}]}]
    ap = flow.staged_approval(approval_of("sd-2"), stages)
    it = item_of(
        "approval", "servicedesk", "Compra em etapas", by="req@fora.com", source="sd:e2", approval=ap
    )
    n = int(hub.app.state.inbox.push(it))  # type: ignore[attr-defined]
    tm.run(approval_mail.deliver(hub.app, n, "pending"))  # type: ignore[arg-type]
    tk, auth = ticket_of(fg), {"authorization": f"Bearer {token()}"}
    r = hub.post(f"/am/approvals/{tk}", json={"decision": "approve", "comment": ""}, headers=auth)
    assert r.status_code == 200, r.text
    assert hub.app.state.inbox.items[n]["approval"]["stage"] == 1  # type: ignore[attr-defined]
    for card in (r.json(), hub.post(f"/am/approvals/{tk}", content="", headers=auth).json()):
        assert not any(a["type"] == "Action.Http" for a in card["actions"])  # stage 1 done: no buttons
    to = fg.sent[-1][1]["message"]["toRecipients"][0]["emailAddress"]["address"]
    assert to == "dois@fora.com" and "adaptivecard" in sent_html(fg)  # stage 2 gets its own card


def test_the_card_says_the_stage_and_who_decided_only_at_the_end() -> None:
    stages = [{"approvers": [{"user": ME}]}, {"approvers": [{"user": "dois@fora.com"}]}]
    ap = flow.staged_approval(approval_of("sd-3"), stages) or {}
    it = item_of("approval", "servicedesk", "Compra", by="req@fora.com", approval=ap)
    it["approval"] |= {"stage": 1, "decided_by": ME}  # stage 1 decided, stage 2 waiting
    text = json.dumps(am.card(it, "SD", "https://h/am/x", "https://h/p", "pt-BR"), ensure_ascii=False)
    assert "Etapa 2 de 2 · Aguardando decisão" in text and "Decidido por" not in text
    it["approval"] |= {"status": "approved"}
    done = json.dumps(am.card(it, "SD", "https://h/am/x", "https://h/p", "pt-BR"), ensure_ascii=False)
    assert f"Aprovado · Decidido por {ME}" in done
