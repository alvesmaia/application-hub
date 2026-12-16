"""Docs for agents through the CLI (`hub docs`): the /developers pages as topics, from the same Markdown.

A topic id is the page's path under /developers (`comecar` for the start page): `cli/hub-check`, `guias/publicar`,
`parametros/…`. The CLI lists the index, prints a topic and searches the text; the portal renders the same source.
"""

from __future__ import annotations

import re
import unicodedata
from typing import TypedDict

from hub import __version__
from hub.ops import devdocs
from hub.ops.devdocs import Doc

START = "comecar"


class Topic(TypedDict):
    id: str
    title: str
    section: str
    parent: str  # id of the page it was split from ("" = a page of its own)


class Hit(TypedDict):
    id: str
    title: str
    snippet: str


def topic_id(d: Doc) -> str:
    return d.slug or START


def index() -> dict[str, object]:
    topics = [
        Topic(
            id=topic_id(d),
            title=d.title,
            section=d.section,
            parent=d.slug.rsplit("/", 1)[0] if d.part else "",
        )
        for d in devdocs.all_docs()
    ]
    return {"hub_version": __version__, "topics": topics}


def find(name: str) -> Doc | None:
    """A topic by id, or a page by its /dev/docs/<name>.md name."""
    if name == START:
        return devdocs.by_slug("")
    return devdocs.by_slug(name) or devdocs.by_raw(name)


def _fold(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().casefold()


def _snippet(text: str, term: str, width: int = 200) -> str:
    line = next((ln for ln in text.splitlines() if term in _fold(ln)), "")
    return re.sub(r"\s+", " ", line).strip()[:width]


def search(query: str, base: str, limit: int = 10) -> list[Hit]:
    """Topics holding every word of `query` (accents and case ignored), most mentions first; a split page's parent
    (an index of its parts) is skipped - its parts are the hits."""
    terms = _fold(query).split()
    if not terms:
        return []
    scored: list[tuple[int, Hit]] = []
    for d in devdocs.all_docs():
        text = None if d.split and not d.part else devdocs.source(d, base)
        folded = _fold(text or "")
        if not text or not all(t in folded for t in terms):
            continue
        score = sum(folded.count(t) for t in terms) + 5 * sum(t in _fold(d.title) for t in terms)
        scored.append((score, Hit(id=topic_id(d), title=d.title, snippet=_snippet(text, terms[0]))))
    scored.sort(key=lambda x: -x[0])
    return [h for _, h in scored[: max(1, min(limit, 50))]]
