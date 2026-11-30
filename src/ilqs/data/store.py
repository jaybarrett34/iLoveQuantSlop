"""Local MNQ bar store: Databento CSV plus ProjectX JSON, continuous, cached as Parquet."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from datetime import date, datetime
from pathlib import Path
from typing import Protocol

import polars as pl

from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.logging import get_logger
from ilqs.core.models import Bar
from ilqs.core.settings import Settings, get_settings
from ilqs.core.timeutil import utc
from ilqs.data.continuous import ContinuousBuilder, RollEvent
from ilqs.data.frame import BarFrame
from ilqs.data.sessions import PHASE_RTH, Session, session_date_expr

RAW_SCHEMA = {
    "ts": pl.Datetime("us", "UTC"),
    "o": pl.Float64,
    "h": pl.Float64,
    "l": pl.Float64,
    "c": pl.Float64,
    "v": pl.Float64,
    "instrument": pl.Utf8,
}
CACHE_VERSION = "2"

_log = get_logger("data.store")


class RawSource(Protocol):
    """A file of raw per-contract 1-minute bars."""

    path: Path

    def load(self) -> pl.DataFrame:
        """Columns per ``RAW_SCHEMA``."""
        ...


def _fingerprint(path: Path) -> str:
    st = path.stat()
    return f"{path.name}:{st.st_size}:{int(st.st_mtime)}"


class DatabentoCsvSource:
    """Databento ohlcv-1m CSV (``t,o,h,l,c,v,instrument_id``, naive UTC), optionally gzipped."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> pl.DataFrame:
        """Parse the CSV into ``RAW_SCHEMA``."""
        df = pl.read_csv(self.path, schema_overrides={"instrument_id": pl.Utf8})
        return df.select(
            ts=pl.col("t")
            .str.to_datetime("%Y-%m-%dT%H:%M:%S", time_unit="us")
            .dt.replace_time_zone("UTC"),
            o=pl.col("o").cast(pl.Float64),
            h=pl.col("h").cast(pl.Float64),
            l=pl.col("l").cast(pl.Float64),
            c=pl.col("c").cast(pl.Float64),
            v=pl.col("v").cast(pl.Float64),
            instrument=pl.lit("db:") + pl.col("instrument_id"),
        )


