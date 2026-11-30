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
    # Each link compares neighbours: on bar 1, 11 < 12 holds but 12 < 11.5 does not.
    assert Expression("ema20 < close < 11.5").mask(ENV).tolist() == [False] * 4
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


def test_unary_minus_division_and_every_comparison() -> None:
    np.testing.assert_allclose(Expression("-close / 2").values(ENV)[:3], [-5.0, -6.0, -5.5])
    np.testing.assert_allclose(Expression("atr14 / 4").values(ENV), [0.5, 0.5, 1.0, 0.5])
    # open vs close per bar: 9 < 10, 12.5 > 12, 11 == 11, NaN close.
    expected = {
        "open < close": [True, False, False, False],
        "open <= close": [True, False, True, False],
        "open > close": [False, True, False, False],
        "open >= close": [False, True, True, False],
        "open == close": [False, False, True, False],
        "open != close": [True, True, False, True],  # NaN != x is true, as in NumPy
    }
    for source, mask in expected.items():
        assert Expression(source).mask(ENV).tolist() == mask, source


def test_prev_of_a_condition_is_false_on_the_first_bar() -> None:
    # close > ema20 is [False, True, False, False]; one bar later it is [False, False, True, False].
    out = Expression("prev(close > ema20)").mask(ENV)
    assert out.tolist() == [False, False, True, False]


def test_boolean_constants_are_not_numbers() -> None:
    _invalid("close > True")


def test_overlong_and_oversized_expressions_are_refused() -> None:
    long_but_small = "close > " + " " * 480 + "1"  # 489 characters, 5 nodes: allowed
    Expression(long_but_small)
    assert "longer than" in _invalid("close > " + "1" * 600).message
    # 60 additions is well over 200 AST nodes but far under 500 characters.
    big = " + ".join(["close"] * 60) + " > 0"
    assert len(big) < 500
    assert "nodes" in _invalid(big).message


def test_errors_carry_the_offending_expression() -> None:
    err = _invalid("close ** 2")
    assert err.context["expr"] == "close ** 2"
