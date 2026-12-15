"""The header of an app page: the apps menu (9 dots), "Gerenciar este app" and the environment switch. Inside an app only the app's own
sidebar shows, so this menu is the way back to the hub and to the other apps (pure view functions)."""

from __future__ import annotations

from typing import TypedDict
from urllib.parse import quote

from hub.gateway.identity import STAGING_PERMISSION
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


def app_switcher(registry: Registry, visible: set[str] | None, current: str) -> list[SwitcherApp]:
    """Apps the person can open (`visible`: None = all), by name; `current` is marked."""
    shown = [e for e in registry.entries() if visible is None or e.id in visible]
    return [
        SwitcherApp(href=f"/apps/{e.id}", name=e.name, initials=_initials(e.name), current=e.id == current)
        for e in sorted(shown, key=lambda e: e.name.casefold())
    ]


def manage_href(app_id: str, perms: list[str]) -> str:
    """The app's deployments (versions, rollback) for whoever can open them; "" otherwise."""
    return f"/admin/deploys?app={app_id}" if can_open("/admin/deploys", perms) else ""


class EnvSwitch(TypedDict):
    href: str
    key: str  # text key: shell.to_staging | shell.to_production


def env_switch(perms: list[str], env: str, has_staging: bool, path: str) -> EnvSwitch | None:
    """User-menu item between the app's environments, keeping the page (`path`): to staging only when the app has
    a staging version; back to production from staging. Only for whoever may see staging (the gateway checks too)."""
    if STAGING_PERMISSION not in perms or (env != "staging" and not has_staging):
        return None
    to, key = ("producao", "shell.to_production") if env == "staging" else ("staging", "shell.to_staging")
    return EnvSwitch(href=f"/hub-env?to={to}&next={quote(path, safe='/')}", key=key)
