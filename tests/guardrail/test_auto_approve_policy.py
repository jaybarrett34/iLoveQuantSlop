"""Auto-approve policy (src/ilqs/guardrail/policy.py)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from hypothesis import given
from hypothesis import settings as hsettings
from hypothesis import strategies as st

from ilqs.core.models import AccountKind, CheckResult, GuardrailVerdict
from ilqs.core.settings import Settings
from ilqs.guardrail.policy import AutoApprovePolicy

NOW = datetime(2025, 3, 14, 15, 0, tzinfo=UTC)  # 10:00 CT
PASS = GuardrailVerdict.from_checks([CheckResult(name="all", passed=True, reason="ok")])
FAIL = GuardrailVerdict.from_checks([CheckResult(name="max_position", passed=False, reason="x")])


def policy(enabled: bool = True, cap: int = 3) -> AutoApprovePolicy:
    return AutoApprovePolicy(min_confidence=0.6, max_per_day=cap, enabled=enabled)


def test_policy_from_settings_is_off(settings):
    p = AutoApprovePolicy.from_settings(settings)
    assert p.enabled is False
    decision = p.decide(PASS, 0.99, None, NOW)
    assert not decision.approve


def test_all_conditions_met_approves(make_account):
    assert policy().decide(PASS, 0.6, make_account(), NOW).approve


def test_stated_none_confidence_blocks(make_account):
    d = policy().decide(PASS, None, make_account(), NOW)
    assert not d.approve
    assert any("confidence" in r for r in d.reasons)


def test_daily_cap_blocks_after_max_releases(make_account):
    p = policy(cap=2)
    for _ in range(2):
        assert p.decide(PASS, 0.9, make_account(), NOW).approve
        p.record(NOW)
    assert not p.decide(PASS, 0.9, make_account(), NOW).approve


def test_daily_cap_resets_on_the_next_ct_day(make_account):
    p = policy(cap=1)
    p.record(NOW)
    # 2025-03-15 04:59 UTC is still 23:59 CT on the 14th; 05:01 UTC is the 15th in CT
    assert p.approved_today(datetime(2025, 3, 15, 4, 59, tzinfo=UTC)) == 1
    assert p.approved_today(datetime(2025, 3, 15, 5, 1, tzinfo=UTC)) == 0
    assert p.decide(PASS, 0.9, make_account(), NOW + timedelta(days=1)).approve


def test_missing_account_blocks(make_account):
    d = policy().decide(PASS, 0.9, None, NOW)
    assert not d.approve
    assert any("account" in r for r in d.reasons)


def test_daily_cap_counts_by_ct_day_across_utc_midnight(make_account):
    p = policy(cap=2)
    p.record(NOW)  # 10:00 CT on the 14th
    late = datetime(2025, 3, 15, 4, 30, tzinfo=UTC)  # 23:30 CT, still the 14th in CT
    p.record(late)
    assert p.approved_today(late) == 2
    assert not p.decide(PASS, 0.9, make_account(), late).approve


def test_first_release_on_a_new_ct_day_starts_the_count_at_one():
    p = policy(cap=3)
    p.record(NOW)
    p.record(NOW)
    next_day = NOW + timedelta(days=1)
    p.record(next_day)
    assert p.approved_today(next_day) == 1


@hsettings(max_examples=200, deadline=None)
@given(
    enabled=st.booleans(),
    conf_ok=st.booleans(),
    guard_ok=st.booleans(),
    cap_ok=st.booleans(),
    acct=st.sampled_from(list(AccountKind)),
    conf=st.floats(0.0, 1.0),
    used=st.integers(0, 5),
)
def test_auto_approve_fires_only_when_every_condition_holds(
    make_account, enabled, conf_ok, guard_ok, cap_ok, acct, conf, used
):
    """Approve iff enabled, calibrated conf >= threshold, guardrail pass, cap room, not LFA."""
    cap = 3
    p = AutoApprovePolicy(min_confidence=0.6, max_per_day=cap, enabled=enabled)
    confidence = 0.6 + conf * 0.4 if conf_ok else conf * 0.5999
    n_used = min(used, cap - 1) if cap_ok else cap + used
    for _ in range(n_used):
        p.record(NOW)
    decision = p.decide(PASS if guard_ok else FAIL, confidence, make_account(acct), NOW)
    expected = enabled and conf_ok and guard_ok and cap_ok and acct is not AccountKind.LIVE_FUNDED
    assert decision.approve is expected
    assert bool(decision.reasons) is not expected


def test_settings_threshold_and_cap_are_used():
    p = AutoApprovePolicy.from_settings(
        Settings(auto_approve_min_conf=0.8, auto_approve_max_per_day=1)
    )
    assert (p.min_confidence, p.max_per_day) == (0.8, 1)


def test_relaxed_practice_skips_calibration_but_keeps_guardrail_and_lfa(make_account):
    p = AutoApprovePolicy(min_confidence=0.6, max_per_day=3, enabled=True, relaxed_max_per_day=50)
    assert p.decide(PASS, None, make_account(), NOW).approve
    assert not p.decide(FAIL, None, make_account(), NOW).approve
    assert not p.decide(PASS, None, make_account(AccountKind.LIVE_FUNDED), NOW).approve


def test_relaxed_cap_replaces_the_strict_cap(make_account):
    p = AutoApprovePolicy(min_confidence=0.6, max_per_day=1, enabled=True, relaxed_max_per_day=2)
    for _ in range(2):
        p.record(NOW)
    d = p.decide(PASS, None, make_account(), NOW)
    assert not d.approve
    assert any("daily cap 2" in r for r in d.reasons)
