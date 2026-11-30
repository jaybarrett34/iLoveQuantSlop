"""The market-call prompt builder the runner uses, over the llm package's templates.

The prompt text belongs to ``ilqs.llm.prompts``. This class only supplies what
an experiment knows and a template does not: the label horizon, how many bars
to show, and, for few-shot prompts, which labelled examples are allowed.

Report:
    Few-shot examples are drawn from the experiment's own labelled windows, and
    only those whose outcome ended at or before the window being asked about
    (``eligible_examples``), so no example leaks the future. The first windows
    in time may have no eligible example; their few-shot call is recorded as a
    failure (``E_CONFIG``), not silently dropped.
"""

from __future__ import annotations

from collections.abc import Sequence

from ilqs.core.models import LLMRequest, Window, WindowLabel
from ilqs.llm.prompts import PromptStrategy, build_request, eligible_examples


class MarketCallPrompts:
    """Builds the ``MarketCall`` request for (window, strategy, framing).

    Args:
        pool: Labelled windows few-shot examples may come from.
        horizon_minutes: Forecast horizon stated in the task (the label horizon).
        n_examples: Few-shot examples per prompt, the most recent eligible ones.
        max_bars: Most recent bars shown.
    """

    def __init__(
        self,
        pool: Sequence[tuple[Window, WindowLabel]],
        *,
        horizon_minutes: int,
        n_examples: int = 3,
        max_bars: int = 60,
    ) -> None:
        self.pool = sorted(pool, key=lambda p: p[0].end)
        self.horizon_minutes = horizon_minutes
        self.n_examples = n_examples
        self.max_bars = max_bars

    def examples_for(self, window: Window) -> list[tuple[Window, WindowLabel]]:
        """The most recent pool examples whose outcome ended by ``window.end``."""
        return eligible_examples(window, self.pool)[-self.n_examples :]

    def __call__(self, window: Window, strategy: str, framing: str) -> LLMRequest:
        """The request; raises ``IlqsError`` when few-shot has no eligible example."""
        few = PromptStrategy(strategy) is PromptStrategy.FEW_SHOT
        return build_request(
            window,
            strategy,
            framing,
            examples=self.examples_for(window) if few else (),
            horizon_minutes=self.horizon_minutes,
            max_bars=self.max_bars,
        )
