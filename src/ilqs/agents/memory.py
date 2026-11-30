"""Lesson memory for the trade reviewer: a small SQLite table of past lessons.

Each reviewed trade stores its lesson with a few categorical features (side,
outcome, exit reason, time-of-day bucket, pre-entry trend) and the setup text.
A later review asks for the lessons of the most similar earlier trades.
Similarity is deterministic: one point per matching feature plus twice the
word overlap (Jaccard) of the setup texts; ties go to the newest lesson.

Report:
    Agent memory (M5): long-term memory as a plain table, retrieved by a
    transparent similarity score rather than an opaque embedding. Stored in
    ``cache/memory.sqlite``.
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Sequence
from contextlib import closing
from datetime import time
from pathlib import Path
from typing import Literal

from ilqs.core.models import Bar, Frozen, Trade
from ilqs.core.settings import Settings
from ilqs.core.timeutil import to_ct

MEMORY_FILE = "memory.sqlite"
_WORD = re.compile(r"[a-z][a-z0-9]+")
_STOPWORDS = frozenset({"the", "and", "was", "with", "into", "from", "that", "this", "for", "at"})
TREND_SHARE = 0.25  # net move must exceed this share of the pre-entry range to count as a trend

_SCHEMA = """
CREATE TABLE IF NOT EXISTS lessons (
    trade_id TEXT PRIMARY KEY,
    features TEXT NOT NULL,
    setup TEXT NOT NULL,
    lesson TEXT NOT NULL,
    seq INTEGER NOT NULL
)
"""


class LessonFeatures(Frozen):
    """What makes two trades comparable."""

    side: str
    outcome: Literal["win", "loss", "scratch"]
    exit_reason: str
    time_bucket: Literal["open", "midday", "close", "globex"]
    pre_trend: Literal["up", "down", "flat"]


class StoredLesson(Frozen):
    """A lesson from memory, with its similarity to the query."""

    trade_id: str
    lesson: str
    setup: str
    features: LessonFeatures
    score: float = 0.0


def time_bucket(trade: Trade) -> Literal["open", "midday", "close", "globex"]:
    """RTH first hour, midday, last 90 minutes, or Globex, by entry time in CT."""
    t = to_ct(trade.entry_ts).time()
    if time(8, 30) <= t < time(9, 30):
        return "open"
    if time(9, 30) <= t < time(13, 30):
        return "midday"
    if time(13, 30) <= t < time(15, 15):
        return "close"
    return "globex"


def pre_trend(bars_before: Sequence[Bar]) -> Literal["up", "down", "flat"]:
    """Direction of the bars before entry: net move against the share of their range."""
    if not bars_before:
        return "flat"
    hi, lo = max(b.h for b in bars_before), min(b.l for b in bars_before)
    move = bars_before[-1].c - bars_before[0].o
    if hi <= lo or abs(move) < TREND_SHARE * (hi - lo):
        return "flat"
    return "up" if move > 0 else "down"


def features_for(trade: Trade, bars_before: Sequence[Bar]) -> LessonFeatures:
    """Features of ``trade`` given the bars that closed before its entry."""
    outcome: Literal["win", "loss", "scratch"] = (
        "win" if trade.pnl_usd > 0 else "loss" if trade.pnl_usd < 0 else "scratch"
    )
    return LessonFeatures(
        side=str(trade.side),
        outcome=outcome,
        exit_reason=str(trade.exit_reason),
        time_bucket=time_bucket(trade),
        pre_trend=pre_trend(bars_before),
    )


def _words(text: str) -> frozenset[str]:
    return frozenset(w for w in _WORD.findall(text.lower()) if w not in _STOPWORDS)


def similarity(a: LessonFeatures, b: LessonFeatures, setup_a: str = "", setup_b: str = "") -> float:
    """Matching features (0 to 5) plus twice the setup-word Jaccard (0 to 2)."""
    da, db = a.model_dump(), b.model_dump()
    matches = sum(da[k] == db[k] for k in da)
    wa, wb = _words(setup_a), _words(setup_b)
    jaccard = len(wa & wb) / len(wa | wb) if wa | wb else 0.0
    return matches + 2.0 * jaccard


class LessonMemory:
    """SQLite-backed lesson store.

    Args:
        path: Database file; created on first use.
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db, db:
            db.execute(_SCHEMA)

    @classmethod
    def from_settings(cls, settings: Settings) -> LessonMemory:
        """The memory at ``settings.cache_dir / memory.sqlite``."""
        return cls(settings.cache_dir / MEMORY_FILE)

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.path)

    def add(self, trade_id: str, features: LessonFeatures, setup: str, lesson: str) -> None:
        """Store (or replace) the lesson for ``trade_id``; replacing makes it the newest."""
        with closing(self._connect()) as db, db:
            (seq,) = db.execute("SELECT COALESCE(MAX(seq), 0) + 1 FROM lessons").fetchone()
            db.execute(
                "INSERT OR REPLACE INTO lessons VALUES (?, ?, ?, ?, ?)",
                (trade_id, features.model_dump_json(), setup, lesson, seq),
            )

    def all(self) -> list[StoredLesson]:
        """Every stored lesson, newest first."""
        with closing(self._connect()) as db:
            rows = db.execute(
                "SELECT trade_id, features, setup, lesson FROM lessons ORDER BY seq DESC"
            ).fetchall()
        return [
            StoredLesson(
                trade_id=r[0],
                features=LessonFeatures.model_validate(json.loads(r[1])),
                setup=r[2],
                lesson=r[3],
            )
            for r in rows
        ]

    def similar(
        self,
        features: LessonFeatures,
        setup: str = "",
        k: int = 3,
        exclude: str | None = None,
        min_score: float = 3.0,
    ) -> list[StoredLesson]:
        """Up to ``k`` lessons most similar to the query, best first.

        Args:
            features: The new trade's features.
            setup: Text describing the new setup (optional).
            k: How many to return.
            exclude: A trade id to leave out (the trade being reviewed).
            min_score: Lessons scoring below this are not returned.

        Returns:
            Lessons with their ``score``; ties keep newest first.
        """
        scored = [
            s.model_copy(update={"score": similarity(features, s.features, setup, s.setup)})
            for s in self.all()
            if s.trade_id != exclude
        ]
        kept = [s for s in scored if s.score >= min_score]
        return sorted(kept, key=lambda s: -s.score)[:k]
