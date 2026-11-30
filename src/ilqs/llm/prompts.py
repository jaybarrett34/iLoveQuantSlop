"""Prompt builders: one ``Window`` in, one ``LLMRequest`` out. Pure functions.

Four prompting strategies (``zero_shot``, ``few_shot``, ``cot``, ``role``) and
three framings of the same data (``table``, ``narrative``, ``indicators``).
Every prompt wraps the data in XML-style delimiters and includes the JSON schema
of the expected answer.

No lookahead: the builder refuses a window holding a bar after ``window.end``,
and refuses a few-shot example whose outcome ends after ``window.end``
(``E_LOOKAHEAD``). Use ``eligible_examples`` to filter a pool first.

Report:
    Prompt engineering (strategies) and the framing test. The framing test asks
    whether the model's call changes when the same bars are shown as a table, as
    prose, or as indicator values only. If the model really reads the market,
    the framing should not matter.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import datetime, timedelta
from enum import StrEnum

from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.models import Bar, LLMRequest, Window, WindowLabel
from ilqs.core.timeutil import to_ct
from ilqs.llm.base import json_schema


class PromptStrategy(StrEnum):
    ZERO_SHOT = "zero_shot"
    FEW_SHOT = "few_shot"
    COT = "cot"
    ROLE = "role"


class Framing(StrEnum):
    TABLE = "table"
    NARRATIVE = "narrative"
    INDICATORS = "indicators"


Example = tuple[Window, WindowLabel]

BASE_SYSTEM = (
    "You analyze 1-minute bars of MNQ (CME micro Nasdaq-100 futures). Use only the data "
    "inside the <window> tags. Reply with exactly one JSON object that matches the schema "
    "inside the <schema> tags, and nothing else."
)
ROLE_SYSTEM = (
    "You are a veteran index-futures tape reader with fifteen years of experience trading "
    "NQ and MNQ intraday. You are disciplined, you say flat when there is no edge, and your "
    "confidence reflects how often calls like yours are right."
)
COT_INSTRUCTION = (
    "Think step by step before answering: trend, momentum, location versus key levels, then "
    "the call. Put that reasoning, briefly, in the rationale field, then set direction and "
    "confidence."
)
NARRATIVE_CHUNK_MIN = 15


# ── number and time formatting ──────────────────────────────────────────────


def fmt_num(v: float) -> str:
    """Two decimals for prices and indicators, five for small values such as returns."""
    return f"{v:.2f}" if abs(v) >= 1 else f"{v:.5f}"


def _clock(ts: datetime, end: datetime, mask_time: bool) -> str:
    if mask_time:
        return f"t-{int((end - ts) / timedelta(minutes=1))}"
    return to_ct(ts).strftime("%H:%M")


# ── lookahead guards ────────────────────────────────────────────────────────


def assert_no_lookahead(window: Window) -> None:
    """Raise ``E_LOOKAHEAD`` if any bar opens after ``window.end``."""
    late = [b.ts for b in window.bars if b.ts > window.end]
    if late:
        raise IlqsError(
            ErrorCode.E_LOOKAHEAD,
            "bar after window end",
            window=window.window_id,
            first_late=late[0].isoformat(),
        )


def _outcome_end(example: Example) -> datetime:
    w, label = example
    return w.end + timedelta(minutes=label.horizon_minutes)


def eligible_examples(window: Window, pool: Sequence[Example]) -> list[Example]:
    """Examples from ``pool`` whose outcome was fully known by ``window.end``."""
    return [
        ex for ex in pool if _outcome_end(ex) <= window.end and ex[0].window_id != window.window_id
    ]


# ── framings ────────────────────────────────────────────────────────────────


def _recent(window: Window, max_bars: int) -> tuple[Bar, ...]:
    return window.bars[-max_bars:]


def frame_table(window: Window, max_bars: int = 60, mask_time: bool = False) -> str:
    """Bars as CSV rows: time (CT), open, high, low, close, volume."""
    rows = ["time,open,high,low,close,volume"]
    for b in _recent(window, max_bars):
        cells = [_clock(b.ts, window.end, mask_time), *map(fmt_num, (b.o, b.h, b.l, b.c))]
        rows.append(",".join([*cells, str(int(b.v))]))
    return "\n".join(rows)


def _describe(bars: Sequence[Bar], end: datetime, mask_time: bool) -> str:
    first, last = bars[0], bars[-1]
    hi, lo = max(b.h for b in bars), min(b.l for b in bars)
    change = last.c - first.o
    return (
        f"From {_clock(first.ts, end, mask_time)} to {_clock(last.ts, end, mask_time)} price "
        f"opened at {fmt_num(first.o)}, traded between {fmt_num(lo)} and {fmt_num(hi)}, and "
        f"closed at {fmt_num(last.c)} ({'+' if change >= 0 else ''}{fmt_num(change)} points)."
    )


def narrative_chunks(window: Window, max_bars: int = 60) -> list[tuple[Bar, ...]]:
    """The shown bars split into the 15-minute chunks the narrative describes."""
    bars = _recent(window, max_bars)
    return [bars[i : i + NARRATIVE_CHUNK_MIN] for i in range(0, len(bars), NARRATIVE_CHUNK_MIN)]


def frame_narrative(window: Window, max_bars: int = 60, mask_time: bool = False) -> str:
    """Bars as prose: one sentence for the whole span, then one per 15-minute chunk."""
    bars = _recent(window, max_bars)
    if not bars:
        return "No bars."
    lines = [f"Overall: {_describe(bars, window.end, mask_time)}"]
    lines += [_describe(c, window.end, mask_time) for c in narrative_chunks(window, max_bars)]
    return "\n".join(lines)


def frame_indicators(window: Window, max_bars: int = 60, mask_time: bool = False) -> str:
    """Last bar plus every precomputed feature, one per line, sorted by name."""
    if not window.bars:
        return "No bars."
    last = window.bars[-1]
    lines = [
        f"last_bar_time = {_clock(last.ts, window.end, mask_time)}",
        f"last_close = {fmt_num(last.c)}",
    ]
    lines += [f"{k} = {fmt_num(v)}" for k, v in sorted(window.features.items())]
    return "\n".join(lines)


FRAMERS = {
    Framing.TABLE: frame_table,
    Framing.NARRATIVE: frame_narrative,
    Framing.INDICATORS: frame_indicators,
}


def render_window(
    window: Window, framing: Framing | str, max_bars: int = 60, mask_time: bool = False
) -> str:
    """The delimited data block for one window under one framing."""
    assert_no_lookahead(window)
    framed = FRAMERS[Framing(framing)](window, max_bars, mask_time)
    end = "masked" if mask_time else to_ct(window.end).strftime("%Y-%m-%d %H:%M CT")
    wid = "masked" if mask_time else window.window_id  # ids may embed the date
    return (
        f'<window id="{wid}" instrument="{window.instrument}" end="{end}" '
        f'framing="{Framing(framing).value}">\n{framed}\n</window>'
    )


# ── request builder ─────────────────────────────────────────────────────────


def _render_example(i: int, ex: Example, framing: Framing, max_bars: int, mask_time: bool) -> str:
    w, label = ex
    outcome = (
        f"<outcome>direction={label.direction.value} horizon_minutes={label.horizon_minutes} "
        f"move_points={fmt_num(label.move_points)}</outcome>"
    )
    shown = render_window(w, framing, max_bars, mask_time)
    return f'<example n="{i}">\n{shown}\n{outcome}\n</example>'


def build_request(
    window: Window,
    strategy: PromptStrategy | str = PromptStrategy.ZERO_SHOT,
    framing: Framing | str = Framing.TABLE,
    examples: Sequence[Example] = (),
    schema_name: str = "MarketCall",
    horizon_minutes: int = 15,
    max_bars: int = 60,
    mask_time: bool = False,
    temperature: float | None = None,
) -> LLMRequest:
    """Build the full request for one window.

    Args:
        window: The decision point. Must hold no bar after ``window.end``.
        strategy: zero_shot, few_shot, cot or role.
        framing: table, narrative or indicators.
        examples: Labeled dev examples, used only by few_shot. Each outcome must
            end at or before ``window.end``; filter with ``eligible_examples``.
        schema_name: Answer schema, a key of ``ilqs.llm.base.SCHEMAS``.
        horizon_minutes: Forecast horizon stated in the task.
        max_bars: How many of the most recent bars to show.
        mask_time: Replace clock times with ``t-N`` and hide the date (contamination probe).
        temperature: Passed through to the request.

    Returns:
        An ``LLMRequest`` tagged ``<strategy>/<framing>``.

    Raises:
        IlqsError: ``E_LOOKAHEAD`` on a late bar or a late example; ``E_CONFIG``
            when few_shot gets no examples.
    """
    strat, frame = PromptStrategy(strategy), Framing(framing)
    system = f"{ROLE_SYSTEM} {BASE_SYSTEM}" if strat is PromptStrategy.ROLE else BASE_SYSTEM
    parts = [
        f"<task>Call the direction of MNQ over the {horizon_minutes} minutes after the last "
        f"bar: up, down or flat, with a confidence from 0 to 1. Set horizon_minutes to "
        f"{horizon_minutes}.</task>",
        f"<schema>\n{json.dumps(json_schema(schema_name), sort_keys=True)}\n</schema>",
    ]
    if strat is PromptStrategy.FEW_SHOT:
        if not examples:
            raise IlqsError(ErrorCode.E_CONFIG, "few_shot needs at least one example")
        late = [ex[0].window_id for ex in examples if _outcome_end(ex) > window.end]
        if late:
            raise IlqsError(
                ErrorCode.E_LOOKAHEAD,
                "example outcome after window end",
                window=window.window_id,
                examples=late,
            )
        shown = [
            _render_example(i + 1, ex, frame, max_bars, mask_time) for i, ex in enumerate(examples)
        ]
        parts.append("<examples>\n" + "\n".join(shown) + "\n</examples>")
    parts.append(render_window(window, frame, max_bars, mask_time))
    if strat is PromptStrategy.COT:
        parts.append(f"<instructions>{COT_INSTRUCTION}</instructions>")
    return LLMRequest(
        system=system,
        prompt="\n\n".join(parts),
        schema_name=schema_name,
        temperature=temperature,
        tag=f"{strat.value}/{frame.value}",
    )
