"""Status of the approval e-mails for the app: each send (pending to the approvers, the final outcome to the
requester) is kept in the request with the HTTP status and Graph's request-id; the app reads it through the broker,
`GET /_hub/approvals/{approval_id}` (only its own requests)."""

from __future__ import annotations

from typing import Any

import pytest
import test_mail as tm
from fastapi.testclient import TestClient

from hub.connections import broker as broker_mod
from hub.ux import approval_mail
from hub.ux.inbox import approval_of, item_of

hub = tm.hub
REQUESTER, APPROVER = "req@fora.com", "ana@fora.com"


def broker(c: TestClient) -> TestClient:
    s = c.app.state  # type: ignore[attr-defined]
    return TestClient(broker_mod.build_broker(s.conns, s.admin, b"k" * 32, inbox=s.inbox))


def request_item(c: TestClient, ext: str = "ap-1", app: str = "inventory") -> int:
    it = item_of("approval", app, "Compra", by=REQUESTER, to_users=[APPROVER], approval=approval_of(ext))
    return int(c.app.state.inbox.push(it))  # type: ignore[attr-defined]


def deliver(c: TestClient, item_id: int, event: str = "pending") -> None:
    tm.run(approval_mail.deliver(c.app, item_id, event))  # type: ignore[arg-type]


def status(c: TestClient, ext: str = "ap-1", app: str = "inventory") -> Any:
    return broker(c).get(f"/_hub/approvals/{ext}", headers=tm.token_of(c, app))


def mail_on(c: TestClient, fg: tm.FakeGraph) -> None:
    c.post("/api/admin/connections", json=tm.MAIL)
    tm.use_graph(c, fg)


def test_pending_and_outcome_sends_are_kept_with_the_status(hub: TestClient) -> None:
    mail_on(hub, tm.FakeGraph())
    n = request_item(hub)
    deliver(hub, n)
    deliver(hub, n, "approved")
    r = status(hub)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["approval_id"] == "ap-1" and body["ref"] == f"i:{n}" and body["status"] == "pending"
    pending, done = body["mails"]
    assert pending["event"] == "pending" and pending["to"] == APPROVER and pending["status"] == 202
    assert pending["request_id"] == "graph-req-1" and pending["error"] == "" and pending["at"] > 0
    assert done["event"] == "approved" and done["to"] == REQUESTER and done["status"] == 202


def test_a_refused_send_keeps_the_status_and_the_reason(hub: TestClient) -> None:
    mail_on(hub, tm.FakeGraph(403))
    deliver(hub, request_item(hub))
    (m,) = status(hub).json()["mails"]
    assert (
        m["status"] == 502 and m["request_id"] == "" and "Mail.Send" in m["error"]
    )  # = /_hub/mail: Graph refused
    assert tm.SECRET not in str(m)


def test_without_a_mail_connection_each_recipient_shows_503(hub: TestClient) -> None:
    # the app's broker token comes from another connection bound to it; there is no mail connection
    hub.post("/api/admin/connections", json={**tm.S3, "bindings": [{"app": "inventory", "env": "producao"}]})
    deliver(hub, request_item(hub))
    (m,) = status(hub).json()["mails"]
    assert m["status"] == 503 and m["to"] == APPROVER and "e-mail" in m["error"]


@pytest.mark.parametrize("ext", ["nao-existe", "ap-2"])
def test_only_the_apps_own_requests(hub: TestClient, ext: str) -> None:
    mail_on(hub, tm.FakeGraph())
    request_item(hub, "ap-2", app="suppliers")  # another app's request with that id
    assert status(hub, ext).status_code == 404
    assert broker(hub).get("/_hub/approvals/ap-2").status_code == 401
