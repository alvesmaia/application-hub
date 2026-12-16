"""`hub docs`: the hub's documentation for agents, always the one of the hub in use (same source as /developers).

- `hub docs`                      index of the topics (id = the page's path under /developers)
- `hub docs <topic>…`             prints the topics in Markdown (an id, or a /dev/docs/<name>.md name)
- `hub docs --search "texto"`     topics that mention every word, with the line that matched
- `hub docs <topic>… --save`      writes them to `.hub/docs/` of the project (`--all`: every page)

An agent's own web fetch may refuse an internal host; the CLI reaches the hub with its TLS (system store + public
CAs), as `hub deploy` does."""

from __future__ import annotations

from pathlib import Path
from typing import Any, cast

import httpx

from hub_cli import net
from hub_cli.errors import FAIL, CliError


def _get(c: httpx.Client, url: str, what: str) -> httpx.Response:
    try:
        r = c.get(url)
    except httpx.HTTPError as e:
        raise CliError(f"{url}: {net.why(e)}", FAIL) from e
    if r.status_code != 200:
        raise CliError(f"{url}: HTTP {r.status_code} (esperado 200 com {what}): {r.text[:200]}", FAIL)
    return r


def _client() -> httpx.Client:
    return net.client(follow_redirects=True, timeout=30)


def index(hub: str) -> dict[str, Any]:
    with _client() as c:
        return cast(dict[str, Any], _get(c, f"{hub}/dev/docs/index.json", "o índice da documentação").json())


def topic(hub: str, name: str) -> str:
    with _client() as c:
        return _get(c, f"{hub}/dev/docs/topic/{name}", f"o Markdown do tópico {name}").text


def search(hub: str, query: str, limit: int = 10) -> list[dict[str, str]]:
    with _client() as c:
        r = _get(c, f"{hub}/dev/docs/search.json?{httpx.QueryParams(q=query, limit=limit)}", "os resultados")
        return cast(list[dict[str, str]], r.json()["results"])


def index_text(idx: dict[str, Any]) -> str:
    """Pages and their parts, indented; how to open one at the end."""
    lines = [f"Documentação do Application Hub {idx.get('hub_version', '')}".rstrip(), ""]
    for t in idx["topics"]:
        lines.append(f"{'    ' if t['parent'] else ''}{t['id']}  -  {t['title']}")
    lines += ["", 'Abra com `hub docs <id>`; busque com `hub docs --search "texto"`.']
    return "\n".join(lines)


def search_text(hits: list[dict[str, str]], query: str) -> str:
    if not hits:
        return f'Nada encontrado para "{query}". Veja a lista com `hub docs`.'
    return "\n".join(f"{h['id']}  -  {h['title']}\n    {h['snippet']}" for h in hits)


def save(hub: str, names: list[str], directory: Path) -> list[Path]:
    out = directory / ".hub" / "docs"
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for n in names:
        dest = out / f"{n.replace('/', '__')}.md"
        dest.write_text(topic(hub, n), encoding="utf-8", newline="\n")
        written.append(dest)
    return written


def all_pages(hub: str) -> list[str]:
    """Every page that is not a part of another (a split page brings its whole text)."""
    return [t["id"] for t in index(hub)["topics"] if not t["parent"]]
