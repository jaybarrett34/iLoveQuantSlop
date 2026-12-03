"""Gemini API key pool: round-robin, 429 cooldown, auth-failure disabling.

Shared by the chat provider (``llm.providers.gemini``) and voice (``voice.gemini_voice``).

Adapted from Jay's VFJ (AI Career Coach) backend. Keys never leave this module except
to make a request; ``status()`` and logs show only a fingerprint (last four characters).
"""

from __future__ import annotations

import itertools
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import TypeVar

from ilqs.core.logging import get_logger

log = get_logger("llm.keypool")
T = TypeVar("T")


class NoHealthyKeyError(RuntimeError):
    """No key is usable: none configured, all disabled, or all cooling down."""

    def __init__(self, retry_in_s: float | None) -> None:
        self.retry_in_s = retry_in_s
        super().__init__(
            "No usable Gemini key (set GEMINI_API_KEYS)"
            if retry_in_s is None
            else f"All Gemini keys are rate-limited; retry in {int(retry_in_s) + 1}s"
        )


def status_of(err: BaseException) -> int | None:
    """HTTP status from an httpx error (or anything with ``status_code``/``response``)."""
    for attr in ("status_code", "code", "status"):
        v = getattr(err, attr, None)
        if isinstance(v, int):
            return v
    resp = getattr(err, "response", None)
    code = getattr(resp, "status_code", None)
    return code if isinstance(code, int) else None


@dataclass
class _Key:
    key: str
    id: str
    cool_until: float = 0.0
    disabled: bool = False


class KeyPool:
    """Rotates over ``keys``. ``call(fn)`` runs ``fn(key)`` and moves on after 429/401/403."""

    def __init__(
        self,
        keys: list[str],
        cooldown_s: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.cooldown_s = cooldown_s
        self._clock = clock
        self._keys = [
            _Key(k, f"key#{i + 1}(...{k[-4:]})") for i, k in enumerate(dict.fromkeys(keys))
        ]
        self._rr = itertools.count()
        self._lock = threading.Lock()

    def __len__(self) -> int:
        return len(self._keys)

    def _order(self) -> list[_Key]:
        n = len(self._keys)
        start = next(self._rr) % n if n else 0
        return [self._keys[(start + i) % n] for i in range(n)]

    def _usable(self, k: _Key) -> bool:
        return not k.disabled and k.cool_until <= self._clock()

    def _mark(self, k: _Key, code: int | None) -> None:
        with self._lock:
            if code == 429:
                k.cool_until = self._clock() + self.cooldown_s
            elif code in (401, 403):
                k.disabled = True

    def call(self, fn: Callable[[str], T]) -> T:
        """Run ``fn(key)`` on the next usable key; 429/401/403 try the next one."""
        if not self._keys:
            raise NoHealthyKeyError(None)
        with self._lock:
            order = self._order()
        last: BaseException | None = None
        for k in order:
            if not self._usable(k):
                continue
            try:
                return fn(k.key)
            except Exception as e:
                code = status_of(e)
                if code not in (429, 401, 403):
                    raise
                self._mark(k, code)
                last = e
                log.warning("gemini %s -> HTTP %s; trying the next key", k.id, code)
        raise NoHealthyKeyError(self._soonest()) from last

    def _soonest(self) -> float | None:
        live = [k for k in self._keys if not k.disabled]
        if not live:
            return None
        return max(0.0, min(k.cool_until for k in live) - self._clock())

    def status(self) -> list[dict[str, object]]:
        now = self._clock()
        return [
            {
                "id": k.id,
                "state": "disabled" if k.disabled else "cooling" if k.cool_until > now else "ok",
                "cools_in_s": max(0, int(k.cool_until - now)),
            }
            for k in self._keys
        ]
