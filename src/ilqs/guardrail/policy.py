"""Auto-approve policy: when a drafted ticket may be sent without a click.

Report:
    Human oversight (M6). Auto-approve is off by default and only the human can
    turn it on. Even then a ticket is released only if the calibrated
    confidence (not the model's stated confidence) clears the threshold, the
    guardrail passes, the daily cap is not reached and the account is not live
    funded. Every decision carries its reasons so the journal can show why.
"""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict

from ilqs.core.models import AccountInfo, AccountKind, GuardrailVerdict
from ilqs.core.settings import Settings
from ilqs.core.timeutil import to_ct


class AutoApproveDecision(BaseModel):
    """Whether to release a ticket automatically, and why not if not."""

    model_config = ConfigDict(frozen=True)

    approve: bool
    reasons: list[str]


class DailyCounter:
    """Counts auto-approvals per Central Time calendar day."""

    def __init__(self) -> None:
        self._day: date | None = None
        self._count = 0

    def count(self, now: datetime) -> int:
        """Approvals so far on ``now``'s CT day.

        Args:
            now: Aware datetime.

        Returns:
            The count, zero on a new day.
        """
        return self._count if self._day == to_ct(now).date() else 0

    def add(self, now: datetime) -> None:
        """Record one approval on ``now``'s CT day.

        Args:
            now: Aware datetime.
        """
        day = to_ct(now).date()
        self._count = self._count + 1 if self._day == day else 1
        self._day = day


class AutoApprovePolicy:
    """Off by default. ``decide`` is pure given the counter; ``record`` bumps it.

    Args:
        min_confidence: Calibrated confidence threshold, inclusive.
        max_per_day: Cap on automatic releases per CT day.
        enabled: Initial switch state; the app starts with it off.
    """

    def __init__(
        self,
        min_confidence: float,
        max_per_day: int,
        enabled: bool = False,
        relaxed_max_per_day: int | None = None,
    ) -> None:
        self.min_confidence = min_confidence
        self.max_per_day = max_per_day
        self.enabled = enabled
        self.counter = DailyCounter()
        # Practice only (set by the desk when the broker is simulated): no calibrator needed,
        # and this cap replaces max_per_day. None keeps the strict policy.
        self.relaxed_max_per_day = relaxed_max_per_day

    @property
    def relaxed(self) -> bool:
        """True in relaxed practice mode."""
        return self.relaxed_max_per_day is not None

    @classmethod
    def from_settings(cls, settings: Settings) -> AutoApprovePolicy:
        """Policy with threshold and cap from settings, switched off.

        Args:
            settings: Supplies ``auto_approve_min_conf`` and ``auto_approve_max_per_day``.

        Returns:
            A disabled policy.
        """
        return cls(settings.auto_approve_min_conf, settings.auto_approve_max_per_day)

    def approved_today(self, now: datetime) -> int:
        """Automatic releases on ``now``'s CT day."""
        return self.counter.count(now)

    def decide(
        self,
        verdict: GuardrailVerdict,
        calibrated_confidence: float | None,
        account: AccountInfo | None,
        now: datetime,
    ) -> AutoApproveDecision:
        """Apply every condition; all must hold.

        Args:
            verdict: The guardrail verdict for the ticket.
            calibrated_confidence: Confidence after calibration, or None if
                no calibrated value exists (which blocks auto-approve).
            account: Target account.
            now: Aware datetime for the daily cap.

        Returns:
            The decision with the reasons for any block.
        """
        reasons: list[str] = []
        if not self.enabled:
            reasons.append("auto-approve is off")
        if not self.relaxed and (
            calibrated_confidence is None or calibrated_confidence < self.min_confidence
        ):
            reasons.append(f"calibrated confidence below {self.min_confidence}")
        if not verdict.passed:
            reasons.append("guardrail failed")
        cap = self.relaxed_max_per_day if self.relaxed_max_per_day is not None else self.max_per_day
        if self.approved_today(now) >= cap:
            reasons.append(f"daily cap {cap} reached")
        if account is None or account.kind is AccountKind.LIVE_FUNDED:
            reasons.append("account missing or live funded")
        return AutoApproveDecision(approve=not reasons, reasons=reasons)

    def record(self, now: datetime) -> None:
        """Count one automatic release."""
        self.counter.add(now)
