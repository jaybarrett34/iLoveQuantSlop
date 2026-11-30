"""Desk tool handlers: the safety rules (no sending, no unconfirmed saves) and wiring."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from tools_fakes import ListBarSource, MemoryStore, ScriptedRunner, SpyBroker

from ilqs.core.models import MNQ, BacktestEvent, Bar, StrategySpec
from ilqs.tools.registry import ToolRegistry

Factory = Callable[..., ToolRegistry]
TICKET: dict[str, Any] = {
    "side": "buy",
    "qty": 1,
    "limit_price": 20000.3,
    "stop_loss": 19990.1,
    "take_profit": 20020.6,
}


# ── draft_order ─────────────────────────────────────────────────────────────


def test_draft_order_returns_a_ticket_and_never_sends(
    registry_with: Factory, spy_broker: SpyBroker
) -> None:
    result = registry_with(broker=spy_broker).call("draft_order", TICKET)
    assert result.ok, result.error
    assert result.output["sent"] is False
    assert spy_broker.submitted == []
    assert (spy_broker.cancels, spy_broker.flattens) == (0, 0)
    assert [a["type"] for a in result.ui_actions] == ["ticket"]


def test_draft_order_rounds_prices_to_the_tick(registry_with: Factory) -> None:
    ticket = registry_with().call("draft_order", TICKET).output["ticket"]
    for key in ("price", "stop_loss", "take_profit"):
        assert ticket[key] / MNQ.tick_size == pytest.approx(round(ticket[key] / MNQ.tick_size))
    assert ticket["price"] == 20000.25  # 20000.3 is nearest to 20000.25
    assert ticket["type"] == "limit"


def test_draft_order_with_stop_above_entry_on_a_buy_is_refused(
    registry_with: Factory, spy_broker: SpyBroker
) -> None:
    result = registry_with(broker=spy_broker).call("draft_order", {**TICKET, "stop_loss": 20010})
    assert not result.ok
    assert "stop < entry < target" in (result.error or "")
    assert spy_broker.submitted == []


def test_draft_order_above_the_desk_max_qty_is_refused(registry_with: Factory) -> None:
    result = registry_with(max_qty=2).call("draft_order", {**TICKET, "qty": 3})
    assert not result.ok
    assert "exceeds" in (result.error or "")


def test_draft_order_ids_are_stable_for_the_same_ticket(registry_with: Factory) -> None:
    reg = registry_with()
    a = reg.call("draft_order", TICKET).output["ticket"]["client_id"]
    b = reg.call("draft_order", TICKET).output["ticket"]["client_id"]
    c = reg.call("draft_order", {**TICKET, "qty": 2}).output["ticket"]["client_id"]
    assert a == b != c


# ── propose_strategy / save_strategy ────────────────────────────────────────


def test_propose_strategy_validates_and_does_not_save(
    registry_with: Factory, store: MemoryStore, spec_dict: dict[str, Any]
) -> None:
    result = registry_with(strategies=store).call(
        "propose_strategy", {"spec": {**spec_dict, "name": "new_idea"}}
    )
    assert result.ok, result.error
    assert result.output["saved"] is False
    assert store.saved == []
    action = result.ui_actions[0]
    assert action["type"] == "confirm_strategy"
    assert action["spec"]["source"] == "assistant"


def test_propose_strategy_rejects_an_invalid_spec(
    registry_with: Factory, spec_dict: dict[str, Any]
) -> None:
    result = registry_with().call("propose_strategy", {"spec": {**spec_dict, "name": "Bad Name"}})
    assert not result.ok


def test_save_strategy_refuses_without_the_confirmed_flag(
    registry_with: Factory, store: MemoryStore, spec_dict: dict[str, Any]
) -> None:
    reg = registry_with(strategies=store, is_confirmed=lambda _: True)
    result = reg.call("save_strategy", {"spec": spec_dict})
    assert not result.ok
    assert "confirmed flag" in (result.error or "")
    assert store.saved == []


@pytest.mark.parametrize("hook", [None, lambda _: False], ids=["no_hook", "hook_says_no"])
def test_save_strategy_refuses_a_self_confirmed_spec(
    registry_with: Factory,
    store: MemoryStore,
    spec_dict: dict[str, Any],
    hook: Callable[[StrategySpec], bool] | None,
) -> None:
    reg = registry_with(strategies=store, is_confirmed=hook)
    result = reg.call("save_strategy", {"spec": spec_dict, "confirmed": True})
    assert not result.ok
    assert "not confirmed" in (result.error or "")
    assert store.saved == []


def test_save_strategy_saves_when_flag_and_human_agree(
    registry_with: Factory, store: MemoryStore, spec_dict: dict[str, Any]
) -> None:
    confirmed = {"test_pullback"}
    reg = registry_with(strategies=store, is_confirmed=lambda s: s.name in confirmed)
    result = reg.call("save_strategy", {"spec": spec_dict, "confirmed": True})
    assert result.ok, result.error
    assert [s.name for s in store.saved] == ["test_pullback"]
    assert store.saved[0].source == "assistant"


# ── data and backtest tools ─────────────────────────────────────────────────


def test_get_indicators_never_sees_a_bar_at_or_after_end(
    registry_with: Factory, bars_factory: Callable[..., list[Bar]]
) -> None:
    bars = bars_factory(seed_name="tools-ind", n=120)
    end = bars[60].ts
    seen: list[Bar] = []

    def indicators(bs: Any) -> dict[str, float]:
        seen.extend(bs)
        return {"last": bs[-1].c}

    reg = registry_with(bar_source=ListBarSource(bars), indicators=indicators)
    result = reg.call("get_indicators", {"end": end.isoformat(), "lookback_minutes": 30})
    assert result.ok, result.error
    assert seen
    assert max(b.ts for b in seen) < end
    assert result.output["as_of"] == (end - timedelta(minutes=1)).isoformat()


def test_get_bars_caps_to_the_last_limit_bars(
    registry_with: Factory, bars_factory: Callable[..., list[Bar]]
) -> None:
    bars = bars_factory(seed_name="tools-bars", n=50)
    reg = registry_with(bar_source=ListBarSource(bars))
    args = {"start": bars[0].ts.isoformat(), "end": bars[-1].ts.isoformat(), "limit": 10}
    out = reg.call("get_bars", args).output
    assert out["count"] == 10
    assert out["truncated"] is True
    assert out["bars"][-1]["c"] == bars[-1].c


def test_get_bars_rejects_a_reversed_window(registry_with: Factory) -> None:
    args = {"start": "2025-03-14T15:00:00Z", "end": "2025-03-14T14:00:00Z"}
    assert not registry_with().call("get_bars", args).ok


def test_replay_strategy_routes_to_prior_data_and_links_the_run(
    registry_with: Factory, store: MemoryStore
) -> None:
    events = [
        BacktestEvent(run_id="r1", seq=0, kind="start"),
        BacktestEvent(run_id="r1", seq=1, kind="trade_closed"),
        BacktestEvent(run_id="r1", seq=2, kind="summary", payload={"trades": 1}),
    ]
    runner = ScriptedRunner(events)
    reg = registry_with(strategies=store, backtester=runner)
    result = reg.call("replay_strategy", {"strategy": "test_pullback", "date": "2025-03-14"})
    assert result.ok, result.error
    assert runner.calls[0][1] == "prior_data"
    assert str(runner.calls[0][3]["date"]) == "2025-03-14"
    assert result.output["summary"] == {"trades": 1}
    assert result.ui_actions == [{"type": "backtest", "mode": "prior_data", "run_id": "r1"}]


def test_backtest_without_a_summary_is_an_error(registry_with: Factory, store: MemoryStore) -> None:
    runner = ScriptedRunner([BacktestEvent(run_id="r2", seq=0, kind="start")])
    reg = registry_with(strategies=store, backtester=runner)
    result = reg.call("run_monte_carlo", {"strategy": "test_pullback", "runs": 5})
    assert not result.ok
    assert "summary" in (result.error or "")


def test_unknown_strategy_is_a_clear_error(registry_with: Factory, store: MemoryStore) -> None:
    result = registry_with(strategies=store).call("get_strategy", {"name": "nope_nope"})
    assert not result.ok
    assert "nope_nope" in (result.error or "")


def test_search_notes_passes_query_and_k_through(registry_with: Factory) -> None:
    calls: list[tuple[str, int]] = []

    def search(q: str, k: int) -> list[dict[str, Any]]:
        calls.append((q, k))
        return [{"note_id": "05-topstep-constraints", "chunk_id": "05-topstep-constraints#0"}]

    result = registry_with(notes_search=search).call(
        "search_notes", {"query": "daily loss limit", "k": 3}
    )
    assert result.ok
    assert calls == [("daily loss limit", 3)]
    assert result.output["hits"][0]["note_id"] == "05-topstep-constraints"
