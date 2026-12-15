"""Material Symbols names the hub's font does not have (CONTRATO-APP §31). The hub serves the full font and draws a
marker for an unknown name; `hub check` fails on it and `hub dev` warns in the terminal, so the wrong name is fixed
before the user sees the marker. `material_symbols.txt` comes from `platform-py/scripts/build_icon_fonts.py`."""

from __future__ import annotations

import re
import sys
from collections.abc import Awaitable, Callable, Iterable, MutableMapping
from functools import cache
from pathlib import Path
from typing import Any

_ICON = re.compile(
    r'<(\w+)\b[^>]*\bclass="[^"]*\bmaterial-symbols-(?:outlined|rounded|sharp)\b[^"]*"[^>]*>\s*([^<]*?)\s*</\1>'
)
Message = MutableMapping[str, Any]
Asgi = Callable[[MutableMapping[str, Any], Any, Callable[[Message], Awaitable[None]]], Awaitable[None]]


@cache
def known_names() -> frozenset[str]:
    return frozenset((Path(__file__).with_name("material_symbols.txt")).read_text(encoding="utf-8").split())


def icon_problems(pages: Iterable[str]) -> list[str]:
    """Unknown icon names in the pages' HTML, each once, in order of appearance."""
    known = known_names()
    found = (m.group(2) for html in pages for m in _ICON.finditer(html))
    return list(dict.fromkeys(n for n in found if n and n not in known))


def warn_unknown_icons(app: Asgi) -> Asgi:
    """`hub dev`: app pages (`/_frag/`, `/apps/`) with an unknown icon name print a warning, once per name."""
    warned: set[str] = set()

    async def wrapped(
        scope: MutableMapping[str, Any], receive: Any, send: Callable[[Message], Awaitable[None]]
    ):
        if scope.get("type") != "http" or not str(scope.get("path", "")).startswith(("/_frag/", "/apps/")):
            return await app(scope, receive, send)
        chunks: list[bytes] = []
        html = False

        async def spy(msg: Message) -> None:
            nonlocal html
            if msg["type"] == "http.response.start":
                html = any(
                    k == b"content-type" and v.startswith(b"text/html") for k, v in msg.get("headers", [])
                )
            elif html:
                chunks.append(msg.get("body", b""))
                if not msg.get("more_body"):
                    _warn(b"".join(chunks).decode("utf-8", "replace"), warned)
            await send(msg)

        await app(scope, receive, spy)

    return wrapped


def _warn(html: str, warned: set[str]) -> None:
    for name in icon_problems([html]):
        if name not in warned:
            warned.add(name)
            print(
                f"hub dev: ícone {name!r} não existe na Material Symbols: a tela mostra um marcador",
                file=sys.stderr,
            )
