"""Load, save and validate ``StrategySpec`` YAML files in ``strategies/``.

A spec is valid when Pydantic accepts it and every expression in it (filters,
``entry.when``, ``entry.price``) passes the ``ilqs.strategy.expr`` whitelist,
the exit rule defines a stop, and the flat-by time parses.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.logging import get_logger, log_error
from ilqs.core.models import StrategySpec
from ilqs.core.settings import Settings, get_settings
from ilqs.core.timeutil import parse_hhmm
from ilqs.strategy.expr import compile_expr

SUFFIX = ".yml"
NAME_RE = re.compile(r"^[a-z0-9_]{2,48}$")

_log = get_logger("strategy.io")


def _invalid(message: str, **context: object) -> IlqsError:
    return IlqsError(ErrorCode.E_STRATEGY_INVALID, message, **context)


def validate_spec(spec: StrategySpec) -> StrategySpec:
    """Check the parts of a spec that Pydantic cannot.

    Args:
        spec: A spec that already passed model validation.

    Returns:
        The same spec.

    Raises:
        IlqsError: ``E_STRATEGY_INVALID`` for a bad expression, a missing
            stop, a reversed stop clamp or an unparseable flat-by time.
    """
    for source in (*spec.filters, spec.entry.when, spec.entry.price):
        compile_expr(source)
    ex = spec.exit
    if ex.stop_atr_mult is None and ex.stop_ticks is None:
        raise _invalid("exit needs stop_atr_mult or stop_ticks", strategy=spec.name)
    if ex.stop_clamp_ticks is not None:
        lo, hi = ex.stop_clamp_ticks
        if not 0 < lo <= hi:
            raise _invalid("stop_clamp_ticks must satisfy 0 < min <= max", strategy=spec.name)
    try:
        parse_hhmm(ex.flat_by_ct)
    except ValueError as e:
        raise _invalid(f"bad flat_by_ct {ex.flat_by_ct!r}", strategy=spec.name) from e
    return spec


def spec_from_dict(data: Any) -> StrategySpec:
    """Validated spec from a parsed YAML mapping.

    Raises:
        IlqsError: ``E_STRATEGY_INVALID`` when the mapping is not a valid spec.
    """
    if not isinstance(data, dict):
        raise _invalid("strategy YAML must be a mapping")
    try:
        spec = StrategySpec.model_validate(data)
    except ValidationError as e:
        raise _invalid("strategy does not match the schema", detail=str(e)[:500]) from e
    return validate_spec(spec)


def spec_to_yaml(spec: StrategySpec) -> str:
    """YAML text with keys in model field order, so saves are diff-stable."""
    return yaml.safe_dump(
        spec.model_dump(mode="json"), sort_keys=False, allow_unicode=True, width=100
    )


def spec_from_yaml(text: str) -> StrategySpec:
    """Parse and validate YAML text.

    Raises:
        IlqsError: ``E_STRATEGY_INVALID`` for bad YAML or an invalid spec.
    """
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise _invalid("strategy file is not valid YAML", detail=str(e)[:500]) from e
    return spec_from_dict(data)


def load_spec(path: Path) -> StrategySpec:
    """Read and validate one ``.yml`` file."""
    try:
        return spec_from_yaml(path.read_text(encoding="utf-8"))
    except IlqsError as e:
        e.context.setdefault("path", str(path))
        raise


def save_spec(spec: StrategySpec, folder: Path) -> Path:
    """Validate and write ``folder/<name>.yml``; returns the path written."""
    validate_spec(spec)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{spec.name}{SUFFIX}"
    path.write_text(spec_to_yaml(spec), encoding="utf-8", newline="\n")
    return path


def list_strategies(folder: Path) -> list[StrategySpec]:
    """Every valid spec in ``folder``, sorted by name.

    Invalid files are logged with ``E_STRATEGY_INVALID`` and skipped, so one
    broken file never hides the others.
    """
    specs: dict[str, StrategySpec] = {}
    if not folder.is_dir():
        return []
    for path in sorted(folder.glob(f"*{SUFFIX}")):
        try:
            spec = load_spec(path)
        except IlqsError as e:
            log_error(_log, e.code, "skipping invalid strategy", path=str(path), exc=e.message)
            continue
        specs[spec.name] = spec
    return [specs[k] for k in sorted(specs)]


class StrategyStore:
    """The ``strategies/`` folder as a store (``ilqs.api.protocols.StrategyStore``).

    Args:
        settings: Uses ``settings.strategies_dir``; defaults to ``get_settings()``.

    Report:
        Strategies are plain YAML files a person can read and edit. Loading one
        always re-checks every rule expression against the safe whitelist, so a
        file edited by hand or proposed by the assistant cannot run code.
    """

    def __init__(self, settings: Settings | None = None) -> None:
        self.root = (settings or get_settings()).strategies_dir

    def list(self) -> list[StrategySpec]:
        """All valid specs, sorted by name."""
        return list_strategies(self.root)

    def path(self, name: str) -> Path:
        """Where ``name`` is stored. Rejects names that could leave the folder."""
        if not NAME_RE.match(name):
            raise _invalid("bad strategy name", name=name)
        return self.root / f"{name}{SUFFIX}"

    def get(self, name: str) -> StrategySpec:
        """One spec by name; ``FileNotFoundError`` when there is no such file."""
        path = self.path(name)
        if not path.exists():
            raise FileNotFoundError(str(path))
        return load_spec(path)

    def save(self, spec: StrategySpec) -> str:
        """Validate and write the spec; returns the path written."""
        return str(save_spec(spec, self.root))

    def to_yaml(self, spec: StrategySpec) -> str:
        """Spec as YAML (stable key order)."""
        return spec_to_yaml(spec)

    def from_yaml(self, text: str) -> StrategySpec:
        """Parse and validate YAML text."""
        return spec_from_yaml(text)
