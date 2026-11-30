"""SQLite response cache and the provider wrapper that uses it.

Report:
    Every model answer is stored, keyed by a hash of exactly what was asked
    (provider, model, system text, prompt, schema, temperature). Re-running an
    experiment reads the same answers back, so results are reproducible and the
    demo can run offline. Lives at ``cache/llm.sqlite``.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from pathlib import Path

from ilqs.core.errors import ErrorCode
from ilqs.core.models import LLMRequest, LLMResult, LLMStatus
from ilqs.llm.base import LLMProvider
from ilqs.llm.wrappers import ProviderWrapper

#: Statuses that describe what the model said (worth replaying). Transport
#: failures are transient and are never cached.
CACHEABLE = frozenset({LLMStatus.OK, LLMStatus.PARSE_ERROR})

OFFLINE_DETAIL = "offline: not cached"


def cache_key(provider: str, model: str, req: LLMRequest) -> str:
    """sha256 over the fields that determine a model's answer.

    Args:
        provider: Provider name, e.g. ``claude``.
        model: Model id.
        req: The request; system, prompt, schema_name and temperature are hashed.

    Returns:
        Hex digest.
    """
    parts = [provider, model, req.system, req.prompt, req.schema_name, req.temperature]
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()


class ResponseCache:
    """Key-value store of ``LLMResult`` rows in one SQLite file. Thread safe.

    Args:
        path: SQLite file; parent folders are created.

    Report:
        The record of every model call (with tokens and latency) used to rebuild
        any run without calling the model again.
    """

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute("CREATE TABLE IF NOT EXISTS responses (key TEXT PRIMARY KEY, result TEXT)")
        self._db.commit()

    def get(self, key: str) -> LLMResult | None:
        """Stored result for ``key``, or None."""
        with self._lock:
            row = self._db.execute("SELECT result FROM responses WHERE key = ?", (key,)).fetchone()
        return LLMResult.model_validate_json(row[0]) if row else None

    def put(self, key: str, result: LLMResult) -> None:
        """Store or replace the result for ``key``."""
        with self._lock:
            self._db.execute(
                "INSERT OR REPLACE INTO responses (key, result) VALUES (?, ?)",
                (key, result.model_dump_json()),
            )
            self._db.commit()

    def __len__(self) -> int:
        with self._lock:
            return int(self._db.execute("SELECT COUNT(*) FROM responses").fetchone()[0])

    def close(self) -> None:
        """Close the database connection."""
        with self._lock:
            self._db.close()


class CachedProvider(ProviderWrapper):
    """Serves repeated requests from a ``ResponseCache``.

    Args:
        inner: Provider to call on a miss.
        cache: The cache.
        offline: When True, never call ``inner``; a miss returns a PROVIDER_ERROR
            result with detail ``offline: not cached``.

    Report:
        Offline mode for the demo: the app shows only answers recorded earlier.
    """

    def __init__(self, inner: LLMProvider, cache: ResponseCache, offline: bool = False) -> None:
        super().__init__(inner)
        self.cache = cache
        self.offline = offline

    def complete(self, req: LLMRequest) -> LLMResult:
        key = cache_key(self.name, self.model, req)
        hit = self.cache.get(key)
        if hit is not None:
            return hit.model_copy(update={"cached": True})
        if self.offline:
            return LLMResult(
                provider=self.name,
                model=self.model,
                status=LLMStatus.PROVIDER_ERROR,
                error_code=str(ErrorCode.E_PROVIDER_ERROR),
                error_detail=OFFLINE_DETAIL,
            )
        result = self.inner.complete(req)
        if result.status in CACHEABLE:
            self.cache.put(key, result)
        return result
