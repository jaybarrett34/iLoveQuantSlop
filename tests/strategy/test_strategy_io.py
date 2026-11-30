"""Strategy YAML: round trip, stable key order, validation and folder listing."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
import yaml

from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.models import ExitRule, StrategySpec
from ilqs.core.settings import Settings
from ilqs.strategy.io import (
    StrategyStore,
    list_strategies,
    load_spec,
    save_spec,
    spec_from_yaml,
    spec_to_yaml,
)

SpecMaker = Callable[..., StrategySpec]


def test_save_then_load_round_trips(make_spec: SpecMaker, tmp_path: Path) -> None:
    spec = make_spec(exit=ExitRule(stop_atr_mult=1.5, stop_clamp_ticks=(40, 160), target_r=2.5))
    path = save_spec(spec, tmp_path)
    assert path == tmp_path / "test_spec.yml"
    assert load_spec(path) == spec


def test_yaml_keys_follow_model_order_regardless_of_input_order(make_spec: SpecMaker) -> None:
    spec = make_spec()
    text = spec_to_yaml(spec)
    assert list(yaml.safe_load(text)) == list(StrategySpec.model_fields)
    shuffled = dict(reversed(list(yaml.safe_load(text).items())))
    assert spec_to_yaml(spec_from_yaml(yaml.safe_dump(shuffled, sort_keys=False))) == text


@pytest.mark.parametrize(
    "patch",
    [
        {"entry": {"when": "__import__('os')"}},
        {"filters": ["close.real > 0"]},
        {"exit": {"stop_atr_mult": None, "stop_ticks": None}},
        {"exit": {"stop_clamp_ticks": [100, 10]}},
        {"exit": {"flat_by_ct": "late"}},
        {"name": "Bad Name"},
    ],
    ids=["entry_expr", "filter_expr", "no_stop", "clamp_order", "flat_time", "schema"],
)
def test_invalid_specs_raise_strategy_invalid(
    make_spec: SpecMaker, patch: dict[str, object]
) -> None:
    data = yaml.safe_load(spec_to_yaml(make_spec()))
    for k, v in patch.items():
        if isinstance(v, dict):
            data[k].update(v)
        else:
            data[k] = v
    with pytest.raises(IlqsError) as e:
        spec_from_yaml(yaml.safe_dump(data))
    assert e.value.code is ErrorCode.E_STRATEGY_INVALID


def test_non_mapping_yaml_is_invalid() -> None:
    with pytest.raises(IlqsError) as e:
        spec_from_yaml("- just\n- a list\n")
    assert e.value.code is ErrorCode.E_STRATEGY_INVALID


def test_listing_skips_broken_files_and_sorts_by_name(make_spec: SpecMaker, tmp_path: Path) -> None:
    save_spec(make_spec(name="zeta"), tmp_path)
    save_spec(make_spec(name="alpha"), tmp_path)
    (tmp_path / "broken.yml").write_text("name: broken\nentry: {when: 'open('}\n")
    assert [s.name for s in list_strategies(tmp_path)] == ["alpha", "zeta"]
    assert list_strategies(tmp_path / "missing") == []


def test_store_get_save_and_name_safety(make_spec: SpecMaker, settings: Settings) -> None:
    store = StrategyStore(settings)
    written = store.save(make_spec(name="orb_copy"))
    assert Path(written).parent == settings.strategies_dir
    assert store.get("orb_copy").name == "orb_copy"
    with pytest.raises(FileNotFoundError):
        store.get("nope")
    with pytest.raises(IlqsError):
        store.get("../etc/passwd")
