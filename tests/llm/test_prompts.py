"""Prompt builders: structure checks (not giant exact strings) and lookahead guards."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from datetime import timedelta

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from llm_helpers import T0, hand_bars, make_window

from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.models import Bar, Direction, MarketCall, Window, WindowLabel
from ilqs.llm.prompts import (
    ROLE_SYSTEM,
    Framing,
    PromptStrategy,
    build_request,
    eligible_examples,
    frame_narrative,
    frame_table,
    render_window,
)

CLOCK = re.compile(r"\b\d{2}:\d{2}\b")


def _block(prompt: str, tag: str) -> str:
    m = re.search(rf"<{tag}[^>]*>\n?(.*?)\n?</{tag}>", prompt, re.DOTALL)
    assert m, f"no <{tag}> block"
    return m.group(1)


def _example(window: Window, horizon: int = 15) -> tuple[Window, WindowLabel]:
    label = WindowLabel(
        window_id=window.window_id, horizon_minutes=horizon, direction=Direction.UP, move_points=6.5
    )
    return window, label


@pytest.fixture
def window(window_from_bars: Callable[..., Window]) -> Window:
    return window_from_bars("prompts", 90)


@pytest.mark.parametrize("strategy", list(PromptStrategy))
def test_every_strategy_includes_market_call_schema_and_one_window(
    window: Window, strategy: PromptStrategy, bars_factory: Callable[..., list[Bar]]
) -> None:
    early = make_window(
        bars_factory(seed_name="early", n=30, start=T0 - timedelta(days=3)), window_id="early"
    )
    req = build_request(window, strategy, Framing.TABLE, examples=[_example(early)])
    schema = json.loads(_block(req.prompt, "schema"))
    assert set(schema["properties"]) == set(MarketCall.model_fields)
    assert req.prompt.count(f'<window id="{window.window_id}"') == 1
    assert req.schema_name == "MarketCall"
    assert req.tag == f"{strategy.value}/table"


def test_role_strategy_adds_persona_to_system_only(window: Window) -> None:
    role = build_request(window, PromptStrategy.ROLE)
    zero = build_request(window, PromptStrategy.ZERO_SHOT)
    assert ROLE_SYSTEM in role.system
    assert ROLE_SYSTEM not in zero.system
    assert role.prompt == zero.prompt


def test_cot_adds_reasoning_instructions(window: Window) -> None:
    assert "<instructions>" in build_request(window, PromptStrategy.COT).prompt
    assert "<instructions>" not in build_request(window, PromptStrategy.ZERO_SHOT).prompt


def test_table_shows_last_max_bars_ending_at_window_end(window: Window) -> None:
    rows = frame_table(window, max_bars=20).splitlines()
    assert rows[0] == "time,open,high,low,close,volume"
    assert len(rows) == 21
    last = window.bars[-1]
    assert rows[-1].split(",")[4] == f"{last.c:.2f}"
    assert rows[1].split(",")[4] == f"{window.bars[-20].c:.2f}"


def test_narrative_has_overall_line_plus_one_per_15_minutes(window: Window) -> None:
    lines = frame_narrative(window, max_bars=50).splitlines()
    assert lines[0].startswith("Overall:")
    assert len(lines) == 1 + 4  # 50 bars -> chunks of 15, 15, 15, 5


def test_narrative_change_matches_hand_computed_value() -> None:
    w = make_window(hand_bars([20000.0, 20004.0, 20002.5]))
    # first open 20000.00, last close 20002.50 -> +2.50 points; high 20005.00, low 19999.00
    overall = frame_narrative(w).splitlines()[0]
    assert "+2.50 points" in overall
    assert "between 19999.00 and 20005.00" in overall


def test_indicator_framing_lists_every_feature_and_no_bar_rows(window: Window) -> None:
    req = build_request(window, framing=Framing.INDICATORS)
    data = _block(req.prompt, "window")
    for name in window.features:
        assert re.search(rf"^{name} = ", data, re.MULTILINE)
    assert "time,open" not in data


def test_framings_differ_but_share_the_task(window: Window) -> None:
    prompts = {f: build_request(window, framing=f).prompt for f in Framing}
    assert len(set(prompts.values())) == 3
    tasks = {_block(p, "task") for p in prompts.values()}
    assert len(tasks) == 1


def test_few_shot_shows_examples_with_outcomes_before_the_window(
    window: Window, bars_factory: Callable[..., list[Bar]]
) -> None:
    early = make_window(
        bars_factory(seed_name="ex", n=40, start=T0 - timedelta(days=1)), window_id="ex-1"
    )
    req = build_request(window, PromptStrategy.FEW_SHOT, examples=[_example(early)])
    examples = _block(req.prompt, "examples")
    assert "<outcome>direction=up horizon_minutes=15 move_points=6.50</outcome>" in examples
    assert req.prompt.index("<examples>") < req.prompt.index(f'<window id="{window.window_id}"')


def test_few_shot_without_examples_is_config_error(window: Window) -> None:
    with pytest.raises(IlqsError) as info:
        build_request(window, PromptStrategy.FEW_SHOT)
    assert info.value.code is ErrorCode.E_CONFIG


def test_few_shot_example_resolving_after_window_end_is_lookahead(
    window: Window, bars_factory: Callable[..., list[Bar]]
) -> None:
    # Example ends 5 minutes before the window; its 15-minute outcome resolves after it.
    later = make_window(
        bars_factory(seed_name="late", n=10, start=window.end - timedelta(minutes=14)),
        window_id="late",
    )
    with pytest.raises(IlqsError) as info:
        build_request(window, PromptStrategy.FEW_SHOT, examples=[_example(later)])
    assert info.value.code is ErrorCode.E_LOOKAHEAD


def test_eligible_examples_keeps_only_resolved_and_other_windows(
    window: Window, bars_factory: Callable[..., list[Bar]]
) -> None:
    early = make_window(
        bars_factory(seed_name="e", n=10, start=T0 - timedelta(days=1)), window_id="early"
    )
    boundary = make_window(  # outcome resolves exactly at window.end: allowed
        bars_factory(seed_name="b", n=10, start=window.end - timedelta(minutes=24)),
        window_id="boundary",
    )
    unresolved = make_window(  # ends before window.end, but its outcome resolves after it
        bars_factory(seed_name="u", n=10, start=window.end - timedelta(minutes=14)),
        window_id="unresolved",
    )
    late = make_window(bars_factory(seed_name="l", n=10, start=window.end), window_id="late")
    pool = [
        _example(early),
        _example(boundary),
        _example(unresolved),
        _example(late),
        _example(window),
    ]
    assert [w.window_id for w, _ in eligible_examples(window, pool)] == ["early", "boundary"]


def test_window_holding_a_bar_after_end_is_refused(window: Window) -> None:
    tampered = window.model_copy(update={"end": window.bars[-2].ts})
    with pytest.raises(IlqsError) as info:
        build_request(tampered)
    assert info.value.code is ErrorCode.E_LOOKAHEAD


def test_masked_prompt_hides_clock_date_and_window_id(window: Window) -> None:
    for framing in Framing:
        prompt = build_request(window, framing=framing, mask_time=True).prompt
        assert not CLOCK.search(prompt)
        assert "2025" not in prompt
        assert window.window_id not in prompt
    assert "t-0," in frame_table(window, mask_time=True)


@settings(max_examples=40, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(
    cut=st.integers(min_value=1, max_value=120),
    max_bars=st.integers(min_value=1, max_value=90),
    framing=st.sampled_from(list(Framing)),
)
def test_rendered_times_never_pass_window_end(
    bars_factory: Callable[..., list[Bar]], cut: int, max_bars: int, framing: Framing
) -> None:
    bars = bars_factory(seed_name="prop", n=120)[:cut]
    w = make_window(bars)
    end_clock = (w.end - timedelta(hours=5)).strftime("%H:%M")  # 2025-03-14 is CDT (UTC-5)
    block = _block(render_window(w, framing, max_bars), "window")
    times = CLOCK.findall(block)
    assert times, "every framing shows at least one clock time"
    assert max(times) == end_clock
