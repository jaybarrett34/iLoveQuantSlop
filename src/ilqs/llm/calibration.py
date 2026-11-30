"""Turn the model's stated confidence into a calibrated probability.

Two tiny models, both fit on dev windows only and saved as JSON under
``cache/`` (JSON, not pickle, so a saved file can never run code):

- ``IsotonicCalibrator``: stated confidence -> observed hit rate.
- ``Stacker``: logistic regression on [direction sign, confidence, a few
  features] -> probability the market goes up.

Report:
    Calibration (M3). A model that says "80% sure" should be right about 80%
    of the time. The isotonic map shows how far off the stated numbers are and
    gives the app its "calibrated %". The stacker asks whether the LLM's call
    adds anything on top of plain features.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression

from ilqs.core.errors import ErrorCode, IlqsError
from ilqs.core.models import Direction
from ilqs.core.settings import Settings

FloatArray = np.ndarray[Any, np.dtype[np.float64]]


def calibration_path(settings: Settings, name: str) -> Path:
    """Where a calibrator or stacker called ``name`` is saved: ``cache/calibration/<name>.json``."""
    return settings.cache_dir / "calibration" / f"{name}.json"


class _JsonModel:
    """Shared save/load for models whose state is a small JSON dict."""

    kind = "base"

    def state(self) -> dict[str, Any]:
        raise NotImplementedError

    def set_state(self, state: dict[str, Any]) -> None:
        raise NotImplementedError

    def save(self, path: Path) -> Path:
        """Write the fitted state as JSON. Raises ``E_CONFIG`` if not fitted."""
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"kind": self.kind, **self.state()}, indent=2) + "\n")
        return path

    def load(self, path: Path) -> None:
        """Restore state written by ``save`` (into this instance)."""
        data = json.loads(path.read_text())
        if data.get("kind") != self.kind:
            raise IlqsError(ErrorCode.E_CONFIG, f"{path} is not a {self.kind}")
        self.set_state(data)


def _array(values: Sequence[float] | FloatArray) -> FloatArray:
    return np.asarray(values, dtype=np.float64)


class IsotonicCalibrator(_JsonModel):
    """Monotone map from stated confidence to hit rate (pool-adjacent-violators).

    Report:
        Fit on dev calls (confidence, hit 0/1); applied to every new call. The
        fitted curve is the reliability diagram in one line.
    """

    kind = "isotonic"

    def __init__(self) -> None:
        self._x: FloatArray | None = None
        self._y: FloatArray | None = None

    @property
    def fitted(self) -> bool:
        return self._x is not None

    def fit(self, confidence: Sequence[float], hit: Sequence[float]) -> IsotonicCalibrator:
        """Fit on paired stated confidences and outcomes (1 hit, 0 miss)."""
        if len(confidence) != len(hit) or len(confidence) < 2:
            raise IlqsError(ErrorCode.E_DATA_INVALID, "need at least two paired samples")
        iso = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip")
        iso.fit(_array(confidence), _array(hit))
        self._x = _array(iso.X_thresholds_)
        self._y = _array(iso.y_thresholds_)
        return self

    def apply(self, confidence: Sequence[float] | FloatArray) -> FloatArray:
        """Calibrated hit probability for each stated confidence."""
        if self._x is None or self._y is None:
            raise IlqsError(ErrorCode.E_CONFIG, "calibrator is not fitted")
        return np.interp(_array(confidence), self._x, self._y)

    def state(self) -> dict[str, Any]:
        if self._x is None or self._y is None:
            raise IlqsError(ErrorCode.E_CONFIG, "calibrator is not fitted")
        return {"x": self._x.tolist(), "y": self._y.tolist()}

    def set_state(self, state: dict[str, Any]) -> None:
        self._x, self._y = _array(state["x"]), _array(state["y"])


CalibrationMethod = Literal["isotonic", "identity"]


@dataclass(frozen=True)
class CalibratedConfidence:
    """A stated confidence after the server's calibration step.

    Attributes:
        value: The confidence to show (None when no confidence was stated).
        method: ``isotonic`` when a fitted calibrator produced ``value``;
            ``identity`` when none is fitted and ``value`` is the stated number,
            unchanged and therefore uncalibrated.
    """

    value: float | None
    method: CalibrationMethod

    @property
    def trusted(self) -> float | None:
        """The value only if a fitted calibrator produced it; None otherwise.

        Auto-approve reads this, so an uncalibrated (identity) number can never
        release an order.
        """
        return self.value if self.method == "isotonic" else None


class ConfidenceCalibration:
    """Server-side map from stated to calibrated confidence.

    Args:
        calibrator: A fitted isotonic calibrator, or None for the identity map.

    Report:
        The app's "calibrated %" (M3). Only the server computes it; a client
        cannot supply its own. Without a fitted calibrator the stated number is
        passed through and labeled ``identity`` so nobody mistakes it for a
        calibrated one.
    """

    def __init__(self, calibrator: IsotonicCalibrator | None = None) -> None:
        if calibrator is not None and not calibrator.fitted:
            raise IlqsError(ErrorCode.E_CONFIG, "calibrator is not fitted")
        self.calibrator = calibrator

    @classmethod
    def load(cls, settings: Settings, name: str) -> ConfidenceCalibration:
        """Load ``cache/calibration/<name>.json`` if it exists, else the identity map."""
        path = calibration_path(settings, name)
        if not path.exists():
            return cls()
        cal = IsotonicCalibrator()
        cal.load(path)
        return cls(cal)

    @property
    def method(self) -> CalibrationMethod:
        """``isotonic`` with a fitted calibrator, else ``identity``."""
        return "identity" if self.calibrator is None else "isotonic"

    def __call__(self, stated: float | None) -> CalibratedConfidence:
        """Calibrate one stated confidence (None stays None)."""
        if stated is None or self.calibrator is None:
            return CalibratedConfidence(stated, self.method)
        return CalibratedConfidence(float(self.calibrator.apply([stated])[0]), self.method)


def direction_sign(d: Direction | str) -> float:
    """+1 up, -1 down, 0 flat."""
    return {Direction.UP: 1.0, Direction.DOWN: -1.0, Direction.FLAT: 0.0}[Direction(d)]


class Stacker(_JsonModel):
    """Logistic regression on [direction sign, confidence, named features] -> P(up).

    Args:
        feature_names: Window features to include, in order. Missing features
            are read as 0.

    Report:
        If the stacker's weight on the LLM's direction is near zero, the call
        adds nothing beyond the features. Fit on dev, evaluated on holdout.
    """

    kind = "stacker"

    def __init__(self, feature_names: Sequence[str] = ()) -> None:
        self.feature_names = tuple(feature_names)
        self.coef: FloatArray | None = None
        self.intercept = 0.0

    def design(
        self,
        directions: Sequence[Direction | str],
        confidence: Sequence[float],
        features: Sequence[Mapping[str, float]],
    ) -> FloatArray:
        """The design matrix, one row per call."""
        rows = [
            [direction_sign(d), c, *(f.get(n, 0.0) for n in self.feature_names)]
            for d, c, f in zip(directions, confidence, features, strict=True)
        ]
        return np.asarray(rows, dtype=np.float64).reshape(len(rows), 2 + len(self.feature_names))

    def fit(
        self,
        directions: Sequence[Direction | str],
        confidence: Sequence[float],
        features: Sequence[Mapping[str, float]],
        went_up: Sequence[int],
    ) -> Stacker:
        """Fit on dev calls; ``went_up`` is 1 when the market rose over the horizon."""
        x = self.design(directions, confidence, features)
        y = np.asarray(went_up, dtype=np.int64)
        if len(set(y.tolist())) < 2:
            raise IlqsError(ErrorCode.E_DATA_INVALID, "stacker needs both outcomes in training")
        lr = LogisticRegression(C=1.0, max_iter=1000)
        lr.fit(x, y)
        self.coef = _array(lr.coef_[0])
        self.intercept = float(lr.intercept_[0])
        return self

    def predict_up(
        self,
        directions: Sequence[Direction | str],
        confidence: Sequence[float],
        features: Sequence[Mapping[str, float]],
    ) -> FloatArray:
        """P(up) for each call."""
        if self.coef is None:
            raise IlqsError(ErrorCode.E_CONFIG, "stacker is not fitted")
        z = self.design(directions, confidence, features) @ self.coef + self.intercept
        out: FloatArray = 1.0 / (1.0 + np.exp(-z))
        return out

    def state(self) -> dict[str, Any]:
        if self.coef is None:
            raise IlqsError(ErrorCode.E_CONFIG, "stacker is not fitted")
        return {
            "feature_names": list(self.feature_names),
            "coef": self.coef.tolist(),
            "intercept": self.intercept,
        }

    def set_state(self, state: dict[str, Any]) -> None:
        self.feature_names = tuple(state["feature_names"])
        self.coef = _array(state["coef"])
        self.intercept = float(state["intercept"])
