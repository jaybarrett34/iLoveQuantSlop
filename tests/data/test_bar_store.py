"""BarStore: loads both raw formats, builds the continuous series, caches Parquet."""

from __future__ import annotations

import gzip
import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import polars as pl
import pytest

from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.settings import Settings
from ilqs.data.continuous import ContinuousBuilder, RollEvent
from ilqs.data.store import BarStore, DatabentoCsvSource, ProjectXJsonSource


class ExplodingBuilder(ContinuousBuilder):
    """Fails if asked to build, proving a load came from the cache."""

    def build(self, raw: pl.DataFrame) -> tuple[pl.DataFrame, list[RollEvent]]:
        raise AssertionError("cache was not used")


def _write_sources(root: Path) -> tuple[Path, Path]:
    csv_path = root / "data_upload" / "mnq_history_full.csv.gz"
    json_path = root / "data" / "mnq_2026_raw.json"
    csv_path.parent.mkdir(parents=True)
    json_path.parent.mkdir(parents=True)
    lines = ["t,o,h,l,c,v,instrument_id"]
    t0 = datetime(2025, 3, 10, 13, 30)  # naive UTC, 08:30 CDT
    for m in range(30):
        p = 20000 + m * 0.25
        lines.append(
            f"{(t0 + timedelta(minutes=m)):%Y-%m-%dT%H:%M:%S},{p},{p + 1},{p - 1},{p},10,6227"
        )
    with gzip.open(csv_path, "wt") as fh:
        fh.write("\n".join(lines) + "\n")
    t1 = datetime(2026, 8, 3, 13, 30, tzinfo=UTC)
    rows = [
        {
            "t": (t1 + timedelta(minutes=m)).isoformat(),
            "o": 28000.0,
            "h": 28001.0,
            "l": 27999.0,
            "c": 28000.0,
            "v": 5,
            "d": "2026-08-03",
            "k": 1,
        }
        for m in range(20)
    ]
    json_path.write_text(json.dumps({"CON.F.US.MNQ.U26": rows, "CON.F.US.MNQ.Z26": []}))
    return csv_path, json_path


def test_store_loads_both_formats_and_writes_parquet_cache(
    settings: Settings, tmp_path: Path
) -> None:
    data = tmp_path / "data"
    _write_sources(data)
    s = settings.model_copy(update={"data_dir": data})
    store = BarStore(s)
    frame = store.frame()
    assert frame.height == 50
    assert frame["ts"].dtype == pl.Datetime("us", "UTC")
    assert set(frame["instrument"].to_list()) == {"db:6227", "CON.F.US.MNQ.U26"}
    bars_path, rolls_path = store.cache_paths()
    assert bars_path.parent == s.cache_dir / "bars"
    assert bars_path.exists()
    assert rolls_path.exists()
    cached = BarStore(s, builder=ExplodingBuilder())
    assert cached.frame().equals(frame)
    assert [r.method for r in cached.rolls()] == ["gap"]


def test_store_queries_return_utc_bars_in_range(settings: Settings, tmp_path: Path) -> None:
    data = tmp_path / "data"
    _write_sources(data)
    store = BarStore(settings.model_copy(update={"data_dir": data}))
    start = datetime(2025, 3, 10, 13, 35, tzinfo=UTC)
    bars = store.bars(start, start + timedelta(minutes=5))
    assert [b.ts for b in bars] == [start + timedelta(minutes=k) for k in range(5)]
    assert store.sessions() == [date(2025, 3, 10), date(2026, 8, 3)]
    assert len(store.session(date(2025, 3, 10))) == 30


def test_store_without_any_source_raises_data_missing(settings: Settings) -> None:
    with pytest.raises(IlqsError) as e:
        BarStore(settings).frame()
    assert e.value.code is ErrorCode.E_DATA_MISSING


def test_sources_parse_timestamps_as_utc(tmp_path: Path) -> None:
    csv_path, json_path = _write_sources(tmp_path)
    db = DatabentoCsvSource(csv_path).load()
    px = ProjectXJsonSource(json_path).load()
    assert db["ts"][0] == datetime(2025, 3, 10, 13, 30, tzinfo=UTC)
    assert px["ts"][0] == datetime(2026, 8, 3, 13, 30, tzinfo=UTC)


@pytest.mark.needs_data
def test_real_extract_loads_continuous_and_caches(real_data_dir: Path, settings: Settings) -> None:
    s = settings.model_copy(update={"data_dir": real_data_dir})
    store = BarStore(s)
    frame = store.frame()
    assert store.cache_paths()[0].exists()
    assert frame["ts"].is_sorted()
    assert frame["ts"].is_unique().all()
    assert frame["ts"].min() < datetime(2021, 1, 5, tzinfo=UTC)
    assert frame["ts"].max() > datetime(2026, 10, 1, tzinfo=UTC)
    assert frame.height > 1_500_000
    rolls = store.rolls()
    assert len(rolls) >= 20
    assert [r.method for r in rolls].count("gap") == 1  # Databento end to ProjectX start
    # The extract holds only the front contract, so rolls use adjacent prints:
    # after adjustment the old contract's last close meets the new open within a
    # tick. Unadjusted they differ by the calendar spread (about 1 %, 100+ points).
    ts, o, c = frame["ts"], frame["o"], frame["c"]
    for roll in rolls:
        if roll.method == "adjacent":
            i = int(ts.search_sorted(roll.ts))
            assert abs(o[i] - c[i - 1]) <= 0.25, roll
    # Nothing on the 2026 side of the gap rescales the 2021 to 2025 history.
    gap = next(r for r in rolls if r.method == "gap")
    last_before = frame.filter(pl.col("ts") < gap.ts)["factor"][-1]
    assert last_before == 1.0
