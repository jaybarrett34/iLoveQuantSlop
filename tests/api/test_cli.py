"""The ``ilqs`` CLI (src/ilqs/cli.py): JSON lines on stdout, progress on stderr, artifacts."""

from __future__ import annotations

import json
from collections.abc import Iterator

import pytest
from typer.testing import CliRunner

from ilqs.cli import app
from ilqs.core.settings import REPO_ROOT, Settings, get_settings

RUNNER = CliRunner()


@pytest.fixture
def cli_settings(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> Iterator[Settings]:
    """Point the CLI's cached settings at the throwaway tree (no local data, so synthetic bars)."""
    for field in ("data_dir", "cache_dir", "artifacts_dir", "results_dir", "labels_dir", "log_dir"):
        monkeypatch.setenv(f"ILQS_{field.upper()}", str(getattr(settings, field)))
    monkeypatch.setenv("ILQS_STRATEGIES_DIR", str(REPO_ROOT / "strategies"))  # read only
    get_settings.cache_clear()
    yield get_settings()
    get_settings.cache_clear()


def lines(stdout: str) -> list[dict]:
    rows = [json.loads(x) for x in stdout.splitlines() if x.strip()]
    for r in rows:
        assert {"ts", "run_id", "event"} <= set(r)
    return rows


def test_montecarlo_prints_events_and_writes_artifacts(cli_settings):
    res = RUNNER.invoke(
        app, ["montecarlo", "--strategy", "trend_pullback", "--runs", "3", "--seed", "7"]
    )
    assert res.exit_code == 0, res.stderr
    rows = lines(res.stdout)
    assert rows[0]["event"] == "start"
    assert [r["event"] for r in rows][-2:] == ["summary", "artifacts"]
    assert rows[-2]["payload"]["runs"] == 3
    folder = cli_settings.artifacts_dir / rows[-1]["run_id"]
    assert (folder / "metrics.json").exists()
    assert "monte_carlo trend_pullback" in res.stderr


def test_backtest_unknown_strategy_emits_an_error_event(cli_settings):
    res = RUNNER.invoke(app, ["backtest", "--strategy", "nope", "--date", "2025-03-14"])
    assert res.exit_code == 1
    assert lines(res.stdout)[-1]["event"] == "error"


def test_bars_prints_one_line_per_bar(cli_settings):
    res = RUNNER.invoke(app, ["bars", "--date", "2025-03-14"])
    rows = lines(res.stdout)
    assert res.exit_code == 0
    assert sum(r["event"] == "bar" for r in rows) == 390
    assert rows[-1] == {**rows[-1], "event": "done", "bars": 390, "source": "SyntheticBarSource"}


def test_labels_export_writes_the_summary(cli_settings):
    res = RUNNER.invoke(app, ["labels", "export"])
    assert res.exit_code == 0
    assert lines(res.stdout)[0]["event"] == "labels_exported"
    assert (cli_settings.results_dir / "labels_summary.json").exists()


def test_report_check_passes_through_the_script_result(cli_settings, tmp_path):
    res = RUNNER.invoke(app, ["report", "check", str(tmp_path / "missing.pdf")])
    row = lines(res.stdout)[-1]
    assert row["event"] == "report_check"
    assert res.exit_code == row["exit_code"] != 0
