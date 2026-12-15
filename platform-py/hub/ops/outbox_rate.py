"""Inbox flood limit for app outbox items: per app and per (app, recipient) in a sliding 60 s window.

In memory, per replica: only the leader collects the outbox, so one counter is enough.
"""

import os
import time
from collections import deque
from collections.abc import Callable

WINDOW_S = 60.0


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "")
    return int(raw) if raw.isdigit() and int(raw) > 0 else default


class InboxRate:
    def __init__(self, per_app: int, per_recipient: int, clock: Callable[[], float] = time.monotonic) -> None:
        self.per_app, self.per_recipient, self.clock = per_app, per_recipient, clock
        self.hits: dict[str, deque[float]] = {}

    @classmethod
    def from_env(cls) -> "InboxRate":
        return cls(_env_int("HUB_INBOX_APP_RATE", 120), _env_int("HUB_INBOX_RCPT_RATE", 30))

    def _recent(self, key: str, now: float) -> deque[float]:
        q = self.hits.setdefault(key, deque())
        while q and now - q[0] >= WINDOW_S:
            q.popleft()
        return q

    def allow(self, app: str, recipients: list[str]) -> str | None:
        """`None` and counts the item when it fits; otherwise the reason (nothing counted)."""
        now = self.clock()
        if len(self._recent(app, now)) >= self.per_app:
            return f"{self.per_app}/min por app"
        keys = {f"{app}|{r.strip().lower()}" for r in recipients if r.strip()}
        for k in sorted(keys):
            if len(self._recent(k, now)) >= self.per_recipient:
                return f"{self.per_recipient}/min para {k.split('|', 1)[1]}"
        for k in (app, *keys):
            self.hits[k].append(now)
        return None
