"""Deadline of an approval request (`expires_at`, set by the app): past it, the leader's minute sweep marks the
request `expired`, tells the app (`{"decision": "expire"}`, retried while the app is down) and mails the
requester; nobody may decide it any more."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
import test_mail as tm
from admin_helper import make_hub
from fastapi.testclient import TestClient
from test_mail import MAIL, FakeGraph, use_graph

from hub.connections import broker as broker_mod
from hub.ops.outbox import item_from_notice
from hub.ux import approval_expiry as expiry
from hub.ux.inbox import approval_of, item_of, now_ms

TOKEN = "t" * 32
DAY = 86_400_000


class FakeApp:
    """The app's decision endpoint: answers `status_code` and records each call."""

    def __init__(self) -> None:
        self.calls: list[httpx.Request] = []
        self.status_code = 200

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.calls.append(req)
        return httpx.Response(self.status_code, json={"status": "expired"})


@pytest.fixture
def fake_app() -> FakeApp:
    return FakeApp()


@pytest.fixture
def hub(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fake_app: FakeApp) -> TestClient:
    monkeypatch.setenv("HUB_INTERNAL_TOKEN_SERVICEDESK", TOKEN)
    return make_hub(tmp_path, monkeypatch, fake_app)


def request_item(c: TestClient, expires_at: int, ext: str = "sd-1") -> int:
    ap = approval_of(ext) | {"expires_at": expires_at}
    it = item_of(
        "approval", "servicedesk", "Compra", by="req@fora.com", to_users=["admin@demo.local"], approval=ap
    )
    return int(c.app.state.inbox.push(it | {"source": f"servicedesk:evt-{ext}"}))  # type: ignore[attr-defined]


def sweep(c: TestClient, now: int | None = None) -> None:
    tm.run(expiry.sweep(c.app, now or now_ms()))  # type: ignore[arg-type]


def approval(c: TestClient, n: int) -> dict[str, Any]:
    return dict(c.app.state.inbox.items[n]["approval"])  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, None),
        (5_000, 5_000),  # already past: accepted, the next sweep expires it
        ("2026-01-01", False),
        (True, False),
        (0, False),
        (-1, False),
        (10**18, False),  # more than a year ahead
    ],
)
def test_deadline_of(raw: Any, expected: int | bool | None) -> None:
    assert expiry.deadline_of(raw, now=1_000) == expected


def test_the_deadline_comes_from_the_apps_request() -> None:
    at = now_ms() + DAY
    ev = {"kind": "approval_request", "event_id": "evt-1", "at": 1, "user": "req@fora.com"}
    meta = {"approval_id": "sd-1", "title": "Compra", "to_users": ["ana@fora.com"]}
    it = item_from_notice("servicedesk", ev | {"meta": meta | {"expires_at": at}}, [])
    assert it is not None and it["approval"]["expires_at"] == at
    assert item_from_notice("servicedesk", ev | {"meta": meta | {"expires_at": "amanhã"}}, []) is None
    plain = item_from_notice("servicedesk", ev | {"meta": meta}, [])
    assert plain is not None and "expires_at" not in plain["approval"]


def test_past_the_deadline_it_expires_tells_the_app_and_mails_the_requester(
    hub: TestClient, fake_app: FakeApp
) -> None:
    assert hub.post("/api/admin/connections", json={**MAIL, "bindings": []}).status_code < 300
    fg = FakeGraph()
    use_graph(hub, fg)
    n = request_item(hub, now_ms() - 1)
    sweep(hub)
    ap = approval(hub, n)
    assert ap["status"] == "expired" and ap["decided_at"] > 0 and not ap.get("notify")
    (call,) = fake_app.calls
    assert call.url.path == "/servicedesk/_hub/approvals/sd-1"
    assert json.loads(call.content)["decision"] == "expire"
    assert call.headers["x-hub-internal-token"] == TOKEN and "x-hub-user" in call.headers
    (sent,) = [m["message"] for _, m in fg.sent]
    assert sent["toRecipients"][0]["emailAddress"]["address"] == "req@fora.com"
    assert sent["subject"] == "Pedido expirado: Compra"
    assert [m["event"] for m in ap["mails"]] == ["expired"]
    sweep(hub)  # once only
    assert len(fake_app.calls) == 1 and len(fg.sent) == 1
    r = hub.post(f"/api/me/inbox/i:{n}/decide", json={"decision": "approve"})
    assert r.status_code == 409


def test_before_the_deadline_or_once_decided_nothing_happens(hub: TestClient, fake_app: FakeApp) -> None:
    later = request_item(hub, now_ms() + DAY, "sd-2")
    done = request_item(hub, now_ms() - 1, "sd-3")
    hub.app.state.inbox.items[done]["approval"]["status"] = "approved"  # type: ignore[attr-defined]
    sweep(hub)
    assert approval(hub, later)["status"] == "pending" and approval(hub, done)["status"] == "approved"
    assert fake_app.calls == []


def test_the_app_is_asked_again_while_down_but_not_when_it_does_not_know_expire(
    hub: TestClient, fake_app: FakeApp
) -> None:
    n = request_item(hub, now_ms() - 1)
    fake_app.status_code = 503
    sweep(hub)
    assert approval(hub, n)["notify"] is True
    sweep(hub)
    assert len(fake_app.calls) == 2
    fake_app.status_code = 422  # an app on an SDK without `expire`: it reads the status instead
    sweep(hub)
    assert not approval(hub, n).get("notify")
    sweep(hub)
    assert len(fake_app.calls) == 3


def test_the_app_stops_being_asked_a_day_after(hub: TestClient, fake_app: FakeApp) -> None:
    n = request_item(hub, now_ms() - 1)
    fake_app.status_code = 503
    sweep(hub)
    sweep(hub, now_ms() + DAY + 60_000)
    assert len(fake_app.calls) == 1 and not approval(hub, n).get("notify")


def test_the_app_reads_the_deadline_and_the_expiry(hub: TestClient) -> None:
    hub.post(
        "/api/admin/connections", json={**tm.S3, "bindings": [{"app": "servicedesk", "env": "producao"}]}
    )
    at = now_ms() - 1
    request_item(hub, at)
    s = hub.app.state  # type: ignore[attr-defined]
    b = TestClient(broker_mod.build_broker(s.conns, s.admin, b"k" * 32, inbox=s.inbox))
    assert b.get("/_hub/approvals/sd-1", headers=tm.token_of(hub, "servicedesk")).json()["expires_at"] == at
    sweep(hub)
    body = b.get("/_hub/approvals/sd-1", headers=tm.token_of(hub, "servicedesk")).json()
    assert body["status"] == "expired" and body["expires_at"] == at


def test_the_request_page_shows_the_deadline(hub: TestClient) -> None:
    n = request_item(hub, 1_798_000_000_000)  # 2026-12-23 04:26 UTC
    page = hub.get(f"/approvals/i:{n}").text
    assert "<dt>Prazo</dt><dd>23/12/2026 01:26</dd>" in page  # Brasília time, like the rest of the hub
    plain = request_item(hub, 0, "sd-9")
    assert "<dt>Prazo</dt>" not in hub.get(f"/approvals/i:{plain}").text
