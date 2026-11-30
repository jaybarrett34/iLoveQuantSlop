"""Safe, vectorized evaluator for strategy expressions.

Expressions are parsed with :mod:`ast` and every node is checked against a
whitelist before anything runs. Nothing is ever passed to ``eval`` or
``exec``. Evaluation is over NumPy columns, so one call scores every bar.

Allowed: numbers, feature names (``ilqs.data.features.FEATURE_NAMES``),
``+ - * /``, unary ``-``/``+``, comparisons (chained too), ``and or not``,
``abs(x)``, ``min(a, b, ...)``, ``max(a, b, ...)`` and ``prev(x)`` (the value
of ``x`` one bar earlier). Anything else raises ``E_STRATEGY_INVALID``.
"""

from __future__ import annotations

import ast
from collections.abc import Callable, Mapping
from functools import lru_cache
from typing import Any

import numpy as np
import numpy.typing as npt

from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.data.features import FEATURE_NAMES

Array = npt.NDArray[Any]
Env = Mapping[str, npt.NDArray[np.float64]]

INDICATOR_NAMES: frozenset[str] = frozenset(FEATURE_NAMES)
FUNCTIONS: dict[str, tuple[int, int | None]] = {
    "abs": (1, 1),
    "prev": (1, 1),
    "min": (2, None),
    "max": (2, None),
}
MAX_SOURCE_LENGTH = 500
MAX_NODES = 200

_BINOPS: dict[type[ast.operator], Callable[[Array, Array], Array]] = {
    ast.Add: np.add,
    ast.Sub: np.subtract,
    ast.Mult: np.multiply,
    ast.Div: np.divide,
}
_CMPOPS: dict[type[ast.cmpop], Callable[[Array, Array], Array]] = {
    ast.Lt: np.less,
    ast.LtE: np.less_equal,
    ast.Gt: np.greater,
    ast.GtE: np.greater_equal,
    ast.Eq: np.equal,
    ast.NotEq: np.not_equal,
}
_STRUCTURAL: tuple[type[ast.AST], ...] = (
    ast.Expression,
    ast.BoolOp,
    ast.And,
    ast.Or,
    ast.UnaryOp,
    ast.Not,
    ast.USub,
    ast.UAdd,
    ast.BinOp,
    ast.Compare,
    ast.Call,
    ast.Name,
    ast.Load,
    ast.Constant,
    *_BINOPS,
    *_CMPOPS,
)


def _invalid(source: str, why: str) -> IlqsError:
    return IlqsError(ErrorCode.E_STRATEGY_INVALID, why, expr=source)


def truthy(a: Array) -> npt.NDArray[np.bool_]:
    """Boolean view of an array: NaN and 0 are false."""
    if a.dtype == np.bool_:
        return a
    f = a.astype(np.float64)
    return np.asarray((f != 0) & ~np.isnan(f))


def shift_one(a: Array) -> Array:
    """Delay by one bar: NaN (or False for booleans) at the first position."""
    if a.dtype == np.bool_:
        out_b = np.zeros(len(a), dtype=np.bool_)
        out_b[1:] = a[:-1]
        return out_b
    out = np.full(len(a), np.nan)
    out[1:] = a[:-1]
    return out


