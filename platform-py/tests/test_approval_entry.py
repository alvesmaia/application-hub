"""Ways into a request: the stable link by the app's own id (`/approvals/app/{app}/{id}`), which the e-mails carry,
and the pending e-mail styled by the app (its template, the hub's link). The platform menu has no "Aprovações": the
apps link to it (`approvals_nav`) and the Inbox lists the requests."""

from __future__ import annotations

from typing import Any, cast

from admin_helper import add_user
from fastapi.testclient import TestClient
from test_approval_pages import hub, inbox_of, sent_to, staged, two_stages, with_mail  # noqa: F401

from hub.ops.outbox import Outbox
from hub.ux import approval_mail


def test_platform_menu_has_no_approvals_item(hub: TestClient) -> None:  # noqa: F811
    two_stages(hub)
    assert 'href="/approvals"' not in hub.get("/").text


def test_stable_link_by_the_apps_own_id(hub: TestClient) -> None:  # noqa: F811
    item = two_stages(hub, "Compra")  # the app's id: ap-Compra
    r = hub.get("/approvals/app/servicedesk/ap-Compra", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == f"/approvals/i:{item}"
    assert hub.get("/approvals/app/inventory/ap-Compra", follow_redirects=False).status_code == 404
    assert hub.get("/approvals/app/servicedesk/nada", follow_redirects=False).status_code == 404
    other = add_user(hub, "leitor", ["User"])  # not a participant: same 404 as the page (does not reveal it)
    assert other.get("/approvals/app/servicedesk/ap-Compra", follow_redirects=False).status_code == 404


def _ingest(c: TestClient, meta: dict[str, Any], eid: str = "evt-m") -> None:
    ev = {"event_id": eid, "kind": "approval_request", "user": "req@fora.com", "meta": meta}
    Outbox(c.app, cast(Any, None), cast(Any, None), cast(Any, None))._notice("servicedesk", ev)  # type: ignore[arg-type]


async def _sent(c: TestClient) -> None:
    for task in list(approval_mail.TASKS):
        await task


STAGES = [{"approvers": [{"user": "ana@fora.com"}]}, {"approvers": [{"user": "bia@fora.com"}]}]


async def test_the_app_styles_the_pending_email_and_the_hub_keeps_the_link(hub: TestClient) -> None:  # noqa: F811
    fg = with_mail(hub)
    html = (
        '<div style="border-top:4px solid #c00"><h1>Compras</h1><p>{{title}} · etapa {{stage}} de {{stage_count}}'
        ' · {{requester}} · {{app}}</p><a href="{{link}}">Decidir</a></div>'
    )
    mail = {"subject": "Compras: {{title}} aguarda você", "html": html}
    _ingest(hub, {"approval_id": "c-1", "title": "Notebook <i>", "stages": STAGES, "mail": mail})
    await _sent(hub)
    assert sent_to(fg) == [("ana@fora.com", "Compras: Notebook <i> aguarda você")]
    body = fg.sent[0][1]["message"]["body"]["content"]
    assert "<h1>Compras</h1>" in body and 'href="https://hub.corp.com/approvals/app/servicedesk/c-1"' in body
    assert "Notebook &lt;i&gt; · etapa 1 de 2 · req@fora.com · App Servicedesk" in body  # values escaped


async def test_a_template_without_the_link_gets_the_hubs_button(hub: TestClient) -> None:  # noqa: F811
    fg = with_mail(hub)
    mail = {"subject": "", "html": "<p>Pedido da área de compras</p>"}
    _ingest(hub, {"approval_id": "c-2", "title": "Monitor", "stages": STAGES, "mail": mail})
    await _sent(hub)
    assert sent_to(fg) == [("ana@fora.com", "Aprovação pendente: Monitor")]  # empty subject: the hub's
    body = fg.sent[0][1]["message"]["body"]["content"]
    assert (
        "<p>Pedido da área de compras</p>" in body
        and "https://hub.corp.com/approvals/app/servicedesk/c-2" in body
    )


async def test_an_invalid_template_falls_back_to_the_hubs_email(hub: TestClient) -> None:  # noqa: F811
    fg = with_mail(hub)
    mail = {"subject": "x", "html": "<p>" + "a" * 200_001 + "</p>"}
    _ingest(hub, {"approval_id": "c-3", "title": "Cadeira", "stages": STAGES, "mail": mail})
    await _sent(hub)
    assert sent_to(fg) == [("ana@fora.com", "Aprovação pendente: Cadeira")]  # the request is kept


def test_the_final_outcome_email_stays_the_hubs(hub: TestClient) -> None:  # noqa: F811
    it = inbox_of(hub).items[staged(hub, [{"approvers": [{"user": "admin@demo.local"}]}], "Mesa")]
    it["approval"]["mail"] = {"subject": "Marca {{title}}", "html": "<p>marca</p>{{link}}"}
    subject, html = approval_mail.message("approved", it, 1, "https://h", "App", "pt-BR")
    assert subject == "Pedido aprovado: Mesa" and "marca" not in html
