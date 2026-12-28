"""The side panel every Inbox/Approvals row opens, and the list an app embeds in its own approvals page
(`data-hub-approvals`, filled by the shell from `/approvals/app/{app}/`)."""

from __future__ import annotations

from pathlib import Path

import pytest
from admin_helper import add_user, make_hub
from fastapi.testclient import TestClient
from test_approval_modal import ME, request_item
from test_approval_pages import inbox_of, staged

from hub.ux.inbox import item_of


@pytest.fixture
def hub(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    return make_hub(tmp_path, monkeypatch)


def _main(html: str) -> str:
    return html.split('<main id="app-root"', 1)[1].split("</main>", 1)[0]


def test_the_rows_carry_no_decision_and_open_the_panel(hub: TestClient) -> None:
    n = request_item(hub)
    inbox, approvals = _main(hub.get("/inbox").text), _main(hub.get("/approvals").text)
    assert f'data-panel="/inbox/i:{n}/panel"' in inbox
    assert f'data-panel="/approvals/i:{n}/panel"' in approvals
    for page in (inbox, approvals):
        assert "data-decide=" not in page and "Pendente" in page and "Para o novo analista" in page
        assert f'href="/approvals/i:{n}"' in page  # without JavaScript the title still opens the request
    assert 'data-read=""' in inbox and 'data-archive="1"' in inbox and "data-archive" not in approvals


def test_the_panel_of_a_pending_request_decides(hub: TestClient) -> None:
    n = request_item(hub)
    for url in (f"/inbox/i:{n}/panel", f"/approvals/i:{n}/panel"):
        r = hub.get(url)
        assert r.status_code == 200 and "<html" not in r.text and 'role="dialog"' in r.text
        for bit in (
            "Comprar monitor",
            "Para o novo analista",
            "req@fora.com",
            "Pendente",
            'data-decide="reject"',
        ):
            assert bit in r.text, bit
        assert f'data-decide-url="/api/me/inbox/i:{n}/decide"' in r.text


@pytest.mark.parametrize("status", ["approved", "rejected", "expired"])
def test_the_panel_of_a_closed_request_only_shows_it(hub: TestClient, status: str) -> None:
    n = request_item(hub, status=status, decided_by="ana@fora.com", comment="visto")
    html = hub.get(f"/approvals/i:{n}/panel").text
    assert "data-decide=" not in html and "ana@fora.com" in html and "visto" in html


def test_the_panel_shows_files_and_stages_and_the_row_counts_the_files(hub: TestClient) -> None:
    n = staged(hub, [{"approvers": [{"user": ME}]}, {"approvers": [{"user": "bia@fora.com"}]}], "Licença")
    files = [{"id": "f1", "name": "Proposta.pdf", "size": 2048, "content_type": "application/pdf"}]
    inbox_of(hub).items[n]["approval"]["attachments"] = files
    html = hub.get(f"/inbox/i:{n}/panel").text
    assert f'href="/approvals/i:{n}/attachments/f1"' in html and "Proposta.pdf" in html and "2 KB" in html
    assert "bia@fora.com" in html and html.count("data-stage-state=") == 2
    for page in ("/inbox", "/approvals"):
        assert 'data-files="1"' in _main(hub.get(page).text), page


def test_a_notification_opens_a_panel_with_the_link(hub: TestClient) -> None:
    it = item_of("notification", "servicedesk", "Chamado recusado", body="Cadeira", link="/apps/servicedesk/x",
                 source="s:1", to_users=[ME])  # fmt: skip
    html = hub.get(f"/inbox/i:{inbox_of(hub).push(it)}/panel").text
    assert "Cadeira" in html and 'href="/apps/servicedesk/x"' in html
    assert "status-pill" not in html and "data-decide=" not in html


def test_an_access_request_is_decided_and_revoked_in_the_panel(hub: TestClient) -> None:
    it = item_of("access", "servicedesk", "Ana pede acesso", source="a:1", by="ana@x.com", by_id="u-ana",
                 to_perm="gerenciar_usuarios")  # fmt: skip
    from hub.ux.inbox import approval_of

    n = inbox_of(hub).push(it | {"approval": approval_of("req-1")})
    assert 'data-decide="approve"' in hub.get(f"/inbox/i:{n}/panel").text
    assert hub.post(f"/api/me/inbox/i:{n}/decide", json={"decision": "approve"}).status_code == 200
    assert 'data-revoke=""' in hub.get(f"/inbox/i:{n}/panel").text
    inbox_of(hub).items[n]["approval"]["status"] = "revoked"
    assert "Revogado" in hub.get(f"/inbox/i:{n}/panel").text


def test_panels_only_for_whom_the_item_reaches(hub: TestClient) -> None:
    n = request_item(hub)
    other = add_user(hub, "leitor", ["User"])
    for url in (f"/inbox/i:{n}/panel", f"/approvals/i:{n}/panel", "/approvals/app/servicedesk/sd-1/panel"):
        assert other.get(url).status_code == 404, url
    assert hub.get("/inbox/i:99/panel").status_code == 404 and hub.get("/inbox/x/panel").status_code == 404
    assert _app_rows(other.get("/approvals/app/servicedesk/").text) == 0


def _app_rows(html: str) -> int:
    return html.count('class="hub-inbox-item')


def test_the_list_an_app_embeds_has_only_its_requests_and_urls(hub: TestClient) -> None:
    request_item(hub)
    r = hub.get("/approvals/app/servicedesk/")
    assert r.status_code == 200 and "<html" not in r.text and _app_rows(r.text) == 1
    assert (
        'data-panel="/approvals/app/servicedesk/sd-1/panel"' in r.text
    )  # the page's CSP reaches only this prefix
    assert "App Servicedesk" not in r.text  # inside the app, its own name on every row says nothing
    assert _app_rows(hub.get("/approvals/app/inventory/").text) == 0
    assert _app_rows(hub.get("/approvals/app/servicedesk/?filter=decided").text) == 0
    assert '<option value="decided" selected' in hub.get("/approvals/app/servicedesk/?filter=decided").text


def test_a_staging_page_lists_nothing(hub: TestClient) -> None:
    request_item(hub)
    html = hub.get("/approvals/app/servicedesk/?env=staging").text
    assert (
        _app_rows(html) == 0 and "staging" in html
    )  # requests come from production only: never decided there


def test_the_app_panel_decides_through_the_apps_prefix(hub: TestClient) -> None:
    request_item(hub)
    html = hub.get("/approvals/app/servicedesk/sd-1/panel").text
    assert 'data-decide-url="/approvals/app/servicedesk/sd-1/decide"' in html
