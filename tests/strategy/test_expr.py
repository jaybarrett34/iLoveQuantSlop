"""Safe expression evaluator: correct arithmetic, and anything else is refused."""

from __future__ import annotations

import numpy as np
import pytest

from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.strategy.expr import Expression, compile_expr

ENV = {
    "close": np.array([10.0, 12.0, 11.0, np.nan]),
    "open": np.array([9.0, 12.5, 11.0, 10.0]),
    "ema20": np.array([10.5, 11.0, 11.5, 11.0]),
    "atr14": np.array([2.0, 2.0, 4.0, 2.0]),
}


def _invalid(source: str) -> IlqsError:
    with pytest.raises(IlqsError) as e:
        Expression(source)
    assert e.value.code is ErrorCode.E_STRATEGY_INVALID
    return e.value


def test_arithmetic_follows_python_precedence() -> None:
    out = Expression("close - ema20 / 2 + 3 * atr14").values(ENV)
    # 10 - 5.25 + 6 = 10.75; 12 - 5.5 + 6 = 12.5; 11 - 5.75 + 12 = 17.25
    np.testing.assert_allclose(out[:3], [10.75, 12.5, 17.25])
    assert np.isnan(out[3])


def test_chained_comparison_and_boolean_logic() -> None:
    assert Expression("open < close < 13").mask(ENV).tolist() == [True, False, False, False]
    assert Expression("close > ema20 or atr14 > 3").mask(ENV).tolist() == [False, True, True, False]
    assert Expression("not close > ema20 and close > 0").mask(ENV).tolist() == [
        True,
        False,
        True,
        False,
    ]


def test_nan_is_false_in_conditions() -> None:
    assert not Expression("close > 0").mask(ENV)[3]
    assert not Expression("close").mask(ENV)[3]


def test_prev_shifts_one_bar_back_with_nan_at_the_start() -> None:
    out = Expression("prev(close)").values(ENV)
    assert np.isnan(out[0])
    np.testing.assert_array_equal(out[1:3], [10.0, 12.0])
    crossed = Expression("close > ema20 and prev(close) <= prev(ema20)").mask(ENV)
    assert crossed.tolist() == [False, True, False, False]


def test_abs_min_max() -> None:
    np.testing.assert_allclose(Expression("abs(open - close)").values(ENV)[:3], [1.0, 0.5, 0.0])
    np.testing.assert_allclose(
        Expression("min(open, close, ema20)").values(ENV)[:3], [9.0, 11.0, 11.0]
    )
    np.testing.assert_allclose(Expression("max(open, ema20)").values(ENV), [10.5, 12.5, 11.5, 11.0])


def test_names_used_lists_only_indicators() -> None:
    assert Expression("max(close, prev(ema20)) > 1").names_used == {"close", "ema20"}


@pytest.mark.parametrize(
    "source",
    [
        "__import__('os').system('true')",
        "close.real",
        "(lambda: 1)()",
        "[c for c in close]",
        "unknown_indicator > 1",
    ],
    ids=["import", "attribute", "lambda", "comprehension", "unknown_name"],
)
def test_dangerous_or_unknown_constructs_raise_strategy_invalid(source: str) -> None:
    _invalid(source)


@pytest.mark.parametrize(
    "source",
    [
        "close ** 2",
        "close[0]",
        "'up' == close",
        "max(close, ema20, key=abs)",
        "abs(close, open)",
        "close >",
    ],
    ids=["power", "subscript", "string", "keyword", "arity", "syntax"],
)
def test_other_disallowed_forms_raise_strategy_invalid(source: str) -> None:
    _invalid(source)


def test_function_names_cannot_be_used_as_values() -> None:
    err = _invalid("abs > 1")
    assert "abs" in err.message


def test_evaluating_without_a_needed_column_raises() -> None:
    with pytest.raises(IlqsError) as e:
        compile_expr("rsi14 > 50").mask(ENV)
    assert e.value.code is ErrorCode.E_STRATEGY_INVALID
