"""The request opened as a modal over the app's own screen: `?hub-approval=<approval_id>` on any app page makes
the shell load `/approvals/app/{app}/{id}/card` (the request's card: the hub decides, as on its page); with
`open_in_app` the e-mail's button goes to the app's link with that parameter instead of the hub's page."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from admin_helper import add_user, make_hub
from fastapi.testclient import TestClient

from hub.ops.outbox import item_from_notice
from hub.ux import approval_mail
from hub.ux.inbox import approval_of, item_of

ME = "admin@demo.local"


@pytest.fixture
def hub(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    return make_hub(tmp_path, monkeypatch)


def request_item(c: TestClient, link: str = "/apps/servicedesk/requests?protocolo=SD-1", **ap: Any) -> int:
    it = item_of(
        "approval",
        "servicedesk",
        "Comprar monitor",
        body="Para o novo analista",
        link=link,
        by="req@fora.com",
        to_users=[ME],
        source="servicedesk:evt-1",
        approval=approval_of("sd-1") | ap,
    )
    return int(c.app.state.inbox.push(it))  # type: ignore[attr-defined]


def test_the_card_is_a_partial_with_the_decision(hub: TestClient) -> None:
    n = request_item(hub)
    r = hub.get("/approvals/app/servicedesk/sd-1/card")
    assert r.status_code == 200 and "<html" not in r.text
    for bit in ("Comprar monitor", "Para o novo analista", "req@fora.com", f'data-item="i:{n}"'):
        assert bit in r.text, bit
    assert 'data-decide="approve"' in r.text and 'role="dialog"' in r.text
    assert f'href="/approvals/i:{n}"' in r.text  # the full page, for the stages, history and files


def test_the_card_only_for_participants(hub: TestClient) -> None:
    request_item(hub)
    other = add_user(hub, "leitor", ["User"])
    assert other.get("/approvals/app/servicedesk/sd-1/card").status_code == 404
    assert hub.get("/approvals/app/servicedesk/nao-existe/card").status_code == 404
    assert hub.get("/approvals/app/inventory/sd-1/card").status_code == 404


def test_a_decided_request_shows_its_status_without_buttons(hub: TestClient) -> None:
    n = request_item(hub)
    hub.app.state.inbox.items[n]["approval"]["status"] = "approved"  # type: ignore[attr-defined]
    r = hub.get("/approvals/app/servicedesk/sd-1/card")
    assert (
        r.status_code == 200 and 'data-decide="approve"' not in r.text and 'data-status="approved"' in r.text
    )


@pytest.mark.parametrize(
    ("link", "open_in_app", "expected"),
    [
        (
            "/apps/servicedesk/requests?protocolo=SD-1",
            True,
            "https://hub.corp.com/apps/servicedesk/requests?protocolo=SD-1&hub-approval=sd-1",
        ),
        (
            "/apps/servicedesk/requests",
            True,
            "https://hub.corp.com/apps/servicedesk/requests?hub-approval=sd-1",
        ),
        (
            "/apps/servicedesk/requests#x",
            True,
            "https://hub.corp.com/apps/servicedesk/requests?hub-approval=sd-1#x",
        ),
        ("/apps/servicedesk/requests", False, "https://hub.corp.com/approvals/app/servicedesk/sd-1"),
        ("", True, "https://hub.corp.com/approvals/app/servicedesk/sd-1"),  # no link: the hub's page
    ],
)
def test_the_mail_button_opens_the_app_only_when_asked(link: str, open_in_app: bool, expected: str) -> None:
    ap = approval_of("sd-1") | ({"open_in_app": True} if open_in_app else {})
    it = item_of("approval", "servicedesk", "Compra", link=link, approval=ap)
    assert approval_mail.request_url(it, 1, "https://hub.corp.com") == expected


def test_open_in_app_comes_from_the_apps_request() -> None:
    ev = {"kind": "approval_request", "event_id": "evt-1", "at": 1, "user": "req@fora.com"}
    meta = {"approval_id": "sd-1", "title": "Compra", "to_users": ["ana@fora.com"], "link": "/servicedesk/x"}
    it = item_from_notice("servicedesk", ev | {"meta": meta | {"open_in_app": True}}, [])
    assert it is not None and it["approval"]["open_in_app"] is True
    plain = item_from_notice("servicedesk", ev | {"meta": meta | {"open_in_app": "sim"}}, [])
    assert plain is not None and "open_in_app" not in plain["approval"]


def test_the_app_page_may_reach_only_its_own_requests_cards() -> None:
    from hub.gateway.csp import csp_with

    csp = csp_with("http://h", "servicedesk", [])
    connect = csp.split("connect-src ")[1].split(";")[0]
    assert "http://h/approvals/app/servicedesk/" in connect.split()
    assert "/api/" not in connect and "/approvals/app/inventory" not in connect


def test_deciding_from_the_modal(hub: TestClient) -> None:
    n = request_item(hub)
    r = hub.post("/approvals/app/servicedesk/sd-1/decide", json={"decision": "reject", "comment": "não"})
    # no app behind the fake gateway: the hub keeps the decision as `error` (same as the Inbox)
    assert r.status_code == 502 and hub.app.state.inbox.items[n]["approval"]["status"] == "error"  # type: ignore[attr-defined]
    assert hub.post("/approvals/app/inventory/sd-1/decide", json={"decision": "reject"}).status_code == 404
    assert hub.post("/approvals/app/servicedesk/sd-1/decide", json={"x": 1}).status_code == 400
    other = add_user(hub, "leitor", ["User"])
    assert (
        other.post("/approvals/app/servicedesk/sd-1/decide", json={"decision": "approve"}).status_code == 404
    )
