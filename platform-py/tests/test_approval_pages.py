"""Approvals pages (`/approvals`, `/approvals/{id}`), the Inbox links to them and the approval e-mails
(stage handover, final outcome, outbox ingest) through a fake Graph mailbox."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, cast

import httpx
import pytest
from admin_helper import add_user, make_hub
from fastapi.testclient import TestClient
from test_mail import MAIL, FakeGraph, use_graph

from hub.ops.outbox import Outbox
from hub.ux import approval_flow as flow
from hub.ux import approval_mail
from hub.ux.inbox import InboxStore, approval_of, item_of

ME = "admin@demo.local"  # the test session (role Administrador)
TOKEN = "t" * 32


class FakeApp:
    """The app's side of the decision callback: records the calls and takes every decision."""

    def __init__(self) -> None:
        self.calls: list[httpx.Request] = []

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.calls.append(req)
        return httpx.Response(200, json={"status": "approved"})


@pytest.fixture
def hub(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("HUB_INTERNAL_TOKEN_SERVICEDESK", TOKEN)
    monkeypatch.setenv("HUB_PUBLIC_URL", "https://hub.corp.com")
    return make_hub(tmp_path, monkeypatch, FakeApp())


def inbox_of(c: TestClient) -> InboxStore:
    return cast(InboxStore, c.app.state.inbox)  # type: ignore[attr-defined]


def staged(c: TestClient, stages: list[dict[str, Any]], title: str, by: str = "req@fora.com") -> int:
    ap = flow.staged_approval(approval_of(f"ap-{title}"), stages)
    it = item_of("approval", "servicedesk", title, by=by, source=f"servicedesk:{title}", approval=ap)
    return inbox_of(c).push(it | {"link": "/apps/servicedesk/requests?x=1", "body": "Detalhe do pedido"})


def two_stages(c: TestClient, title: str = "Compra") -> int:
    second = {"approvers": [{"user": "ext@fora.com"}, {"role": "Gestor"}], "rule": "all"}
    return staged(c, [{"approvers": [{"user": ME}]}, second], title)


def with_mail(c: TestClient) -> FakeGraph:
    assert c.post("/api/admin/connections", json={**MAIL, "bindings": []}).status_code < 300
    fg = FakeGraph()
    use_graph(c, fg)
    return fg


def sent_to(fg: FakeGraph) -> list[tuple[str, str]]:
    return [
        (m["message"]["toRecipients"][0]["emailAddress"]["address"], m["message"]["subject"])
        for _, m in fg.sent
    ]


def test_list_filters_and_app_header(hub: TestClient) -> None:
    mine = two_stages(hub, "Para-mim")
    asked = staged(hub, [{"approvers": [{"user": "ana@x.com"}]}], "Pedi-eu", by=ME)
    done = staged(hub, [{"approvers": [{"user": ME}]}], "Ja-foi")
    inbox_of(hub).items[done]["approval"] |= {"status": "approved", "outcome": "approved"}
    inbox_of(hub).items[done]["approval"]["history"] = [{"who": ME, "stage": 0}]

    def listed(url: str) -> list[str]:  # the page's rows (the bell popover lists the Inbox too)
        return [str(m) for m in re.findall(r'data-approval="i:(\d+)"', hub.get(url).text)]

    assert listed("/approvals") == [str(mine)]
    assert listed("/approvals?filter=requested") == [str(asked)]
    assert listed("/approvals?filter=decided") == [str(done)]
    page = hub.get("/approvals").text
    assert "Etapa 1 de 2" in page and 'class="hub-tabbar"' in page
    by_app = hub.get("/approvals?app=servicedesk").text
    assert "Aprovações · App Servicedesk" in by_app and listed("/approvals?app=servicedesk") == [str(mine)]
    assert listed("/approvals?app=inventory") == []


def test_detail_for_participants_only(hub: TestClient) -> None:
    item = two_stages(hub)
    page = hub.get(f"/approvals/i:{item}")
    assert page.status_code == 200
    for bit in ("Compra", "Detalhe do pedido", "req@fora.com", "App Servicedesk", "Etapa 1 de 2"):
        assert bit in page.text, bit
    assert 'href="/apps/servicedesk/requests?x=1"' in page.text and "ext@fora.com" in page.text
    assert f'data-item="i:{item}"' in page.text and 'data-decide="approve"' in page.text
    other = add_user(hub, "leitor", ["User"])
    assert other.get(f"/approvals/i:{item}").status_code == 404
    assert hub.get("/approvals/i:999").status_code == 404 and hub.get("/approvals/xyz").status_code == 404


def test_deciding_hands_over_to_stage_two_by_email(hub: TestClient) -> None:
    add_user(hub, "gestor1", ["Gestor"])
    fg = with_mail(hub)
    item = two_stages(hub)
    r = hub.post(f"/api/me/inbox/i:{item}/decide", json={"decision": "approve", "comment": "ok"})
    assert r.json() == {"ok": True, "status": "pending"}
    got = sent_to(fg)
    assert sorted(got) == [
        ("ext@fora.com", "Aprovação pendente: Compra"),
        ("gestor1@demo.local", "Aprovação pendente: Compra"),
    ]
    html = fg.sent[0][1]["message"]["body"]["content"]
    assert "https://hub.corp.com/approvals/app/servicedesk/ap-Compra" in html  # the stable link
    page = hub.get(f"/approvals/i:{item}").text  # the history shows the decision, no longer decidable by me
    assert "ok" in page and 'data-decide="approve"' not in page


def test_no_mail_connection_means_no_mail_and_the_decision_stands(hub: TestClient) -> None:
    item = two_stages(hub)
    r = hub.post(f"/api/me/inbox/i:{item}/decide", json={"decision": "approve"})
    assert r.json() == {"ok": True, "status": "pending"}
    assert inbox_of(hub).items[item]["approval"]["stage"] == 1


def test_final_outcome_mails_the_requester(hub: TestClient) -> None:
    fg = with_mail(hub)
    it = item_of(
        "approval", "servicedesk", "Férias", by="req@fora.com", source="servicedesk:f", to_roles=["Administrador"],
        approval=approval_of("ap-f"),
    )  # fmt: skip
    item = inbox_of(hub).push(it)
    r = hub.post(f"/api/me/inbox/i:{item}/decide", json={"decision": "approve", "comment": "boas férias"})
    assert r.json()["status"] == "approved"
    assert sent_to(fg) == [("req@fora.com", "Pedido aprovado: Férias")]
    assert "boas férias" in fg.sent[0][1]["message"]["body"]["content"]
    (kept,) = inbox_of(hub).items[item]["approval"]["mails"]  # the app reads it at GET /_hub/approvals/ap-f
    assert (kept["event"], kept["to"], kept["status"]) == ("approved", "req@fora.com", 202)


async def test_outbox_ingest_mails_the_first_stage(hub: TestClient) -> None:
    fg = with_mail(hub)
    meta = {"approval_id": "c-9", "title": "Notebook", "stages": [{"approvers": [{"user": "ana@fora.com"}]}]}
    ev = {"event_id": "evt-9", "kind": "approval_request", "user": "req@fora.com", "meta": meta}
    outbox = Outbox(hub.app, cast(Any, None), cast(Any, None), cast(Any, None))  # type: ignore[arg-type]
    outbox._notice("servicedesk", ev)
    outbox._notice("servicedesk", ev)  # the same event again: no second e-mail
    for task in list(approval_mail.TASKS):
        await task
    assert sent_to(fg) == [("ana@fora.com", "Aprovação pendente: Notebook")]


def test_inbox_links_approvals_to_the_page_and_shows_the_stage(hub: TestClient) -> None:
    item = two_stages(hub)
    page = hub.get("/inbox").text
    assert f'href="/approvals/i:{item}"' in page and "Etapa 1 de 2" in page
    assert 'href="/approvals"' in page  # the Inbox | Approvals tabs


def test_login_returns_to_the_request(hub: TestClient) -> None:
    hub.headers.pop("cookie", None)
    hub.cookies.clear()
    r = hub.get("/approvals/i:5")
    assert r.status_code == 303 and r.headers["location"] == "/login?next=/approvals/i%3A5"
    login = {"email": ME, "password": "test-password", "next": "/approvals/i:5"}
    assert hub.post("/login", data=login).headers["location"] == "/approvals/i:5"


def test_account_prefs_turn_the_approval_email_off(hub: TestClient) -> None:
    assert 'name="approval.mail" checked' in hub.get("/account").text  # on by default
    prefs = {"channels": {"approval": {"in_app": True, "mail": False}}}
    assert hub.put("/api/me/prefs", json=prefs).status_code == 200
    page = hub.get("/account").text
    assert 'name="approval.mail"' in page and 'name="approval.mail" checked' not in page
    assert 'name="alert.mail"' not in page  # only approvals send e-mail
