"""`hub docs`: saves the hub's guides (`/dev/docs/<name>.md`) in `.hub/docs/` of the project.

An agent's own web fetch may refuse an internal host; the CLI reaches the hub with its TLS (system store + public
CAs), as `hub deploy` does."""

from __future__ import annotations

from pathlib import Path

import httpx

from hub_cli import net
from hub_cli.errors import FAIL, CliError


def fetch(hub: str, names: list[str], directory: Path) -> list[Path]:
    out = directory / ".hub" / "docs"
    out.mkdir(parents=True, exist_ok=True)
    with net.client(follow_redirects=True, timeout=30) as c:
        return [_save(c, f"{hub}/dev/docs/{n}.md", out / f"{n}.md") for n in names]


def _save(c: httpx.Client, url: str, dest: Path) -> Path:
    try:
        r = c.get(url)
    except httpx.HTTPError as e:
        raise CliError(f"{url}: {net.why(e)}", FAIL) from e
    if r.status_code != 200:
        raise CliError(f"{url}: HTTP {r.status_code} (esperado 200 com o Markdown do guia)", FAIL)
    dest.write_text(r.text, encoding="utf-8", newline="\n")
    return dest
