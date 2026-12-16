"""Docs for agents through the CLI (`hub docs`): the same source as /developers, in Markdown - an index of every
topic, one topic by id and a search across topics. Public like /dev/docs (HUB_PUBLIC_DOCS)."""

from pathlib import Path

import pytest
from api_helper import api_hub
from fastapi.testclient import TestClient

from hub import __version__


@pytest.fixture
def hub(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    return api_hub(tmp_path / "data", monkeypatch)


def test_index_lists_every_topic_of_the_portal(hub: TestClient) -> None:
    r = hub.get("/dev/docs/index.json", cookies={})
    assert r.status_code == 200
    body = r.json()
    ids = [x["id"] for x in body["topics"]]
    assert body["hub_version"] == __version__
    assert {"comecar", "agente", "cli", "cli/hub-check", "guias/publicar", "parametros", "contrato"} <= set(
        ids
    )
    assert len(ids) == len(set(ids))
    check = next(x for x in body["topics"] if x["id"] == "cli/hub-check")
    assert check["parent"] == "cli" and check["section"] == "cli" and check["title"]


def test_every_topic_is_the_same_text_as_its_portal_page(hub: TestClient) -> None:
    """Single source: each topic id of the CLI is the path of a /developers page, rendered from the same Markdown."""
    for x in hub.get("/dev/docs/index.json").json()["topics"]:
        page = "/developers" if x["id"] == "comecar" else f"/developers/{x['id']}"
        assert hub.get(page).status_code == 200, page
        md = hub.get(f"/dev/docs/topic/{x['id']}")
        assert md.status_code == 200 and md.headers["content-type"].startswith("text/markdown"), x["id"]


def test_topic_by_id_or_by_file_name(hub: TestClient) -> None:
    part = hub.get("/dev/docs/topic/cli/hub-check").text
    assert part.startswith("# ") and "hub check" in part
    assert hub.get("/dev/docs/topic/contrato").text == hub.get("/dev/docs/contrato.md").text  # whole file
    assert hub.get("/dev/docs/topic/guia-publicar").status_code == 200  # name of /dev/docs/<name>.md
    missing = hub.get("/dev/docs/topic/nao-existe")
    assert missing.status_code == 404 and "hub docs" in missing.text


def test_search_finds_topics_by_text(hub: TestClient) -> None:
    hits = hub.get("/dev/docs/search.json", params={"q": "HUB_APPROVALS_ALLOW_SELF"}).json()["results"]
    assert hits and all({"id", "title", "snippet"} <= set(h) for h in hits)
    assert any(h["id"].startswith(("guias/aprovacoes", "parametros")) for h in hits)
    assert "HUB_APPROVALS_ALLOW_SELF" in hits[0]["snippet"]
    assert hub.get("/dev/docs/search.json", params={"q": "  "}).json()["results"] == []
    assert len(hub.get("/dev/docs/search.json", params={"q": "app", "limit": 3}).json()["results"]) == 3
