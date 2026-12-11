"""Staged approvals: `approvals.stage()`, `approval_request(stages=...)` and the decision's `history`."""

from __future__ import annotations

from typing import Any

import pytest
from test_wave9 import TOKEN, client, ident, make_app

from hub_sdk import approvals as ap
from hub_sdk import internal, outbox


def test_stage_helper_builds_the_wire_shape() -> None:
    assert ap.stage(users=["Ana@x"]) == {"approvers": [{"user": "Ana@x"}], "rule": "any"}
    both = ap.stage(users=["a@x"], roles=["Gestor"], rule="all")
    assert both == {"approvers": [{"user": "a@x"}, {"role": "Gestor"}], "rule": "all"}
    assert ap.stage(roles=["Diretoria"], rule=2)["rule"] == {"min": 2}
    with pytest.raises(ValueError, match="no approvers"):
        ap.stage()
    with pytest.raises(ValueError, match="rule"):
        ap.stage(users=["a@x"], rule="most")


def test_approval_request_serializes_stages_into_meta() -> None:
    stages = [ap.stage(users=["a@x"]), ap.stage(roles=["Diretoria"], rule="all")]
    e = outbox.approval_request("ana@x", "ct-1", "Compra", stages=stages)
    assert e.meta is not None and e.meta["stages"] == stages and e.meta["approval_id"] == "ct-1"
    legacy = outbox.approval_request("ana@x", "ct-2", "Compra", to_roles=["Gestor"])
    assert legacy.meta is not None and "stages" not in legacy.meta


async def test_staged_decision_carries_history_and_skips_the_permission_check() -> None:
    app = make_app()
    history: list[dict[str, Any]] = [
        {"stage": 0, "email": "bia@x", "name": "Bia", "decision": "approve", "comment": "", "at": 1},
        {"stage": 1, "email": "ana@x", "name": "Ana", "decision": "approve", "comment": "ok", "at": 2},
    ]
    async with client(app) as c:
        r = await c.post(
            "/demo/_hub/approvals/p-1",
            json={"decision": "approve", "event_id": "evt-1", "decided_at": 2, "history": history},
            headers={
                internal.TOKEN_HEADER: TOKEN,
                "x-hub-user": ident(()),
            },  # approver without the permission
        )
        assert r.status_code == 200 and r.json()["status"] == "approved"
        assert app.state.seen["last"].history == tuple(history)
        legacy = await c.post(
            "/demo/_hub/approvals/p-1",
            json={"decision": "approve", "history": "x"},
            headers={internal.TOKEN_HEADER: TOKEN, "x-hub-user": ident(("aprovar_solicitacoes",))},
        )
        assert legacy.status_code == 200 and app.state.seen["last"].history == ()


def test_approval_url_is_the_hubs_stable_link_by_the_apps_id(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HUB_APP_ID", "compras")
    monkeypatch.delenv("HUB_PUBLIC_URL", raising=False)
    assert ap.approval_url("ct-1") == "/approvals/app/compras/ct-1"
    assert (
        ap.approval_url("ct-1", base="https://hub.corp.com/")
        == "https://hub.corp.com/approvals/app/compras/ct-1"
    )
    monkeypatch.setenv("HUB_PUBLIC_URL", "https://hub.x")
    assert ap.approval_url("ct-1", app_id="rh") == "https://hub.x/approvals/app/rh/ct-1"
    with pytest.raises(ValueError, match="invalid approval id"):
        ap.approval_url("a/b")


def test_approval_request_carries_the_apps_email_template() -> None:
    e = outbox.approval_request(
        "ana@x", "ct-3", "Compra", mail_subject="{{title}}", mail_html="<p>{{link}}</p>"
    )
    assert e.meta is not None and e.meta["mail"] == {"subject": "{{title}}", "html": "<p>{{link}}</p>"}
    plain = outbox.approval_request("ana@x", "ct-4", "Compra")
    assert plain.meta is not None and "mail" not in plain.meta
    with pytest.raises(ValueError, match="mail_html"):
        outbox.approval_request("ana@x", "ct-5", "Compra", mail_html="x" * 200_001)
