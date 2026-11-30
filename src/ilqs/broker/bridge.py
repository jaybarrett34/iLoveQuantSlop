"""Run coroutines from synchronous code on one private event loop.

The ProjectX client is async, while ``ilqs.core.interfaces.BrokerClient`` is
synchronous (the API calls it from worker threads). ``AsyncBridge`` owns a
daemon thread with its own loop, so every call to the client, from any thread,
runs on the same loop that owns its HTTP connection pool.
"""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Coroutine
from typing import Any, TypeVar

T = TypeVar("T")


class AsyncBridge:
    """A background event loop with a blocking ``run``.

    Args:
        timeout: Longest time ``run`` waits for one coroutine, in seconds.
    """

    def __init__(self, timeout: float = 60.0) -> None:
        self.timeout = timeout
        self._loop: asyncio.AbstractEventLoop | None = None
        self._lock = threading.Lock()

    def _ensure(self) -> asyncio.AbstractEventLoop:
        with self._lock:
            if self._loop is None or self._loop.is_closed():
                loop = asyncio.new_event_loop()
                thread = threading.Thread(target=loop.run_forever, name="ilqs-broker", daemon=True)
                thread.start()
                self._loop = loop
            return self._loop

    def run(self, coro: Coroutine[Any, Any, T]) -> T:
        """Run ``coro`` on the bridge loop and return its result (or raise its error).

        Args:
            coro: The coroutine.

        Returns:
            Whatever the coroutine returns.
        """
        future = asyncio.run_coroutine_threadsafe(coro, self._ensure())
        return future.result(self.timeout)

    def close(self) -> None:
        """Stop the loop. A later ``run`` starts a fresh one."""
        with self._lock:
            if self._loop is not None and not self._loop.is_closed():
                self._loop.call_soon_threadsafe(self._loop.stop)
            self._loop = None
