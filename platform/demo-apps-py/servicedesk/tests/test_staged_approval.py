"""Two-stage approval with an attachment ("Pedir aprovação em 2 etapas" on an open ticket): the ticket summary is
uploaded to the hub (broker), then the request is published in the same transaction as the status change; the
hub calls back once with the final result and its history. The approvals item of the sidebar opens the app's own page, filled by the hub."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from hub_sdk.identity import Identity
from hub_sdk.storage import StorageError

from servicedesk import views
from servicedesk.approvals import attachment_text
from servicedesk.routes import staged

from .conftest import HUB, Running, wait_ready
from .test_app import SECTIONS, open_ticket

LEITOR = Identity("leitor@demo.local", name="Leitor").encode()  # final approver: no approve permission needed
TICKET = {"id": 7, "protocol": "SD-2026-0000007", "title": "Notebook novo", "requester": "Ana",
          "category": "Tecnologia", "priority": "Alta", "status": "Aberto", "sla_due": datetime(2030, 1, 1, tzinfo=UTC), "version": 1}  # fmt: skip


class FakeHubAttachments:
    """The broker's attachment upload: records what the app sends; ``fail`` answers like the hub would."""

    def __init__(self, fail: StorageError | None = None) -> None:
        self.sent: list[tuple[str, bytes, str]] = []
        self.fail = fail

    async def __call__(self, name: str, content: bytes, content_type: str = "") -> str:
        if self.fail is not None:
            raise self.fail
        self.sent.append((name, content, content_type))
        return "att_" + "a" * 32


def test_attachment_text_summarizes_the_ticket() -> None:
    text = attachment_text(TICKET, "Ana").decode()
    assert "SD-2026-0000007" in text and "Notebook novo" in text and "Tecnologia" in text and "Ana" in text


def test_open_tickets_offer_the_two_stage_request_only() -> None:
    action = 'action="/apps/servicedesk/requests/7/approval"'
    assert action in views.row_html(TICKET, "/apps/servicedesk")
    assert "Pedir aprovação em 2 etapas" in views.row_html(TICKET, "/apps/servicedesk")
    assert action not in views.row_html({**TICKET, "status": "Aguardando"}, "/apps/servicedesk")


async def test_the_apps_own_approvals_page_is_filled_by_the_hub(running: Running) -> None:
    for sec in SECTIONS:
        page = (await running.client.get(f"/servicedesk/{sec}")).text
        assert 'href="/apps/servicedesk/approvals"' in page and "app3-nav-count" not in page, sec
    page = (await running.client.get("/servicedesk/approvals")).text
    assert "<div data-hub-approvals></div>" in page and "APR-2026" not in page  # no made-up request


async def test_without_db_or_bad_id(running: Running) -> None:
    c = running.client
    assert (await c.post("/servicedesk/requests/abc/approval")).status_code == 404
    assert (await c.post("/servicedesk/requests/5/approval")).status_code == 503


async def _events(c: httpx.AsyncClient, kind: str) -> list[dict[str, Any]]:
    await asyncio.sleep(0.1)
    out = (await c.get("/servicedesk/_hub/outbox?limit=500", headers=HUB)).json()
    return [e for e in out["events"] if e["kind"] == kind]


async def _new_ticket_id(c: httpx.AsyncClient, title: str) -> int:
    assert (await open_ticket(c, title=title)).status_code == 201
    page = (await c.get("/servicedesk/api/v1/tickets?limit=1")).json()
    return int(page["items"][0]["id"])


@pytest.mark.db
async def test_two_stage_request_with_attachment_and_final_decision(
    db_url: str, running: Running, monkeypatch: pytest.MonkeyPatch
) -> None:
    c = running.client
    await wait_ready(c)
    hub = FakeHubAttachments()
    monkeypatch.setattr(staged, "upload_attachment", hub)
    tid = await _new_ticket_id(c, "Notebook para o time")
    r = await c.post(f"/servicedesk/requests/{tid}/approval")
    assert r.status_code == 200 and "Aguardando" in r.text and "2 etapas" in r.text
    name, body, ctype = hub.sent[0]
    assert name.startswith("Chamado SD-") and name.endswith(".txt") and b"Notebook para o time" in body
    assert ctype.startswith("text/plain")
    req = next(e for e in await _events(c, "approval_request") if e["target"] == f"sd-{tid}")
    assert req["meta"]["attachments"] == ["att_" + "a" * 32]
    assert [s["approvers"] for s in req["meta"]["stages"]] == [[{"role": "Administrador"}],
                                                               [{"user": "leitor@demo.local"}]]  # fmt: skip
    assert (await c.post(f"/servicedesk/requests/{tid}/approval")).status_code == 409  # only once
    history = [{"stage": 0, "email": "chefe@demo.local", "decision": "approve"},
               {"stage": 1, "email": "leitor@demo.local", "decision": "approve"}]  # fmt: skip
    done = await c.post(f"/servicedesk/_hub/approvals/sd-{tid}", json={"decision": "approve", "history": history},
                        headers={**HUB, "x-hub-user": LEITOR})  # fmt: skip
    assert done.status_code == 200 and done.json() == {"status": "approved"}
    got = (await c.get(f"/servicedesk/api/v1/tickets/{tid}")).json()
    assert got["status"] == "Em atendimento"
    # reopened later: one approval per ticket
    await c.post(f"/servicedesk/requests/{tid}", data={"status": "Aberto", "version": str(got["version"])})
    again = await c.post(f"/servicedesk/requests/{tid}/approval")
    assert again.status_code == 409 and "já teve um pedido" in again.text


@pytest.mark.db
async def test_upload_failure_changes_nothing(
    db_url: str, running: Running, monkeypatch: pytest.MonkeyPatch
) -> None:
    c = running.client
    await wait_ready(c)
    monkeypatch.setattr(staged, "upload_attachment", FakeHubAttachments(StorageError(503, "sem broker")))
    tid = await _new_ticket_id(c, "Cadeira nova")
    r = await c.post(f"/servicedesk/requests/{tid}/approval")
    assert r.status_code == 503 and "sem broker" in r.text
    assert (await c.get(f"/servicedesk/api/v1/tickets/{tid}")).json()["status"] == "Aberto"
    assert not [e for e in await _events(c, "approval_request") if e["target"] == f"sd-{tid}"]
    assert (await c.post("/servicedesk/requests/999999999/approval")).status_code == 404
