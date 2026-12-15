"""Inbox flood limit: items per app and per (app, recipient) in a sliding minute; the excess is discarded with a WARN
and still confirmed to the app (it is not redelivered)."""

from typing import Any

import pytest
import test_f5a as f5a
from fastapi.testclient import TestClient

from hub.ops.outbox_rate import InboxRate

hub, remote = f5a.hub, f5a.remote


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_per_app_limit_and_window_slides() -> None:
    clock = FakeClock()
    rate = InboxRate(per_app=2, per_recipient=10, clock=clock)
    assert rate.allow("inv", ["a@x"]) is None
    assert rate.allow("inv", ["b@x"]) is None
    assert "por app" in (rate.allow("inv", ["c@x"]) or "")
    assert rate.allow("other", ["a@x"]) is None  # other app: own budget
    clock.now += 61
    assert rate.allow("inv", ["c@x"]) is None


def test_per_recipient_limit_counts_only_allowed_items() -> None:
    rate = InboxRate(per_app=100, per_recipient=2, clock=FakeClock())
    assert rate.allow("inv", ["Ana@x", "@Suporte"]) is None
    assert rate.allow("inv", ["ana@x"]) is None
    assert "ana@x" in (rate.allow("inv", ["ana@x"]) or "")  # case-insensitive recipient
    assert rate.allow("inv", ["@Suporte"]) is None  # the refused item above did not count for the role
    assert "@suporte" in (rate.allow("inv", ["@Suporte"]) or "")


def test_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HUB_INBOX_APP_RATE", "7")
    monkeypatch.setenv("HUB_INBOX_RCPT_RATE", "x")
    r = InboxRate.from_env()
    assert (r.per_app, r.per_recipient) == (7, 30)


def _notice(i: int, to: str) -> dict[str, Any]:
    return {
        "id": i,
        "event_id": f"n{i}",
        "kind": "notification",
        "meta": {"title": f"T{i}", "to_users": [to]},
    }


def test_outbox_discards_the_flood_with_warn_and_acks_it(hub: TestClient, remote: f5a.Remote) -> None:
    ob = hub.app.state.ops_outbox  # type: ignore[attr-defined]
    ob.rate = InboxRate(per_app=3, per_recipient=2)
    remote.events = [
        _notice(1, "ana@x"),
        _notice(2, "ana@x"),
        _notice(3, "ana@x"),
        _notice(4, "bia@x"),
        _notice(5, "caio@x"),
    ]
    f5a.call(hub, ob.pull_app, "inventory", "http://upstream", f5a.TOKEN, 0)
    titles = sorted(i["title"] for i in hub.app.state.inbox.items.values())  # type: ignore[attr-defined]
    assert titles == ["T1", "T2", "T4"]  # T3: 3rd for ana; T5: 4th for the app
    assert remote.acks == [["n1", "n2", "n3", "n4", "n5"]]
    warns = [ln["message"] for ln in hub.app.state.admin.logs.recent() if "[inbox] limite" in ln["message"]]  # type: ignore[attr-defined]
    assert len(warns) == 2
