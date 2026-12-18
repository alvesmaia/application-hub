"""Governance › Versions: timeline from the shipped versions.json, installed badge, newer releases from the update
check, commit links to the configured repository, menu entry and permissions."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from admin_helper import add_user, make_hub
from fastapi.testclient import TestClient
from test_english_pages import leaks

from hub import __version__
from hub.ops import changelog as cl
from hub.ops import updates


@pytest.fixture
def hub(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("HUB_UPDATE_REPO", "dono/repo")
    return make_hub(tmp_path, monkeypatch)


def _available(hub: TestClient) -> None:
    """Named fake state of the update check: it knows of 99.0.0, with notes."""
    chk = updates.UpdateCheck("dono/repo")
    url = "https://github.com/dono/repo/releases/tag/v99.0.0"
    chk.latest = {"version": "99.0.0", "url": url}
    chk.notes = [cl.entry_of("99.0.0", "2026-12-30", [("Added", ["Brand new `thing`."])], [], url)]
    hub.app.state.update_check = chk  # type: ignore[attr-defined]


def test_page_lists_the_versions_with_the_installed_badge_and_commit_links(hub: TestClient) -> None:
    page = hub.get("/admin/versions")
    assert page.status_code == 200 and '<h1 class="page-title">Versions</h1>' in page.text
    first = cl.load_versions()[0]
    y, m, d = first.date.split("-")
    assert f'<h2>{first.version} <time datetime="{first.date}">({d}/{m}/{y})</time></h2>' in page.text
    installed = re.search(r'<section class="cl-rel is-installed" id="v([\d.]+)">', page.text)
    assert (
        installed and installed[1] == __version__ and '<span class="cl-latest">Installed</span>' in page.text
    )
    sha = next(i.commit for g in first.groups for i in g.items if i.commit)
    link = (
        f'<a class="cl-hash" href="https://github.com/dono/repo/commit/{sha}" target="_blank" rel="noopener"'
    )
    assert link in page.text and f">{sha[:7]}</a>);" in page.text
    assert (
        page.text.count('<details class="cl-older">') >= 1 and page.text.count('<section class="cl-rel') >= 10
    )
    assert "Nova versão disponível" not in page.text and "is-available" not in page.text


def test_newer_release_shows_on_top_with_its_notes(hub: TestClient) -> None:
    _available(hub)
    page = hub.get("/admin/versions").text
    assert "<strong>Nova versão disponível</strong><span>Instalada: " + __version__ in page
    top = page.index('<section class="cl-rel is-available" id="v99.0.0">')
    assert top < page.index("is-installed") and '<span class="cl-avail">Available</span>' in page
    assert (
        'href="https://github.com/dono/repo/releases/tag/v99.0.0" target="_blank" rel="noopener">Release'
        in page
    )
    assert "Brand new <code>thing</code><!--/notr-->;" in page


def test_english_page_has_no_portuguese(hub: TestClient) -> None:
    _available(hub)
    page = hub.get("/admin/versions", headers={"accept-language": "en"}).text
    assert "New version available" in page and "Installed: " + __version__ in page
    assert not leaks(page)


def test_only_who_sees_settings_opens_it_and_the_menu_lists_it(hub: TestClient) -> None:
    rail = hub.get("/admin").text
    assert rail.index('href="/admin/versions"') > rail.index('href="/admin"')
    other = add_user(hub, "leitor", ["Colaborador"])
    assert other.get("/admin/versions").status_code == 403
    assert 'href="/admin/versions"' not in other.get("/").text
