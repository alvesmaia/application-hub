"""`hub docs`: the hub's guides saved in the project, through the CLI's own TLS (an agent's web fetch may refuse
an internal host)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

from hub_cli.errors import CliError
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


def _guides(req: httpx.Request) -> httpx.Response:
    if req.url.path == "/dev/docs/AGENTS.md":
        return httpx.Response(200, text="# Guia\n")
    if req.url.path == "/dev/docs/contrato.md":
        return httpx.Response(200, text="# Contrato\n")
    return httpx.Response(404, text="não encontrado")


def test_saves_the_guides_under_the_project(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    seen = fake_hub(monkeypatch, _guides)
    rc = main(["docs", "AGENTS", "contrato", "--hub", "https://hub.example.com", "--dir", str(tmp_path)])
    assert rc == 0 and str(seen[0].url) == "https://hub.example.com/dev/docs/AGENTS.md"
    assert (tmp_path / ".hub" / "docs" / "AGENTS.md").read_text(encoding="utf-8") == "# Guia\n"
    assert (tmp_path / ".hub" / "docs" / "contrato.md").is_file()


def test_the_main_guide_is_the_default(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    fake_hub(monkeypatch, _guides)
    assert main(["docs", "--hub", "https://hub.example.com", "--dir", str(tmp_path)]) == 0
    assert (tmp_path / ".hub" / "docs" / "AGENTS.md").is_file()


def test_an_unknown_guide_names_it(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from hub_cli import docs

    fake_hub(monkeypatch, _guides)
    with pytest.raises(CliError, match="nao-existe"):
        docs.fetch("https://hub.example.com", ["nao-existe"], tmp_path)
