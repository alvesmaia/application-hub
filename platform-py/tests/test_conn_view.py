"""Rows and side panel of the Connections page (`conn_view`): pure functions."""

from typing import Any

from hub.connections.conn_model import blank
from hub.connections.conn_view import connection_row, lost_storage, managed_names
from hub.ux.texts import t

APPS = {"inventory": {"short": "Ativos"}, "collector": {"short": "Coletor"}}
STORAGE = [
    {
        "app": "inventory",
        "env": "producao",
        "bucket": "app-inventory",
        "user": "u",
        "connection": "app-inventory",
    }
    | {"created_at": 5}
]


def row(lang: str = "pt-BR", managed: str = "", **fields: object) -> dict[str, Any]:
    c = blank(0) | {"name": "x"} | fields
    return connection_row(c, APPS, lambda k: t(k, lang), 0, lang, managed)


def facts(r: dict[str, Any]) -> dict[str, str]:
    return {k: v for _, items in r["sections"] for k, v in items}


def test_links_group_environments_by_application() -> None:
    pairs = [("inventory", "producao"), ("inventory", "staging"), ("collector", "producao")]
    r = row(bindings=[{"app": a, "env": e} for a, e in pairs])
    assert r["links"] == [("Ativos", "Produção, Staging"), ("Coletor", "Produção")]
    assert r["links_title"] == "Ativos: Produção, Staging\nColetor: Produção"
    assert row()["links"] == []


def test_panel_facts_of_each_kind() -> None:
    sql = facts(row(kind="postgres", host="db", port=5432, database="erp", username="ro", ssl="require"))
    assert sql["Servidor"] == "db" and sql["TLS"] == "Exigir TLS" and sql["Acesso"] == "Somente leitura"
    assert sql["Linhas por consulta"] == "até 5000" and sql["Senha"] == "••••••••"
    sp = facts(row(kind="sharepoint", site="https://s", secret="segredo"))
    assert (
        sp["Biblioteca"] == "Padrão" and sp["Alcance dos links"] == "Organização" and "Pasta-base" not in sp
    )
    assert "segredo" not in str(sp)
    cert = facts(row(kind="mail", auth="certificate", cert_subject="CN=hub", cert_not_after=86400 * 30.0))
    assert cert["Certificado"].startswith("CN=hub · vence em ") and "Segredo do cliente" not in cert
    en = facts(row("en", kind="s3", endpoint="https://s3", bucket="b"))
    assert en["Bucket"] == "b" and "Upload" in en["Operations"] and "Link reach" not in en


def test_only_a_failed_last_test_marks_the_row() -> None:
    assert row()["failed"] is False  # never tested
    assert row(last_test={"ok": True, "at": 0, "steps": []})["failed"] is False
    assert row(last_test={"ok": False, "at": 0, "steps": []})["failed"] is True


def test_provisioned_storage_is_a_type_of_its_own() -> None:
    names = managed_names(STORAGE)
    assert names == {"app-inventory": "inventory|producao"}
    r = row(kind="s3", managed=names["app-inventory"])
    assert r["kind"] == "Armazenamento do hub" and row(kind="s3")["kind"] == "S3 / MinIO"


def test_storage_without_its_connection_is_still_listed() -> None:
    assert lost_storage(STORAGE, {"app-inventory"}) == []
    (lost,) = lost_storage(STORAGE, set())
    assert lost["name"] == lost["bucket"] == "app-inventory"
    assert lost["bindings"] == [{"app": "inventory", "env": "producao"}]
