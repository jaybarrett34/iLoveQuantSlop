"""The trade-review rubric, shared by the human rater and the LLM judge.

This module is the single source of the rubric. The judge prompt imports
``RUBRIC`` (full text) or ``DIMENSIONS`` (parsed) from here, and the Labels tab
gets the same ``DIMENSIONS`` through the API. Never copy the wording anywhere
else: change ``rubric.md`` and both sides change together.

The text lives in ``rubric.md`` next to this file and is loaded once into
``RUBRIC``. ``DIMENSIONS`` is the same text parsed into one entry per
``ReviewScores`` field, so the Labels tab can show the anchors beside each
1 to 5 scale and the judge prompt can embed the full text.

Report:
    Human evaluation (agents module). The judge and the human read the same
    words, so a difference in their scores is a difference in judgment, not in
    instructions. That is what makes the weighted Cohen's kappa between them
    meaningful. Feeds ``labels/review_scores.csv`` (human) and the judge's
    scores, compared in the agents evaluation result.
"""

from __future__ import annotations

import re
from pathlib import Path

from ilqs.core.models import Frozen, ReviewScores, TradeReview

RUBRIC_PATH = Path(__file__).with_name("rubric.md")

RUBRIC: str = RUBRIC_PATH.read_text(encoding="utf-8")
"""The full rubric text. Embed this verbatim in the judge prompt and in the UI."""

ANCHOR_LEVELS: tuple[int, ...] = (1, 3, 5)

_SECTION = re.compile(r"^## (?P<key>[a-z_]+)\s*$", re.MULTILINE)
_LINE = re.compile(r"^(?P<name>Title|Field|Question): (?P<value>.+)$", re.MULTILINE)
_ANCHOR = re.compile(r"^- (?P<level>[1-5]): (?P<text>.+)$", re.MULTILINE)
_FIELD = re.compile(r"`([a-z_]+)`")


class RubricDimension(Frozen):
    """One scored dimension: which review fields it judges and what 1, 3 and 5 mean."""

    key: str
    title: str
    fields: tuple[str, ...]
    question: str
    anchors: dict[int, str]


def parse_rubric(text: str) -> tuple[RubricDimension, ...]:
    """Split rubric markdown into dimensions, in file order.

    Args:
        text: Rubric markdown. Each ``## <key>`` section must carry ``Title:``,
            ``Field:`` and ``Question:`` lines and ``- 1:``, ``- 3:``, ``- 5:``
            anchors.

    Returns:
        One ``RubricDimension`` per section.

    Raises:
        ValueError: A section is missing a line or an anchor, or names a field
            that ``TradeReview`` does not have.
    """
    starts = list(_SECTION.finditer(text))
    out: list[RubricDimension] = []
    for i, m in enumerate(starts):
        end = starts[i + 1].start() if i + 1 < len(starts) else len(text)
        body = text[m.end() : end]
        lines = {x["name"]: x["value"].strip() for x in _LINE.finditer(body)}
        anchors = {int(x["level"]): x["text"].strip() for x in _ANCHOR.finditer(body)}
        key = m["key"]
        missing = [n for n in ("Title", "Field", "Question") if n not in lines]
        missing += [f"anchor {lv}" for lv in ANCHOR_LEVELS if lv not in anchors]
        if missing:
            raise ValueError(f"rubric section {key!r} is missing: {', '.join(missing)}")
        fields = tuple(_FIELD.findall(lines["Field"]))
        unknown = [f for f in fields if f not in TradeReview.model_fields]
        if not fields or unknown:
            raise ValueError(f"rubric section {key!r} names unknown review fields: {unknown}")
        out.append(
            RubricDimension(
                key=key,
                title=lines["Title"],
                fields=fields,
                question=lines["Question"],
                anchors=anchors,
            )
        )
    return tuple(out)


def _checked(dims: tuple[RubricDimension, ...]) -> tuple[RubricDimension, ...]:
    keys = [d.key for d in dims]
    expected = list(ReviewScores.model_fields)
    if keys != expected:
        raise ValueError(f"rubric dimensions {keys} must equal ReviewScores fields {expected}")
    return dims


DIMENSIONS: tuple[RubricDimension, ...] = _checked(parse_rubric(RUBRIC))
"""Parsed dimensions, in the same order as ``ReviewScores`` fields."""


def dimension(key: str) -> RubricDimension:
    """Look up one dimension by its ``ReviewScores`` field name."""
    for d in DIMENSIONS:
        if d.key == key:
            return d
    raise KeyError(key)
