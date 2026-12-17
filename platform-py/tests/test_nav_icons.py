"""Menu icons: Status shows the gauge (it is about how the apps are doing); the Operação group (tasks, backups,
health, logs) gets a wrench; no two entries of the menu share an icon."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

NAV = json.loads((Path(__file__).resolve().parents[1] / "hub/web/nav.json").read_text("utf-8"))
GAUGE = '<path d="M4.2 18a9 9 0 1 1 15.6 0"/><path d="m12 14 4-5"/><circle cx="12" cy="14" r="1.5"/>'


def test_status_uses_the_gauge_and_operations_the_wrench() -> None:
    status = next(i for i in NAV["top"] if i["href"] == "/status")
    ops = next(g for g in NAV["groups"] if g["id"] == "ops")
    assert status["icon"] == GAUGE
    assert ops["icon"] != GAUGE and "M14.7 6.3" in ops["icon"]  # wrench


def test_menu_icons_are_unique() -> None:
    icons = [i["icon"] for i in NAV["top"]] + [g["icon"] for g in NAV["groups"]]
    icons += [i["icon"] for g in NAV["groups"] for i in g["items"]]
    assert len(icons) == len(set(icons))


def test_groups_carry_an_icon_for_the_collapsed_rail(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Collapsed, a group shows only its icon (the hover opens its items); expanded, the CSS hides it."""
    from admin_helper import make_hub

    html = make_hub(tmp_path, monkeypatch).get("/admin/users").text
    labels = re.findall(r'<button type="button" class="rail-group-label".*?</button>', html, re.S)
    assert len(labels) == 4 and all('<span class="rail-group-icon"><svg' in b for b in labels)
    css = (Path(__file__).parents[2] / "platform/assets/shell/hub.css").read_text("utf-8")
    assert (
        ".rail-group-icon{display:none}" in css
        and ".rail-collapsed .rail-group-icon{display:inline-grid" in css
    )
