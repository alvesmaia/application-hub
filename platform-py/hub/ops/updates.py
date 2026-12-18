"""New version notice (optional, `HUB_UPDATE_CHECK=1`): one query per day to the latest release of the repository
(`HUB_UPDATE_REPO`, default the product's public repository) and a notice in Administration › Health; when there is a
newer one, a second query brings the notes of the newer releases for Governance › Versions. Nothing is updated
on its own: the switch is the administrator's (`scripts/hub_update.py`, docs/ATUALIZACAO.md)."""

from __future__ import annotations

import asyncio
import contextlib
import os
import re
from typing import Any

import httpx
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from hub import __version__
from hub.httpclients import external_client
from hub.ops.changelog import VersionEntry, entry_of, parse_groups

REPO = "alvesmaia/application-hub"
EVERY = 24 * 3600
NOTES_MAX = 20_000  # characters of a release body that are parsed


class GitHubRelease(BaseModel):
    """What the Versions page uses from one item of `GET /repos/{repo}/releases`."""

    tag_name: str = Field(max_length=64)
    html_url: str = Field(max_length=300)
    body: str | None = None
    published_at: str | None = Field(None, max_length=40)
    draft: bool = False
    prerelease: bool = False


_RELEASES = TypeAdapter(list[GitHubRelease])


def repo_name() -> str:
    return os.getenv("HUB_UPDATE_REPO", REPO)


def parse(v: str) -> tuple[int, int, int] | None:
    m = re.match(r"^v?(\d+)\.(\d+)\.(\d+)$", v.strip())
    return (int(m[1]), int(m[2]), int(m[3])) if m else None


def newer(latest: str, current: str) -> bool:
    """Only stable versions (no suffix) count; pre-releases or odd formats never trigger a notice."""
    a, b = parse(latest), parse(current)
    return a is not None and b is not None and a > b


class UpdateCheck:
    def __init__(self, repo: str | None = None) -> None:
        self.repo = repo or repo_name()
        self.latest: dict[str, str] | None = None
        self.notes: list[VersionEntry] = []  # newer stable releases, newest first (Versions page)
        self.task: asyncio.Task[None] | None = None

    async def check(self, client: httpx.AsyncClient | None = None) -> None:
        own = client is None
        c = client or external_client(timeout=10)
        try:
            r = await c.get(f"https://api.github.com/repos/{self.repo}/releases/latest",
                            headers={"Accept": "application/vnd.github+json"})  # fmt: skip
            if r.status_code == 200:
                d = r.json()
                tag, url = str(d.get("tag_name", "")), str(d.get("html_url", ""))
                ok = parse(tag) is not None and url.startswith("https://github.com/")
                self.latest = {"version": tag.lstrip("v"), "url": url} if ok else None
            self.notes = await self._notes(c) if self.notice() else []
        except (httpx.HTTPError, ValueError):
            return  # no network: tries again tomorrow
        finally:
            if own:
                await c.aclose()

    async def _notes(self, c: httpx.AsyncClient) -> list[VersionEntry]:
        """Notes of every stable release newer than the running one (one more request, only when there is one)."""
        r = await c.get(f"https://api.github.com/repos/{self.repo}/releases?per_page=10",
                        headers={"Accept": "application/vnd.github+json"})  # fmt: skip
        try:
            rels = _RELEASES.validate_python(r.json())[:10] if r.status_code == 200 else []
        except ValidationError:
            return []
        out = [_entry(x) for x in rels if not (x.draft or x.prerelease) and x.html_url.startswith("https://github.com/")
               and newer(x.tag_name, __version__)]  # fmt: skip
        return sorted(out, key=lambda e: parse(e.version) or (0, 0, 0), reverse=True)

    def available(self) -> list[VersionEntry]:
        return [e for e in self.notes if newer(e.version, __version__)]

    def notice(self) -> dict[str, str] | None:
        """{version, url, current} when there is a stable version newer than the running one."""
        if self.latest and newer(self.latest["version"], __version__):
            return {**self.latest, "current": __version__}
        return None

    async def _loop(self) -> None:
        while True:
            await self.check()
            await asyncio.sleep(EVERY)

    def start(self) -> None:
        self.task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        if self.task:
            self.task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self.task


def _entry(rel: GitHubRelease) -> VersionEntry:
    date = (rel.published_at or "")[:10]
    groups = parse_groups((rel.body or "")[:NOTES_MAX])
    return entry_of(
        rel.tag_name.lstrip("v"),
        date if re.fullmatch(r"\d{4}-\d{2}-\d{2}", date) else "",
        groups,
        [],
        rel.html_url,
    )


def enabled() -> bool:
    return os.getenv("HUB_UPDATE_CHECK") == "1"


def notice(state: Any) -> dict[str, str] | None:
    chk = getattr(state, "update_check", None)
    return chk.notice() if isinstance(chk, UpdateCheck) else None


def available(state: Any) -> list[VersionEntry]:
    """Newer stable releases with their notes, when the check is on and knows of one."""
    chk = getattr(state, "update_check", None)
    return chk.available() if isinstance(chk, UpdateCheck) else []
