"""When the local hub or the project's files were last used: `hub dev` only restarts itself in an idle moment."""

from __future__ import annotations

import contextlib
import os
import time
from collections.abc import Awaitable, Callable, MutableMapping
from pathlib import Path
from typing import Any

_POLL = 60.0
_SKIP_DIRS = {".git", ".hub", ".venv", "node_modules", "__pycache__", ".pytest_cache", ".ruff_cache"}
Asgi = Callable[[MutableMapping[str, Any], Any, Any], Awaitable[None]]


def activity_file(directory: Path) -> Path:
    return directory.resolve() / ".hub" / "activity"


def mark_activity(app: Asgi, directory: Path) -> Asgi:
    """Use of the local hub = an app page or an action. The same GET again within a minute is a page that polls."""
    mark = activity_file(directory)
    last: dict[str, float] = {}

    async def wrapped(scope: MutableMapping[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] == "http" and _is_use(scope, last):
            with contextlib.suppress(OSError):
                mark.parent.mkdir(parents=True, exist_ok=True)
                mark.touch()
        await app(scope, receive, send)

    return wrapped


def _is_use(scope: MutableMapping[str, Any], last: dict[str, float]) -> bool:
    if scope["method"] not in ("GET", "HEAD"):
        return True
    path = str(scope["path"])
    if not path.startswith(("/_frag/", "/apps/")):
        return False
    url, now = f"{path}?{scope.get('query_string', b'')!r}", time.monotonic()
    repeated = url in last and now - last[url] < _POLL
    last[url] = now
    return not repeated


def _mtime(p: Path) -> float:
    try:
        return p.stat().st_mtime
    except OSError:  # deleted meanwhile, or never written
        return 0.0


def last_use(directory: Path) -> float:
    newest = _mtime(activity_file(directory))
    for folder, dirs, files in os.walk(directory):
        dirs[:] = [d for d in dirs if d not in _SKIP_DIRS]
        newest = max([newest, *(_mtime(Path(folder) / f) for f in files)])
    return newest
