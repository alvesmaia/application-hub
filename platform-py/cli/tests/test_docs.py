"""`hub docs`: the hub's documentation for agents - index, topics in Markdown, search, saved copies - always from the
hub in use, through the CLI's own TLS (an agent's web fetch may refuse an internal host)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

from hub_cli.main import main

REAL = httpx.Client


def fake_hub(
    monkeypatch: pytest.MonkeyPatch, handler: Callable[[httpx.Request], httpx.Response]
) -> list[httpx.Request]:
    """The hub's `/dev/docs/*.md`, simulated: records each request."""
    seen: list[httpx.Request] = []

    def answer(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return handler(req)

    monkeypatch.setattr(httpx, "Client", lambda **kw: REAL(transport=httpx.MockTransport(answer), **kw))
    return seen


INDEX = {
    "hub_version": "0.37.0",
    "topics": [
        {"id": "comecar", "title": "Começar", "section": "comecar", "parent": ""},
        {"id": "cli", "title": "CLI", "section": "cli", "parent": ""},
        {"id": "cli/hub-check", "title": "Validar o app", "section": "cli", "parent": "cli"},
    ],
}
TOPICS = {"AGENTS": "# Guia\n", "contrato": "# Contrato\n", "cli/hub-check": "# Validar o app\n", "comecar": "# C\n",
          "cli": "# CLI\n"}  # fmt: skip
HUB = "https://hub.example.com"


def _hub(req: httpx.Request) -> httpx.Response:
    p = req.url.path
    if p == "/dev/docs/index.json":
        return httpx.Response(200, json=INDEX)
    if p == "/dev/docs/search.json":
        hits = [{"id": "cli/hub-check", "title": "Validar o app", "snippet": "hub check roda ruff"}]
        return httpx.Response(200, json={"results": hits if req.url.params["q"] == "ruff" else []})
    name = p.removeprefix("/dev/docs/topic/")
    if p.startswith("/dev/docs/topic/") and name in TOPICS:
        return httpx.Response(200, text=TOPICS[name])
    return httpx.Response(404, text="tópico não encontrado")


def test_no_argument_lists_the_topics(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake_hub(monkeypatch, _hub)
    assert main(["docs", "--hub", HUB]) == 0
    out = capsys.readouterr().out
    assert "0.37.0" in out and "cli/hub-check  -  Validar o app" in out and "    cli/hub-check" in out


def test_topics_are_printed_in_markdown(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    seen = fake_hub(monkeypatch, _hub)
    assert main(["docs", "cli/hub-check", "contrato", "--hub", HUB]) == 0
    assert capsys.readouterr().out == "# Validar o app\n\n\n# Contrato\n\n"
    assert str(seen[0].url) == f"{HUB}/dev/docs/topic/cli/hub-check"


def test_search(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    fake_hub(monkeypatch, _hub)
    assert main(["docs", "--search", "ruff", "--hub", HUB]) == 0
    assert "cli/hub-check  -  Validar o app\n    hub check roda ruff" in capsys.readouterr().out
    assert main(["docs", "--search", "nada", "--hub", HUB]) == 0
    assert "Nada encontrado" in capsys.readouterr().out


def test_save_writes_under_the_project(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    fake_hub(monkeypatch, _hub)
    assert main(["docs", "AGENTS", "cli/hub-check", "--save", "--hub", HUB, "--dir", str(tmp_path)]) == 0
    assert (tmp_path / ".hub" / "docs" / "AGENTS.md").read_text(encoding="utf-8") == "# Guia\n"
    assert (tmp_path / ".hub" / "docs" / "cli__hub-check.md").is_file()
    assert main(["docs", "--save", "--all", "--hub", HUB, "--dir", str(tmp_path)]) == 0
    assert {p.name for p in (tmp_path / ".hub" / "docs").iterdir()} >= {"comecar.md", "cli.md"}


def test_an_unknown_topic_names_it(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    fake_hub(monkeypatch, _hub)
    assert main(["docs", "nao-existe", "--hub", HUB]) != 0
    assert "nao-existe" in capsys.readouterr().err
