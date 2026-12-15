"""`hub check`: the app sidebar's markup (CONTRATO-APP §30). In the collapsed rail the shell shows icons only: it
hides `.sidebar-caption` and the `<span>` of each `.nav-item`. Text anywhere else would stick out of the 64 px rail,
cut. An adapted app's original sidebar (`data-hub-original`, §29) is its own and is not checked."""

from __future__ import annotations

from html.parser import HTMLParser
from typing import override

# Text is fine inside these: the shell hides them in the rail (or they are the app's tile and the bottom bar).
_TEXT_OK = {"sidebar-caption", "sidebar-app", "hub-user-note", "app-nav-toggle", "back-link", "nav-chevron"}
_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


class _Sidebar(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[set[str]] = []  # classes of the open elements inside the sidebar ("" = no class)
        self.depth_out = 0  # elements opened inside an adapted app's original markup
        self.problems: list[str] = []

    @override
    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _VOID:
            return
        a = dict(attrs)
        classes = set((a.get("class") or "").split())
        if self.depth_out or (self.stack and "data-hub-original" in a):
            self.depth_out += 1
        elif self.stack or (tag == "aside" and "app-sidebar" in classes):
            self.stack.append(classes)

    @override
    def handle_endtag(self, tag: str) -> None:
        if tag in _VOID:
            return
        if self.depth_out:
            self.depth_out -= 1
        elif self.stack:
            self.stack.pop()

    @override
    def handle_data(self, data: str) -> None:
        text = " ".join(data.split())
        if not text or not self.stack or self.depth_out:
            return
        if any(c & _TEXT_OK for c in self.stack):
            return
        if "nav-item" in self.stack[-1]:
            self.problems.append(f"rótulo do item fora de <span>: {text!r}")
        elif not any("nav-item" in c for c in self.stack):
            self.problems.append(f"título fora de .sidebar-caption: {text!r}")


def sidebar_problems(html: str) -> list[str]:
    """What in the app's sidebar would stick out of the collapsed rail; [] = none (or no sidebar)."""
    p = _Sidebar()
    p.feed(html)
    p.close()
    return p.problems
