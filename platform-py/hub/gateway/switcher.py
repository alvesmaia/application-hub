"""The header of an app page: the apps menu (9 dots), "Gerenciar este app". Inside an app only the app's own
sidebar shows, so this menu is the way back to the hub and to the other apps (pure view functions)."""

from __future__ import annotations

from typing import TypedDict

from hub.gateway.envmode import app_href
from hub.gateway.registry import Registry
from hub.ux.shell import can_open


class SwitcherApp(TypedDict):
    href: str
    name: str
    initials: str
    current: bool


def _initials(name: str) -> str:
    words = [w for w in name.replace("-", " ").split() if w[:1].isalnum()]
    if not words:
        return "?"
    return (words[0][0] + (words[-1][0] if len(words) > 1 else words[0][1:2])).upper()


def app_switcher(
    registry: Registry, visible: set[str] | None, current: str, env: str, exists: set[str]
) -> list[SwitcherApp]:
    """Apps the person can open (`visible`: None = all) that exist in the page's environment `env`, linked there,
    by name; `current` is marked."""
    shown = [e for e in registry.entries() if (visible is None or e.id in visible) and e.id in exists]
    return [
        SwitcherApp(
            href=app_href(e.id, env), name=e.name, initials=_initials(e.name), current=e.id == current
        )
        for e in sorted(shown, key=lambda e: e.name.casefold())
    ]


def manage_href(app_id: str, perms: list[str]) -> str:
    """The app's deployments (versions, rollback) for whoever can open them; "" otherwise."""
    return f"/admin/deploys?app={app_id}" if can_open("/admin/deploys", perms) else ""
