"""Side menu: the section groups (Access, Applications, ...) carry no icon - only their items do."""

from __future__ import annotations

from pathlib import Path

import pytest
from admin_helper import make_hub


def test_section_groups_show_no_icon_in_the_expanded_rail(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The icon is in the HTML for the collapsed rail only (test_nav_icons); expanded, the CSS hides it."""
    html = make_hub(tmp_path, monkeypatch).get("/admin/env").text
    assert 'class="rail-group-label"' in html
    css = (Path(__file__).parents[2] / "platform/assets/shell/hub.css").read_text("utf-8")
    assert ".rail-group-icon{display:none}" in css
