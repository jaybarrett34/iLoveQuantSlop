"""Account classification and the execution gate (src/ilqs/broker/account_guard.py)."""

from __future__ import annotations

import pytest

from ilqs.broker.account_guard import AccountGuard, ExecutionGate
from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.models import AccountInfo, AccountKind

GUARD = AccountGuard()


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("PRAC-V2-12345", AccountKind.PRACTICE),
        ("50KTC-V2-12345-678", AccountKind.COMBINE),
        ("150KSDTC-LABS013-V2-DLL-669334-40260916", AccountKind.COMBINE),
        ("EXPRESS-V2-12345", AccountKind.XFA),
        ("LFA-EXPRESS-1", AccountKind.LIVE_FUNDED),
        ("LIVEFUNDED-EXPRESS-2", AccountKind.LIVE_FUNDED),
        ("my account", AccountKind.LIVE_FUNDED),
    ],
)
def test_simulated_account_names_classify(name, kind):
    assert GUARD.classify(name, simulated=True) is kind


def test_non_simulated_practice_name_is_treated_as_live():
    assert GUARD.classify("PRAC-V2-1", simulated=False) is AccountKind.LIVE_FUNDED
    assert GUARD.classify("PRAC-V2-1", simulated=None) is AccountKind.LIVE_FUNDED
    assert GUARD.classify("150KSDTC-LABS013-V2", simulated=False) is AccountKind.LIVE_FUNDED


def test_account_info_reads_a_gateway_row():
    info = GUARD.account_info(
        {"id": 11, "name": "PRAC-1", "balance": 50_000, "canTrade": True, "simulated": True}
    )
    assert (info.account_id, info.kind, info.balance, info.can_trade) == (
        "11",
        AccountKind.PRACTICE,
        50_000.0,
        True,
    )


def test_row_without_can_trade_cannot_trade():
    info = GUARD.account_info({"id": 3, "name": "PRAC-3", "simulated": True})
    assert info.kind is AccountKind.PRACTICE
    assert info.can_trade is False


def test_string_simulated_flag_fails_closed():
    info = GUARD.account_info({"id": 1, "name": "PRAC-1", "simulated": "true"})
    assert info.kind is AccountKind.LIVE_FUNDED


def acct(kind: AccountKind) -> AccountInfo:
    return AccountInfo(account_id="1", name="x", kind=kind, balance=0.0, can_trade=True)


def test_gate_refuses_live_funded_even_on_paper():
    with pytest.raises(IlqsError) as e:
        ExecutionGate(allow_execution=True, live=False).require(acct(AccountKind.LIVE_FUNDED))
    assert e.value.code is ErrorCode.E_ACCOUNT_FORBIDDEN


def test_gate_needs_the_switch_for_live_venues():
    with pytest.raises(IlqsError) as e:
        ExecutionGate(allow_execution=False, live=True).require(acct(AccountKind.COMBINE))
    assert e.value.code is ErrorCode.E_EXECUTION_DISABLED
    ExecutionGate(allow_execution=True, live=True).require(acct(AccountKind.COMBINE))


def test_gate_allows_paper_without_the_switch():
    ExecutionGate(allow_execution=False, live=False).require(acct(AccountKind.PRACTICE))


def test_gate_refuses_a_missing_account():
    with pytest.raises(IlqsError) as e:
        ExecutionGate(allow_execution=True, live=False).require(None)
    assert e.value.code is ErrorCode.E_ACCOUNT_FORBIDDEN
