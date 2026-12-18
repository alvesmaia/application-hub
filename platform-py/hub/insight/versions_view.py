"""Rows of the Versions page: versions newest first (the 10 most recent open, older ones grouped by minor), items
with their commit link, and the newer releases the update check knows of."""

from __future__ import annotations

import re
from html import escape
from typing import Any

from markupsafe import Markup

from hub.ops.changelog import VersionEntry, VersionItem
from hub.ops.updates import newer

RECENT = 10


def inline(text: str) -> Markup:
    """Markdown of one CHANGELOG item (code, bold, links as plain text) as HTML; the text is escaped first."""
    out = escape(text, quote=False)
    out = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", out)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    return Markup(re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", out))  # noqa: S704 - escaped above


def date_text(iso: str) -> str:
    y, m, d = [*iso.split("-"), "", ""][:3]
    return f"{d}/{m}/{y}" if d else iso


def _item(i: VersionItem, repo: str) -> dict[str, Any]:
    url = f"https://github.com/{repo}/commit/{i.commit}" if i.commit else ""
    return {"html": inline(i.text.rstrip().rstrip(".")), "short": i.commit[:7], "url": url}


def release_row(e: VersionEntry, repo: str, mark: str = "") -> dict[str, Any]:
    groups = [
        {
            "label": g.label,
            "slug": re.sub(r"[^a-z]+", "-", g.label.lower()),
            "entries": [_item(i, repo) for i in g.items],
        }
        for g in e.groups
    ]
    return {"version": e.version, "date": e.date, "date_text": date_text(e.date), "groups": groups, "mark": mark,
            "url": e.url}  # fmt: skip


def timeline(
    entries: tuple[VersionEntry, ...], installed: str, available: list[VersionEntry], repo: str
) -> dict[str, Any]:
    shown = [e for e in entries if not newer(e.version, installed)]
    older: dict[str, list[dict[str, Any]]] = {}
    for e in shown[RECENT:]:
        older.setdefault(e.version.rsplit(".", 1)[0], []).append(release_row(e, repo))
    return {
        "available": [release_row(e, repo, "available") for e in available],
        "recent": [
            release_row(e, repo, "installed" if e.version == installed else "") for e in shown[:RECENT]
        ],
        "older": list(older.items()),
    }
