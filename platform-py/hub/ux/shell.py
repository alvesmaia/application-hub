"""The shell in the user's language: menu and JS texts (pt-BR/en catalogs), and the theme."""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any, cast

from hub.ux.texts import _LANGS, _table

_WEB = Path(__file__).parent.parent / "web"


@cache
def nav_for(lang: str) -> dict[str, Any]:
    nav = cast(dict[str, Any], json.loads((_WEB / "nav.json").read_text(encoding="utf-8")))
    # Menu names are English in every language (owner's decision, 2026-12-17); `lang` keys the cache only.
    return nav


@cache
def i18n_for(lang: str) -> str:
    """`data-hub-i18n`: the shell's JS texts in the language (`lang` = the code itself)."""
    base = cast(dict[str, str], json.loads((_WEB / "shell_i18n.json").read_text(encoding="utf-8")))
    col = _LANGS.index(lang) if lang in _LANGS else 0
    table = _table()
    out = {k: (lang if k == "lang" else table[k][col] if k in table else v) for k, v in base.items()}
    return json.dumps(out, ensure_ascii=False, separators=(",", ":"))


@cache
def theme_of(pref: str) -> tuple[str, str]:
    """(`data-theme`, `color-scheme`): the default is light; `auto` follows the system."""
    return {"dark": ("dark", "dark"), "auto": ("auto", "light dark")}.get(pref, ("light", "light"))


def can_open(href: str, perms: list[str]) -> bool:
    """Whether a menu entry shows: `/admin/<segment>` rule; other routes need `editar_configuracoes`."""
    from hub.auth import admin_required

    parts = href.strip("/").split("/")
    return any(p in perms for p in admin_required(parts[1] if len(parts) > 1 else ""))


def visible_nav(nav: dict[str, Any], perms: list[str]) -> dict[str, Any]:
    """Administration menu, only with what the user can open."""
    groups = []
    for g in nav["groups"]:
        items = [i for i in g["items"] if can_open(i["href"], perms)]
        if items:
            groups.append(g | {"items": items})
    return nav | {"groups": groups}


# Tabs per page: (path, ?tab= value, label). Names kept in English in every language (owner, 2026-12-17). The whole set appears under the title.
TAB_SETS: tuple[tuple[tuple[str, str, str], ...], ...] = (
    (
        ("/admin/users", "", "Users"),
        ("/admin/users", "roles", "Roles"),
        ("/admin/users", "db", "Database access"),
    ),
    (("/admin/logs", "", "Logs"), ("/admin/audit", "", "Audit")),
    (("/admin/env", "", "Variables"), ("/admin/connections", "", "Connections")),
)


def tabs_for(path: str, tab: str, perms: list[str]) -> list[tuple[str, str, bool]] | None:
    """Tabs (href, label, active) of the page, only with what the user can open."""
    from hub.auth import admin_required

    for tabs in TAB_SETS:
        if any(p == path for p, _, _ in tabs):
            out = [
                (p + (f"?tab={q}" if q else ""), label, p == path and q == tab)
                for p, q, label in tabs
                if any(x in perms for x in admin_required(p.strip("/").split("/")[1]))
            ]
            return out if len(out) > 1 else None
    return None


def eyebrow_for(path: str, lang: str) -> str:
    """Line above a page's title: the route's menu group (`/admin/users` → "Access")."""
    path = path.split("?")[0]
    if path == "/admin" or path.startswith("/admin/"):
        routes = (
            (r, str(g["name"]))
            for g in nav_for(lang)["groups"]
            for it in g["items"]
            for r in [str(it["href"]), *it.get("also", [])]
        )
        # The longest matching route wins; max() keeps the first one on ties, in menu order.
        best = max(
            ((len(r), name) for r, name in routes if path == r or path.startswith(r + "/")),
            key=lambda m: m[0],
            default=None,
        )
        return best[1] if best else "Administration"
    for prefix, name in (("/applications", "Applications"), ("/status", "Status"), ("/inbox", "Inbox"), ("/approvals", "Inbox"),
                         ("/account", "Account")):  # fmt: skip
        if path.startswith(prefix):
            return name
    return "Home" if path == "/" else ""
