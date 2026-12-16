"""`Engine.probe` shares one in-flight read of the daemon; a read started on another event loop (a second
`TestClient`, a restarted loop) is not awaited across loops - a new one starts."""

from __future__ import annotations

import asyncio
import threading
from typing import Any, override

from hub.ops.runtime import Engine


class SlowEngine(Engine):
    """Counts the daemon reads; each one takes longer than the first loop lives."""

    def __init__(self) -> None:
        super().__init__()
        self.reads = 0

    @override
    async def _probe(self) -> dict[str, Any]:
        self.reads += 1
        await asyncio.sleep(0.05)
        return {"reachable": True, "containers": []}


def test_a_read_from_another_loop_is_not_shared() -> None:
    eng = SlowEngine()
    other = asyncio.new_event_loop()  # another live loop (the first TestClient's), its read still pending
    worker = threading.Thread(target=other.run_forever, daemon=True)
    worker.start()

    async def start() -> None:
        eng._flight = asyncio.get_running_loop().create_task(eng._refresh())

    asyncio.run_coroutine_threadsafe(start(), other).result(5)
    try:
        out = asyncio.run(eng.probe(max_age=0))
        assert out["reachable"] is True and eng.reads == 2
    finally:
        other.call_soon_threadsafe(other.stop)
        worker.join(5)
        other.close()
