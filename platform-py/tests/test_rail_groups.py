"""Side menu: the section groups (Access, Applications, ...) carry no icon - only their items do."""

from __future__ import annotations

from pathlib import Path

import pytest
from admin_helper import make_hub


def test_section_groups_have_no_icon(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    html = make_hub(tmp_path, monkeypatch).get("/admin/env").text
    assert 'class="rail-group-label"' in html
    assert "rail-group-icon" not in html