class ProjectXJsonSource:
    """ProjectX retrieveBars dump: ``{contract_id: [{t,o,h,l,c,v,...}, ...]}``."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> pl.DataFrame:
        """Parse the JSON into ``RAW_SCHEMA``."""
        data = json.loads(self.path.read_text())
        frames = []
        for contract, rows in data.items():
            if not rows:
                continue
            frames.append(
                pl.DataFrame(
                    {
                        "t": [r["t"] for r in rows],
                        "o": [r["o"] for r in rows],
                        "h": [r["h"] for r in rows],
                        "l": [r["l"] for r in rows],
                        "c": [r["c"] for r in rows],
                        "v": [r.get("v", 0) for r in rows],
                    }
                ).with_columns(instrument=pl.lit(str(contract)))
            )
        if not frames:
            return pl.DataFrame(schema=RAW_SCHEMA)
        df = pl.concat(frames)
        return df.select(
            ts=pl.col("t")
            .str.to_datetime(time_unit="us", time_zone="UTC")
            .dt.convert_time_zone("UTC"),
            o=pl.col("o").cast(pl.Float64),
            h=pl.col("h").cast(pl.Float64),
            l=pl.col("l").cast(pl.Float64),
            c=pl.col("c").cast(pl.Float64),
            v=pl.col("v").cast(pl.Float64),
            instrument=pl.col("instrument"),
        )


class BarStore:
    """Continuous front-month MNQ 1-minute bars from the local extract.

    Reads the Databento history (2021 to 2025) and the ProjectX 2026 dump,
    builds one continuous series (``ContinuousBuilder``), and caches it as
    Parquet under ``settings.cache_dir/bars``. The cache key includes each
    source's size and mtime, so editing a source rebuilds it.

    Args:
        settings: Paths; defaults to ``get_settings()``.
        sources: Override the raw sources (tests use small files).
        builder: Override the continuous builder.

    Report:
        The single place historical prices come from. Every backtest, window
        sample and chart replay reads bars through this class, so all of them
        see the same roll handling and the same timestamps (UTC, bar open).
    """

    def __init__(
        self,
        settings: Settings | None = None,
        *,
        sources: Sequence[RawSource] | None = None,
        builder: ContinuousBuilder | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.sources = list(sources) if sources is not None else self._default_sources()
        self.builder = builder or ContinuousBuilder()
        self._frame: pl.DataFrame | None = None
        self._rolls: list[RollEvent] | None = None

    def _default_sources(self) -> list[RawSource]:
        d = self.settings.data_dir
        return [
            DatabentoCsvSource(d / "data_upload" / "mnq_history_full.csv.gz"),
            ProjectXJsonSource(d / "data" / "mnq_2026_raw.json"),
        ]

    # ── loading and cache ───────────────────────────────────────────────────

    def _present(self) -> list[RawSource]:
        present = [s for s in self.sources if s.path.exists()]
        if not present:
            raise IlqsError(
                ErrorCode.E_DATA_MISSING,
                "no bar source files found",
                paths=[str(s.path) for s in self.sources],
            )
        return present

    def cache_paths(self) -> tuple[Path, Path]:
        """(Parquet bars, JSON rolls) for the current sources."""
        key = "|".join([CACHE_VERSION, *(_fingerprint(s.path) for s in self._present())])
        digest = hashlib.sha256(key.encode()).hexdigest()[:16]
        root = self.settings.cache_dir / "bars"
        return root / f"mnq_1m_{digest}.parquet", root / f"mnq_1m_{digest}.rolls.json"

    def _load(self) -> tuple[pl.DataFrame, list[RollEvent]]:
        if self._frame is not None and self._rolls is not None:
            return self._frame, self._rolls
        bars_path, rolls_path = self.cache_paths()
        if bars_path.exists() and rolls_path.exists():
            frame = pl.read_parquet(bars_path)
            rolls = [RollEvent.from_json(r) for r in json.loads(rolls_path.read_text())]
        else:
            raw = pl.concat([s.load() for s in self._present()]).sort("ts")
            frame, rolls = self.builder.build(raw)
            bars_path.parent.mkdir(parents=True, exist_ok=True)
            frame.write_parquet(bars_path)
            rolls_path.write_text(json.dumps([r.to_json() for r in rolls], indent=1))
            _log.info("built continuous bars", rows=frame.height, rolls=len(rolls))
        self._frame, self._rolls = frame, rolls
        return frame, rolls

    # ── queries ─────────────────────────────────────────────────────────────

    def frame(self) -> pl.DataFrame:
        """The whole continuous series (``ts o h l c v instrument factor``)."""
        return self._load()[0]

    def rolls(self) -> list[RollEvent]:
        """Rolls applied, oldest first."""
        return self._load()[1]

    def between(self, start: datetime, end: datetime) -> pl.DataFrame:
        """Rows with ``start <= ts < end``."""
        lo, hi = utc(start), utc(end)
        return self.frame().filter((pl.col("ts") >= lo) & (pl.col("ts") < hi))

    def bars(self, start: datetime, end: datetime) -> list[Bar]:
        """``core.interfaces.BarSource``: 1-minute bars with ``start <= ts < end``."""
        return self.bar_frame(start, end).to_bars()

    def bar_frame(self, start: datetime, end: datetime) -> BarFrame:
        """Same range as ``bars`` but columnar (no per-bar objects)."""
        return BarFrame.from_polars(self.between(start, end))

    def session(self, day: date, rth_only: bool = True) -> list[Bar]:
        """One trading day's bars; only 08:30 to 15:00 CT when ``rth_only``."""
        if rth_only:
            return self.bars(*Session.rth_bounds(day))
        df = self.frame().filter(session_date_expr(pl.col("ts")) == day)
        return BarFrame.from_polars(df).to_bars()

    def sessions(self) -> list[date]:
        """Trading days that have at least one RTH bar."""
        bf = BarFrame.from_polars(self.frame())
        cal = bf.calendar
        ids = sorted(set(cal.session_id[cal.phase == PHASE_RTH].tolist()))
        return [date.fromordinal(int(i)) for i in ids]
