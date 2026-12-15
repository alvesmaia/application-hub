"""Staged approvals through the store (concurrency), the outbox ingest and the routes."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any, cast

import httpx
import pytest
from fastapi.testclient import TestClient
from test_inbox import HDR, make_client

from hub.ops.outbox import item_from_notice
from hub.ux import approval_flow as flow
from hub.ux.inbox import InboxError, InboxStore, Who, approval_of, item_of

ANA = Who(id="u-ana", email="ana@x", name="Ana")
BIA = Who(id="u-bia", email="bia@x", name="Bia")
CAIO = Who(id="u-caio", email="caio@x", name="Caio")
ME = "admin@demo.local"  # the test session (role Administrador)


def store_of(c: TestClient) -> InboxStore:
    return cast(InboxStore, c.app.state.inbox)  # type: ignore[attr-defined]


def staged(
    stages: list[dict[str, Any]], by: str = "req@x", source: str = "servicedesk:evt-7"
) -> dict[str, Any]:
    ap = flow.staged_approval(approval_of("ap-7"), stages)
    return item_of("approval", "servicedesk", "Compra", by=by, source=source, approval=ap)


def test_two_replicas_deciding_at_once_advance_the_stage_once(tmp_path: Path) -> None:
    a, b = InboxStore(tmp_path / "inbox.json"), InboxStore(tmp_path / "inbox.json")
    users = [{"user": "ana@x"}, {"user": "bia@x"}]
    item_id = a.push(staged([{"approvers": users}, {"approvers": [{"user": "caio@x"}]}]))
    b.reload_if_changed()
    a.begin(ANA, item_id, "approve", "")
    with pytest.raises(InboxError) as late:  # replica b rereads under the lock: the stage already moved on
        b.begin(BIA, item_id, "approve", "")
    assert late.value.status == 404
    ap = b.items[item_id]["approval"]
    assert ap["stage"] == 1 and len(ap["history"]) == 1
    assert b.begin(CAIO, item_id, "approve", "")["approval"]["outcome"] == "approved"


def test_outbox_meta_with_stages_becomes_a_staged_item() -> None:
    meta = {
        "approval_id": "c-1",
        "title": "Compra",
        "stages": [{"approvers": [{"user": "Ana@X"}, {"role": "Admin"}], "rule": "all"}],
    }
    ev = {"event_id": "evt-1", "kind": "approval_request", "user": "req@x", "meta": meta}
    it = item_from_notice("servicedesk", ev, [], lambda rs: [r for r in rs if r != "Admin"])
    assert it is not None and it["approval"]["stages"] == [{"approvers": [{"user": "ana@x"}], "rule": "all"}]
    assert it["approval"]["attachments"] == [] and it["approval"]["status"] == "pending"
    bad = {**ev, "meta": meta | {"stages": [{"approvers": []}]}}
    assert item_from_notice("servicedesk", bad, []) is None
    legacy = {**ev, "meta": {"approval_id": "c-1", "to_users": ["ana@x"]}}
    assert not flow.is_staged((item_from_notice("servicedesk", legacy, []) or {})["approval"])


def test_decide_route_runs_the_engine_and_delivers_only_the_final_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[httpx.Request] = []

    def app_side(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(200, json={"status": "approved"})

    c = make_client(tmp_path, monkeypatch, app_side)
    store = store_of(c)
    stages = [
        {"approvers": [{"user": "bia@x"}]},
        {"approvers": [{"user": ME}, {"user": "caio@x"}], "rule": "all"},
    ]
    item_id = store.push(staged(stages))
    assert c.get("/api/me/approvals").json()["items"] == []  # stage 2 not reached yet
    store.begin(BIA, item_id, "approve", "ok")
    mine = c.get("/api/me/approvals").json()["items"]
    assert [(i["id"], i["can_decide"], i["stage"]) for i in mine] == [(f"i:{item_id}", True, 1)]
    r = c.post(f"/api/me/inbox/i:{item_id}/decide", json={"decision": "approve"}, headers=HDR)
    assert r.json() == {"ok": True, "status": "pending"} and seen == []  # caio still has to approve
    store.begin(CAIO, item_id, "approve", "")
    assert store.items[item_id]["approval"]["status"] == "sending"


def test_final_decision_callback_carries_the_history(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[httpx.Request] = []

    def app_side(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(200, json={"status": "rejected"} if len(seen) > 1 else {"error": "x"})

    c = make_client(tmp_path, monkeypatch, app_side)
    store = store_of(c)
    item_id = store.push(
        staged([{"approvers": [{"user": "bia@x"}]}, {"approvers": [{"role": "Administrador"}]}])
    )
    store.begin(BIA, item_id, "approve", "")
    first = c.post(
        f"/api/me/inbox/i:{item_id}/decide", json={"decision": "reject", "comment": "não"}, headers=HDR
    )
    assert first.status_code == 502  # the app failed: the final result waits to be resent
    item = c.get("/api/me/inbox").json()["items"][0]
    assert item["approval"]["status"] == "error" and item["approval"]["can_decide"]
    assert item["approval"]["stage"] == 1 and len(item["approval"]["history"]) == 2
    wrong = c.post(f"/api/me/inbox/i:{item_id}/decide", json={"decision": "approve"}, headers=HDR)
    assert wrong.status_code == 409
    again = c.post(f"/api/me/inbox/i:{item_id}/decide", json={"decision": "reject"}, headers=HDR)
    assert again.json() == {"ok": True, "status": "rejected"}
    body = json.loads(seen[-1].content)
    assert body["decision"] == "reject" and body["comment"] == "não" and body["event_id"] == "evt-7"
    assert [(h["stage"], h["email"], h["decision"]) for h in body["history"]] == [
        (0, "bia@x", "approve"),
        (1, ME, "reject"),
    ]


def test_detail_is_for_participants_only(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    c = make_client(tmp_path, monkeypatch)
    store = store_of(c)
    mine = store.push(staged([{"approvers": [{"user": "bia@x"}]}], by=ME, source="servicedesk:evt-1"))
    other = store.push(staged([{"approvers": [{"user": "bia@x"}]}], source="servicedesk:evt-2"))
    d = c.get(f"/api/me/approvals/i:{mine}").json()
    assert d["requested"] is True and d["can_decide"] is False and d["attachments"] == []
    assert d["stages"][0]["state"] == "current" and d["current"] == {"users": ["bia@x"], "roles": []}
    listed = c.get("/api/me/approvals").json()["items"]
    assert [i["id"] for i in listed] == [f"i:{mine}"]  # requested by me; `other` is not mine
    assert c.get(f"/api/me/approvals/i:{other}").status_code == 200  # auditor (ver_auditoria) sees all
    monkeypatch.setattr("hub.gate.permissions", lambda _u, _r: (["acessar_aplicacoes"], None))
    assert c.get(f"/api/me/approvals/i:{other}").status_code == 404
    assert c.get(f"/api/me/approvals/i:{mine}").status_code == 200
    assert c.get("/api/me/approvals/xyz").status_code == 404
    assert c.get("/api/me/approvals/i:999").status_code == 404


def test_legacy_approvals_show_in_the_list(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    c = make_client(tmp_path, monkeypatch)
    store = store_of(c)
    legacy = item_of(
        "approval",
        "servicedesk",
        "Velho",
        by="op@x",
        source="servicedesk:evt-3",
        to_roles=["Administrador"],
        approval=approval_of("ap-3"),
    )
    item_id = store.push(legacy)
    [row] = c.get("/api/me/approvals").json()["items"]
    assert row["id"] == f"i:{item_id}" and row["can_decide"] and row["stage_count"] == 0
    d = c.get(f"/api/me/approvals/i:{item_id}").json()
    assert d["stages"] == [] and d["history"] == [] and d["status"] == "pending"


def test_self_approval_switch_lets_the_requester_close_it_and_marks_the_audit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One account tests the whole flow with `HUB_APPROVALS_ALLOW_SELF=1`; the audit says it was self-decided."""
    c = make_client(tmp_path, monkeypatch, lambda req: httpx.Response(200, json={"status": "approved"}))
    item_id = store_of(c).push(staged([{"approvers": [{"user": ME}]}], by=ME))
    url = f"/api/me/inbox/i:{item_id}/decide"
    assert c.post(url, json={"decision": "approve"}, headers=HDR).status_code != 200  # locked by default
    monkeypatch.setenv("HUB_APPROVALS_ALLOW_SELF", "1")
    r = c.post(url, json={"decision": "approve"}, headers=HDR)
    assert r.json() == {"ok": True, "status": "approved"}
    audit = asyncio.run(c.app.state.admin.cfg.read())["audit"]  # type: ignore[attr-defined]
    assert any(e["detail"].endswith("auto-aprovação (HUB_APPROVALS_ALLOW_SELF)") for e in audit)
