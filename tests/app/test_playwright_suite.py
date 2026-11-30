"""Runs the Electron UI suite (``cd app && npm test``) from pytest.

``pytest -m slow`` (or ``ILQS_RUN_UI=1``) runs it; a plain ``pytest`` run skips it so
the default suite stays fast. Needs Node and ``npm install`` in ``app/``.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[2] / "app"
REPORT = APP / "test-results" / "report.json"


def _selected(config: pytest.Config) -> bool:
    return "slow" in (config.getoption("markexpr") or "") or os.environ.get("ILQS_RUN_UI") == "1"


@pytest.mark.slow
def test_playwright_suite_passes(request: pytest.FixtureRequest) -> None:
    """Every Playwright test passes and at least one ran."""
    if not _selected(request.config):
        pytest.skip("UI suite runs with -m slow or ILQS_RUN_UI=1")
    npm = shutil.which("npm")
    if npm is None or not (APP / "node_modules").is_dir():
        pytest.skip("node/npm or app/node_modules not available")
    REPORT.unlink(missing_ok=True)
    proc = subprocess.run(
        [npm, "test"], cwd=APP, capture_output=True, text=True, timeout=1200, check=False
    )
    tail = (proc.stdout + proc.stderr)[-4000:]
    assert proc.returncode == 0, tail
    stats = json.loads(REPORT.read_text())["stats"]
    assert stats["unexpected"] == 0, tail
    assert stats["expected"] > 0, tail
