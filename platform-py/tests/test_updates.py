"""New version notice (HUB_UPDATE_CHECK=1) and comparison rules."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx
import pytest
from admin_helper import make_hub

from hub import __version__
from hub.ops import updates


def test_newer_only_for_stable_higher_versions() -> None:
    assert updates.newer("0.10.0", "0.9.9") and updates.newer("v1.0.0", "0.2.0")
    assert not updates.newer("0.2.0", "0.2.0") and not updates.newer("0.1.9", "0.2.0")
    assert not updates.newer("0.3.0-rc1", "0.2.0") and not updates.newer("lixo", "0.2.0")


def _client(status: int, body: Any) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(lambda _r: httpx.Response(status, json=body)))


def test_check_reads_latest_release_and_ignores_bad_answers() -> None:
    chk = updates.UpdateCheck("dono/repo")
    rel = {"tag_name": "v99.0.0", "html_url": "https://github.com/dono/repo/releases/tag/v99.0.0"}
    asyncio.run(chk.check(_client(200, rel)))
    assert chk.notice() == {"version": "99.0.0", "url": rel["html_url"], "current": __version__}
    asyncio.run(chk.check(_client(200, {"tag_name": "v99.0.0", "html_url": "javascript:alert(1)"})))
    assert chk.notice() is None  # link outside GitHub does not become a notice
    asyncio.run(chk.check(_client(200, {"tag_name": f"v{__version__}", "html_url": rel["html_url"]})))
    assert chk.notice() is None  # already on the latest


def test_health_page_shows_notice(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    hub = make_hub(tmp_path, monkeypatch)
    assert "disponível (no ar:" not in hub.get("/admin/health").text
    chk = updates.UpdateCheck("dono/repo")
    chk.latest = {"version": "99.0.0", "url": "https://github.com/dono/repo/releases/tag/v99.0.0"}
    hub.app.state.update_check = chk  # type: ignore[attr-defined]
    page = hub.get("/admin/health").text
    assert (
        "Versão 99.0.0 disponível" in page
        and 'href="https://github.com/dono/repo/releases/tag/v99.0.0"' in page
    )


class FakeGitHub:
    """Named fake of the GitHub API: `/releases/latest` and `/releases` (list with notes)."""

    def __init__(self, releases: list[dict[str, Any]]) -> None:
        self.releases, self.paths = releases, list[str]()

    def __call__(self, r: httpx.Request) -> httpx.Response:
        self.paths.append(r.url.path)
        if r.url.path.endswith("/releases/latest"):
            return httpx.Response(200, json=self.releases[0])
        return httpx.Response(200, json=self.releases)

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(self))


def _rel(tag: str, body: str = "### Fixed\n- A fix.\n", **kw: Any) -> dict[str, Any]:
    url = f"https://github.com/dono/repo/releases/tag/{tag}"
    return {"tag_name": tag, "html_url": url, "body": body, "published_at": "2026-12-20T10:00:00Z"} | kw


def test_check_keeps_the_notes_of_newer_stable_releases() -> None:
    gh = FakeGitHub([_rel("v99.1.0", "### Added\n- New page.\n  More.\n"), _rel("v99.0.1"), _rel("v99.2.0-rc1", prerelease=True),
                     _rel("v98.0.0", draft=True), _rel(f"v{__version__}"), _rel("v99.0.0", html_url="javascript:x")])  # fmt: skip
    chk = updates.UpdateCheck("dono/repo")
    asyncio.run(chk.check(gh.client()))
    av = chk.available()
    assert [e.version for e in av] == ["99.1.0", "99.0.1"]
    assert av[0].date == "2026-12-20" and av[0].url.endswith("/v99.1.0")
    assert av[0].groups[0].label == "Feature" and av[0].groups[0].items[0].text == "New page. More."


def test_notes_are_not_fetched_when_up_to_date_and_bad_lists_are_ignored() -> None:
    gh = FakeGitHub([_rel(f"v{__version__}")])
    chk = updates.UpdateCheck("dono/repo")
    asyncio.run(chk.check(gh.client()))
    assert chk.available() == [] and gh.paths == ["/repos/dono/repo/releases/latest"]
    chk2 = updates.UpdateCheck("dono/repo")
    asyncio.run(
        chk2.check(_client(200, {"tag_name": "v99.0.0", "html_url": "https://github.com/dono/repo/x"}))
    )
    assert chk2.notice() is not None and chk2.available() == []  # the list answer was not a list