class Expression:
    """A validated expression, ready to evaluate over feature columns.

    Args:
        source: The expression text, e.g. ``"close > ema20 and prev(close) <= ema20"``.
        names: Allowed variable names.

    Raises:
        IlqsError: ``E_STRATEGY_INVALID`` for syntax errors, disallowed nodes,
            unknown names or wrong function arity.

    Report:
        How a strategy written in words becomes something a computer can test
        without running arbitrary code: the text is parsed and only arithmetic,
        comparisons, logic and four small functions over named indicators are
        allowed. This is the safety boundary for strategies the assistant
        proposes.
    """

    def __init__(self, source: str, names: frozenset[str] = INDICATOR_NAMES) -> None:
        self.source = source
        self.names = names
        if not isinstance(source, str) or not source.strip():
            raise _invalid(str(source), "empty expression")
        if len(source) > MAX_SOURCE_LENGTH:
            raise _invalid(source, f"expression longer than {MAX_SOURCE_LENGTH} characters")
        try:
            tree = ast.parse(source.strip(), mode="eval")
        except SyntaxError as e:
            raise _invalid(source, f"syntax error: {e.msg}") from None
        self._tree = tree
        self.names_used: frozenset[str] = self._validate(tree)

    # ── validation ──────────────────────────────────────────────────────────

    def _validate(self, tree: ast.Expression) -> frozenset[str]:
        used: set[str] = set()
        for count, node in enumerate(ast.walk(tree), start=1):
            if count > MAX_NODES:
                raise _invalid(self.source, f"expression has more than {MAX_NODES} nodes")
            if not isinstance(node, _STRUCTURAL):
                raise _invalid(self.source, f"{type(node).__name__} is not allowed")
            if isinstance(node, ast.Constant):
                v = node.value
                if isinstance(v, bool) or not isinstance(v, int | float):
                    raise _invalid(self.source, f"constant {v!r} is not a number")
            elif isinstance(node, ast.Call):
                self._check_call(node)
            elif isinstance(node, ast.Name) and not self._is_func_name(node, tree):
                if node.id not in self.names:
                    raise _invalid(self.source, f"unknown name {node.id!r}")
                used.add(node.id)
        return frozenset(used)

    def _check_call(self, node: ast.Call) -> None:
        if not isinstance(node.func, ast.Name) or node.func.id not in FUNCTIONS:
            raise _invalid(self.source, "only abs, min, max and prev may be called")
        if node.keywords:
            raise _invalid(self.source, "keyword arguments are not allowed")
        lo, hi = FUNCTIONS[node.func.id]
        n = len(node.args)
        if n < lo or (hi is not None and n > hi):
            raise _invalid(self.source, f"{node.func.id}() got {n} arguments")

    @staticmethod
    def _is_func_name(node: ast.Name, tree: ast.Expression) -> bool:
        return any(isinstance(c, ast.Call) and c.func is node for c in ast.walk(tree))

    # ── evaluation ──────────────────────────────────────────────────────────

    def evaluate(self, env: Env) -> Array:
        """Raw result: float array, or bool array for logical expressions."""
        missing = self.names_used - set(env)
        if missing:
            raise _invalid(self.source, f"missing columns {sorted(missing)}")
        n = len(next(iter(env.values()))) if env else 0
        with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
            return np.asarray(self._eval(self._tree.body, env, n))

    def mask(self, env: Env) -> npt.NDArray[np.bool_]:
        """Boolean result (NaN counts as false)."""
        return truthy(self.evaluate(env))

    def values(self, env: Env) -> npt.NDArray[np.float64]:
        """Numeric result as float64."""
        return self.evaluate(env).astype(np.float64)

    def _eval(self, node: ast.expr, env: Env, n: int) -> Array:
        if isinstance(node, ast.Constant):
            return np.full(n, float(node.value))
        if isinstance(node, ast.Name):
            return np.asarray(env[node.id], dtype=np.float64)
        if isinstance(node, ast.BinOp):
            op = _BINOPS[type(node.op)]
            return op(self._num(node.left, env, n), self._num(node.right, env, n))
        if isinstance(node, ast.UnaryOp):
            if isinstance(node.op, ast.Not):
                return ~truthy(self._eval(node.operand, env, n))
            val = self._num(node.operand, env, n)
            return -val if isinstance(node.op, ast.USub) else val
        if isinstance(node, ast.BoolOp):
            parts = [truthy(self._eval(v, env, n)) for v in node.values]
            red = np.logical_and if isinstance(node.op, ast.And) else np.logical_or
            return np.asarray(red.reduce(parts))
        if isinstance(node, ast.Compare):
            return self._compare(node, env, n)
        if isinstance(node, ast.Call):
            return self._call(node, env, n)
        raise _invalid(self.source, f"{type(node).__name__} is not allowed")  # pragma: no cover

    def _num(self, node: ast.expr, env: Env, n: int) -> Array:
        return self._eval(node, env, n).astype(np.float64)

    def _compare(self, node: ast.Compare, env: Env, n: int) -> Array:
        left = self._num(node.left, env, n)
        out = np.ones(n, dtype=np.bool_)
        for op, comp in zip(node.ops, node.comparators, strict=True):
            right = self._num(comp, env, n)
            out &= _CMPOPS[type(op)](left, right)
            left = right
        return out

    def _call(self, node: ast.Call, env: Env, n: int) -> Array:
        assert isinstance(node.func, ast.Name)
        name = node.func.id
        if name == "prev":
            return shift_one(self._eval(node.args[0], env, n))
        args = [self._num(a, env, n) for a in node.args]
        if name == "abs":
            return np.abs(args[0])
        red = np.minimum if name == "min" else np.maximum
        out = args[0]
        for a in args[1:]:
            out = red(out, a)
        return out


@lru_cache(maxsize=512)
def compile_expr(source: str) -> Expression:
    """Validated ``Expression`` for ``source`` over the standard indicator names (cached)."""
    return Expression(source)
