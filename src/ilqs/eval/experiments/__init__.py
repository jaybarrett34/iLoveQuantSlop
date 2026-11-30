"""The five headline tests and the side tests, one module per test.

Each test is a pure function of already-selected ``CallRecord`` rows (see
``select``) and the window labels. It returns a Pydantic result with n,
estimates, intervals, a p-value and a one-sentence ``interpretation`` produced
by a fixed template. Nothing here calls a model or touches the disk.

Design credit: the paired coin, the fixed horizon and scoring net of 2.77 ticks
come from trade-tape research note 107 ("Scoring the read against a coin");
contamination, self-consistency, framing and calibration are experiments E1 to
E4 of trade-tape research note 10 ("LLM as analyst").

Report:
    Results section. ``net_skill`` (does the call beat a coin after costs?),
    ``calibration`` (does 70% mean 70%?), ``consistency`` (does the model agree
    with itself on identical input?), ``framing`` (does the call change when
    only the presentation changes?), ``contamination`` (is the model better on
    data it may have seen in training?), plus ``volatility`` and ``strategies``
    side tests. Each feeds ``artifacts/<run_id>/<test>.json`` and one panel in
    ``results/<name>.json``.
"""

from ilqs.eval.experiments.calibration import CalibrationResult, calibration
from ilqs.eval.experiments.call_stats import CallStats, call_stats
from ilqs.eval.experiments.common import coin_direction, mcnemar_flags, one_per_window, select
from ilqs.eval.experiments.consistency import ConsistencyResult, self_consistency
from ilqs.eval.experiments.contamination import (
    ContaminationResult,
    ModelContamination,
    ProbeScore,
    contamination,
)
from ilqs.eval.experiments.framing import FramingPair, FramingResult, framing
from ilqs.eval.experiments.net_skill import NetSkillResult, net_skill
from ilqs.eval.experiments.strategies import (
    StrategyComparisonResult,
    StrategyRow,
    strategy_comparison,
)
from ilqs.eval.experiments.volatility import VolatilityResult, VolSource, volatility_side

__all__ = [
    "CalibrationResult",
    "CallStats",
    "ConsistencyResult",
    "ContaminationResult",
    "FramingPair",
    "FramingResult",
    "ModelContamination",
    "NetSkillResult",
    "ProbeScore",
    "StrategyComparisonResult",
    "StrategyRow",
    "VolSource",
    "VolatilityResult",
    "calibration",
    "call_stats",
    "coin_direction",
    "contamination",
    "framing",
    "mcnemar_flags",
    "net_skill",
    "one_per_window",
    "select",
    "self_consistency",
    "strategy_comparison",
    "volatility_side",
]
