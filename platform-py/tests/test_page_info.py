"""The page description lives in a side panel opened by the page title itself; no screen keeps the subtitle
line under the title (the Home greeting count is a status line, not a description) nor a section name (eyebrow)
above it."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from admin_helper import make_hub
from fastapi.testclient import TestClient
from test_english_pages import _routes

PANEL = re.compile(r'<aside id="hub-page-info"[^>]*data-hub-info=""[^>]*>(.*?)</aside>', re.S)
TEMPLATES = Path(__file__).resolve().parents[1] / "hub" / "web" / "templates"
# an eyebrow is allowed only as the label of a side panel, right before its <h2>
EYEBROW = re.compile(r'class="eyebrow"[^>]*>[^<]*</\w+>(?!<h2)')
TITLE_BUTTON = (
    '<h1 class="page-title"><button type="button" class="hub-title-info" data-hub-info-open="" '
    'aria-haspopup="dialog" aria-controls="hub-page-info" aria-expanded="false"'
)


@pytest.fixture
def hub(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    return make_hub(tmp_path, monkeypatch)


def test_tasks_description_is_in_the_side_panel(hub: TestClient) -> None:
    page = hub.get("/admin/tasks").text
    assert 'data-hub-info-open=""' in page and 'aria-controls="hub-page-info"' in page
    panel = PANEL.search(page)
    assert panel and "Importações, exportações e outros processos longos" in panel.group(1)
    assert 'class="page-subtitle"' not in page


def test_the_title_opens_the_panel_and_the_i_is_gone(hub: TestClient) -> None:
    page = hub.get("/admin/tasks").text
    assert TITLE_BUTTON in page and ">Tasks</button></h1>" in page
    assert page.count("data-hub-info-open") == 1 and 'class="hub-info-toggle"' not in page


def test_a_page_without_info_keeps_a_plain_title(hub: TestClient) -> None:
    page = hub.get("/").text
    assert '<h1 class="page-title">' in page and "hub-title-info" not in page


def test_no_template_puts_an_eyebrow_above_the_title() -> None:
    left = {f.name: EYEBROW.findall(f.read_text("utf-8")) for f in TEMPLATES.glob("*.html")}
    assert not {k: v for k, v in left.items() if v}


def test_no_screen_shows_an_eyebrow_above_the_title(hub: TestClient) -> None:
    left = [r for r in _routes() if EYEBROW.search(hub.get(r).text)]
    assert not left, left


def test_no_screen_keeps_the_subtitle_line(hub: TestClient) -> None:
    left = [r for r in _routes() if r != "/" and 'class="page-subtitle"' in hub.get(r).text]
    assert not left, left


def test_backups_note_moved_into_the_panel(hub: TestClient) -> None:
    page = hub.get("/admin/backups").text
    panel = PANEL.search(page)
    assert panel and "credenciais só de leitura dos backups" in panel.group(1)
    assert page.count("credenciais só de leitura dos backups") == 1


def test_the_header_has_no_bottom_border() -> None:
    css = (Path(__file__).resolve().parents[2] / "platform/assets/shell/hub.css").read_text("utf-8")
    assert re.search(r"\.platform-header\{[^}]*border-bottom:0[;}]", css)


def test_the_i_keeps_the_serif_italic_glyph() -> None:
    """styles.css forces the UI font on every button with !important; the "i" buttons must win over it."""
    css = (Path(__file__).resolve().parents[2] / "platform/assets/shell/hub.css").read_text("utf-8")
    assert '.hub-info-toggle{font-family:Georgia,"Times New Roman",serif!important}' in css
