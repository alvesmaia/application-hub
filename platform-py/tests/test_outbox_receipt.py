"""Outbox receipt: the hub's confirmation (`POST /{app}/_hub/outbox/ack`) carries what became of each event - an
audit entry recorded, an Inbox item published (with its id) or discarded (with the reason) - so the app knows
whether its approval request reached anyone."""

from typing import Any

import test_f5a as f5a
from fastapi.testclient import TestClient

from hub.ops.outbox_rate import InboxRate

hub, remote = f5a.hub, f5a.remote
ANA = "ana@demo.local"


def ev(i: int, kind: str, **meta: Any) -> dict[str, Any]:
    return {"id": i, "event_id": f"e{i}", "kind": kind, "user": "Ana", "action": "x", "meta": meta}


def pull(c: TestClient) -> None:
    ob = c.app.state.ops_outbox  # type: ignore[attr-defined]
    f5a.call(c, ob.pull_app, "inventory", "http://upstream", f5a.TOKEN, 0)


def test_each_event_gets_its_result_in_the_ack(hub: TestClient, remote: f5a.Remote) -> None:
    remote.events = [
        ev(1, "audit"),
        ev(2, "notification", title="Olá", to_users=[ANA]),
        ev(3, "approval_request", title="Aprovar", approval_id="ap-1", to_users=[ANA]),
        ev(4, "notification", title="Ninguém", to_roles=["Administrador"]),  # administrative role: refused
        ev(
            5, "approval_request", title="Anexo", approval_id="ap-2", to_users=[ANA], attachments=["att-nope"]
        ),
        ev(6, "desconhecido"),
    ]
    pull(hub)
    r = remote.ack_results
    assert r["e1"] == {"result": "recorded"}
    assert r["e2"]["result"] == "published" and r["e2"]["ref"].startswith("i:")
    assert r["e3"]["result"] == "published" and r["e3"]["ref"] != r["e2"]["ref"]
    assert r["e4"]["result"] == "discarded" and "destinatário" in r["e4"]["reason"]
    assert r["e5"]["result"] == "discarded" and "anexo" in r["e5"]["reason"].lower()
    assert r["e6"] == {"result": "ignored", "reason": "tipo desconhecido: desconhecido"}


def test_the_rate_limit_shows_in_the_receipt(hub: TestClient, remote: f5a.Remote) -> None:
    hub.app.state.ops_outbox.rate = InboxRate(per_app=1, per_recipient=10)  # type: ignore[attr-defined]
    remote.events = [
        ev(1, "notification", title="a", to_users=[ANA]),
        ev(2, "notification", title="b", to_users=[ANA]),
    ]
    pull(hub)
    assert remote.ack_results["e1"]["result"] == "published"
    assert remote.ack_results["e2"] == {"result": "discarded", "reason": "limite de 1/min por app atingido"}


def test_a_failed_ack_resends_the_same_results(hub: TestClient, remote: f5a.Remote) -> None:
    remote.events = [ev(1, "notification", title="Olá", to_users=[ANA])]
    remote.fail_ack = True
    pull(hub)
    remote.fail_ack = False
    pull(hub)  # redelivered: not applied again, but the stored result goes with the ack
    assert remote.ack_results["e1"]["result"] == "published" and remote.acks == [["e1"]]
