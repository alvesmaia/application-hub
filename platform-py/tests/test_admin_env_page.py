"""Administration › Variables page: spreadsheet-style column filters, the application counter, the description
column and the side panel (no actions column, no separate search box)."""

from __future__ import annotations

import json
from html import unescape
from pathlib import Path

import pytest
from admin_helper import make_hub
from fastapi.testclient import TestClient

from hub.ux.texts import tr

SECRET = "sk_live_filtro-secreto-987654"


@pytest.fixture
def hub(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    c = make_hub(tmp_path, monkeypatch)
    for name, kind, value, apps in (
        ("SO_INVENTORY", "publica", "1", ["inventory"]),
        ("SO_COLLECTOR", "publica", "1", ["collector"]),
        ("SEM_VINCULO", "publica", "1", []),
        ("SEGREDO_INVENTORY", "secreta", SECRET, ["inventory"]),
    ):
        binds = [{"app": a, "env": "producao"} for a in apps]
        body = {"name": name, "value": value, "kind": kind, "bindings": binds}
        assert c.post("/api/admin/env", json=body).status_code == 201
    return c


def shown(html: str, name: str) -> bool:
    return f">{name}</code>" in html


def test_per_application_section_is_gone(hub: TestClient) -> None:
    html = hub.get("/admin/env").text
    assert "Por aplicação" not in html and "data-env-app=" not in html and "ops-cards" not in html
    assert "data-ops-provision" not in html and "data-multi=" not in html


def _row(html: str, name: str) -> str:
    return html.split(f">{name}</code>", 1)[1].split("</tr>", 1)[0]


def _head(html: str) -> str:
    return html.split("<thead>", 1)[1].split("</thead>", 1)[0]


def test_columns_in_order_with_filters_on_name_type_and_application(hub: TestClient) -> None:
    head = _head(hub.get("/admin/env").text)
    labels = [h.split(">", 1)[1].split("<", 1)[0] for h in head.split("<th")[1:]]
    assert labels == ["Variável", "Tipo", "Aplicação", "Valor", "Descrição"]
    assert 'data-hub-col="name"' in head and 'data-hub-col="kind"' in head and 'data-hub-col="app"' in head
    assert head.count("data-hub-col=") == 3  # value and description are not filters


def test_type_filter_lists_every_type_in_a_fixed_order(hub: TestClient) -> None:
    head = _head(hub.get("/admin/env").text)
    raw = head.split("data-hub-col-options='", 1)[1].split("'", 1)[0]
    assert [v for v, _ in json.loads(unescape(raw))] == [
        "publica",
        "secreta",
        "connection_string",
        "internal",
    ]


def test_table_is_paged_by_25_and_filtered_in_the_columns(hub: TestClient) -> None:
    html = hub.get("/admin/env").text
    table = html.split('id="env-table"', 1)[1].split(">", 1)[0]
    assert "data-hub-colfilter" in table and 'data-hub-page-size="25"' in table
    assert 'data-hub-page-sizes="10,25,50,100"' in table


def test_no_search_box_no_app_form_and_no_actions_column(hub: TestClient) -> None:
    html = hub.get("/admin/env").text
    assert "data-table-search" not in html and "env-app-filter" not in html
    assert "data-row-menu" not in html.split("<tbody>", 1)[1]


def test_application_cell_counts_the_apps_and_carries_them_for_the_filter(hub: TestClient) -> None:
    html = hub.get("/admin/env").text
    row = _row(html, "SO_INVENTORY")
    assert 'data-hub-values="inventory"' in row and "1 aplicação" in row
    assert "Nenhuma aplicação" in _row(html, "SEM_VINCULO")


def test_rows_open_the_side_panel(hub: TestClient) -> None:
    html = hub.get("/admin/env").text
    assert "data-env-drawer" in html and "data-env-backdrop" in html
    row_open = html.split(">SO_INVENTORY</code>", 1)[0].rsplit("<tr", 1)[1]
    assert "data-env-row" in row_open and 'tabindex="0"' in row_open


def test_description_column_shows_the_text_or_a_dash(hub: TestClient) -> None:
    body = {"name": "COM_DESC", "value": "1", "description": "Para que serve."}
    assert hub.post("/api/admin/env", json=body).status_code == 201
    html = hub.get("/admin/env").text
    assert "Para que serve." in _row(html, "COM_DESC")
    assert 'class="env-desc-cell empty"' in _row(html, "SO_COLLECTOR")


def test_variable_cell_shows_the_name_in_the_app(hub: TestClient) -> None:
    body = {"name": "COM_DESTINO", "value": "1", "kind": "publica", "inject_as": "HUB_DESTINO",
            "bindings": [{"app": "inventory", "env": "producao"}]}  # fmt: skip
    assert hub.post("/api/admin/env", json=body).status_code == 201
    cell = _row(hub.get("/admin/env").text, "COM_DESTINO").split("</td>", 1)[0]
    assert '<code class="env-inject">HUB_DESTINO</code>' in cell and "→" not in cell


def test_new_texts_are_translated(hub: TestClient) -> None:
    en = hub.get("/admin/env", headers={"accept-language": "en"}).text
    assert "No application" in en and "1 application" in en and "Nenhuma aplicação" not in en
    assert tr("{} aplicações", "en") == "{} applications"
    assert tr("Nenhuma variável cadastrada.", "en") == "No variables yet."


def test_secret_value_never_rendered(hub: TestClient) -> None:
    assert SECRET not in hub.get("/admin/env").text


def test_page_is_called_app_settings_in_every_language(hub: TestClient) -> None:
    for lang in ("pt-BR", "en"):
        html = hub.get("/admin/env", headers={"accept-language": lang}).text
        assert '<h1 class="page-title">App settings' in html and "<title>App settings" in html
        assert "Variáveis de ambiente" not in html and "Environment variables" not in html
        rail = html.split('href="/admin/env"', 1)[1].split("</a>", 1)[0]
        assert 'aria-label="App settings"' in rail and "Configuração das apps" not in html


def test_value_cell_shows_the_full_shown_value_on_hover_never_the_secret(hub: TestClient) -> None:
    html = hub.get("/admin/env").text
    assert 'class="env-value env-value-trunc" title="1">1</code>' in html
    assert SECRET not in html
