"""Variables: description field, type labels that do not change with the language, and the internal (read-only)
variables shown in the list - injected by the platform or kept by the hub."""

from __future__ import annotations

import asyncio
import json
from html import unescape
from pathlib import Path

import pytest
from admin_helper import make_hub
from fastapi.testclient import TestClient

from hub.admin.config import KIND_LABEL
from hub.admin.env_internal import builtin_description, internal_rows


@pytest.fixture
def hub(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    return make_hub(tmp_path, monkeypatch)


def _create(c: TestClient, **extra: object) -> int:
    body = {"name": "RELATORIO_TITULO", "value": "Mensal", "kind": "publica", "bindings": []} | extra
    return int(c.post("/api/admin/env", json=body).status_code)


def _var(c: TestClient, name: str) -> dict[str, object]:
    return dict(next(v for v in c.get("/api/admin/env").json() if v["name"] == name))


def _items(html: str) -> dict[str, dict[str, object]]:
    """`data-item` of each table row, by variable name."""
    out: dict[str, dict[str, object]] = {}
    for chunk in html.split('data-item="')[1:]:
        item = json.loads(unescape(chunk.split('"', 1)[0]))
        out[item["name"]] = item
    return out


# ---- description ------------------------------------------------------------------------------------------
def test_description_is_saved_and_listed(hub: TestClient) -> None:
    assert _create(hub, description="  Título do relatório mensal.  ") == 201
    assert _var(hub, "RELATORIO_TITULO")["description"] == "Título do relatório mensal."


def test_description_is_optional_and_empty_is_not_stored(hub: TestClient) -> None:
    assert _create(hub) == 201
    assert _var(hub, "RELATORIO_TITULO").get("description", "") == ""


def test_description_over_500_chars_is_refused_with_the_limit(hub: TestClient) -> None:
    r = hub.post("/api/admin/env", json={"name": "X_LONGA", "value": "1", "description": "a" * 501})
    assert r.status_code in (400, 422)
    assert "500" in r.text


def test_description_exactly_500_chars_is_accepted(hub: TestClient) -> None:
    assert _create(hub, description="a" * 500) == 201


def test_description_with_a_null_char_is_refused(hub: TestClient) -> None:
    assert _create(hub, description="a\0b") in (400, 422)


def test_update_changes_only_the_description(hub: TestClient) -> None:
    assert _create(hub, description="antes") == 201
    body = {"value": "", "kind": "publica", "bindings": [], "description": "depois"}
    assert hub.put("/api/admin/env/RELATORIO_TITULO", json=body).status_code == 200
    v = _var(hub, "RELATORIO_TITULO")
    assert v["description"] == "depois" and v["value"] == "Mensal"


def test_update_without_description_clears_it(hub: TestClient) -> None:
    assert _create(hub, description="antes") == 201
    body = {"value": "", "kind": "publica", "bindings": []}
    assert hub.put("/api/admin/env/RELATORIO_TITULO", json=body).status_code == 200
    assert _var(hub, "RELATORIO_TITULO").get("description", "") == ""


def test_description_goes_to_the_page_row(hub: TestClient) -> None:
    assert _create(hub, description="Título do relatório mensal.") == 201
    html = hub.get("/admin/env").text
    assert _items(html)["RELATORIO_TITULO"]["description"] == "Título do relatório mensal."


# ---- type labels --------------------------------------------------------------------------------------------
def test_type_labels_are_the_same_in_every_language() -> None:
    assert KIND_LABEL == {"publica": "Public", "secreta": "Secret", "connection_string": "Connection string"}


@pytest.mark.parametrize("lang", ["pt-BR", "en"])
def test_page_shows_public_and_secret_in_any_language(hub: TestClient, lang: str) -> None:
    html = hub.get("/admin/env", headers={"accept-language": lang}).text
    assert ">Public<" in html and ">Secret<" in html
    assert ">Secreta<" not in html and ">Pública<" not in html


# ---- internal variables --------------------------------------------------------------------------------------
def test_platform_injected_variables_cover_every_app_and_environment() -> None:
    rows = {r["name"]: r for r in internal_rows(["inventory", "collector"])}
    assert set(rows) == {"HUB_APP_ID", "PORT"}
    assert rows["PORT"]["value"] == "8080" and rows["PORT"]["kind"] == "publica"
    assert len(rows["HUB_APP_ID"]["bindings"]) == 4  # 2 apps x producao/staging
    assert all(r["platform"] for r in rows.values())


def test_internal_variables_are_listed_read_only_on_the_page(hub: TestClient) -> None:
    items = _items(hub.get("/admin/env").text)
    assert items["PORT"]["internal"] is True and items["PORT"]["value"] == "8080"
    assert items["HUB_APP_ID"]["internal"] is True
    assert items["LOG_LEVEL"]["internal"] is False


def test_hub_kept_variable_is_internal_with_its_value_hidden(hub: TestClient) -> None:
    cfg = hub.app.state.admin.cfg  # type: ignore[attr-defined]
    asyncio.run(cfg.ensure_internal_tokens("plataforma", lambda _app: None))
    items = _items(hub.get("/admin/env").text)
    token = next(v for n, v in items.items() if n.startswith("HUB_INTERNAL_TOKEN"))
    assert token["internal"] is True and token["value"] == ""
    assert token["description"]  # built-in text


def test_reserved_names_still_cannot_be_created(hub: TestClient) -> None:
    assert hub.post("/api/admin/env", json={"name": "PORT", "value": "9000"}).status_code == 400


@pytest.mark.parametrize(
    "name",
    ["HUB_APP_ID", "PORT", "HUB_STORAGE_URL", "HUB_INTERNAL_TOKEN_INVENTORY", "DATABASE_URL_INVENTORY",
     "DATABASE_URL_INVENTORY_STAGING", "HUB_CONNECTIONS_INVENTORY", "HUB_STORAGE_TOKEN_INVENTORY"],
)  # fmt: skip
def test_builtin_description_exists_in_both_languages(name: str) -> None:
    pt, en = builtin_description(name, "pt-BR"), builtin_description(name, "en")
    assert pt and en and pt != en


def test_unknown_hub_kept_variable_gets_a_generic_description() -> None:
    assert builtin_description("ERP_TOKEN_INVENTORY", "pt-BR") == builtin_description(
        "OUTRA_INVENTORY", "pt-BR"
    )


# ---- name length: one limit (80) for the screen and the public API ---------------------------------------------
def test_name_up_to_80_chars_is_accepted(hub: TestClient) -> None:
    assert hub.post("/api/admin/env", json={"name": "A" * 80, "value": "1"}).status_code == 201


def test_name_over_80_chars_is_refused_with_the_limit(hub: TestClient) -> None:
    r = hub.post("/api/admin/env", json={"name": "A" * 81, "value": "1"})
    assert r.status_code == 400 and "80" in r.text


def test_name_in_the_container_over_80_chars_is_refused(hub: TestClient) -> None:
    r = hub.post("/api/admin/env", json={"name": "CURTA", "value": "1", "inject_as": "B" * 81})
    assert r.status_code == 400 and "80" in r.text
