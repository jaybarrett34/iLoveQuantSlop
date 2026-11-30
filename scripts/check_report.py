"""Check the final report PDF against the course format rules.

Usage::

    uv run python scripts/check_report.py docs/report/report.pdf
    uv run python scripts/check_report.py docs/report/report.pdf --allow-placeholders

``make check-report`` runs the first form; ``make check-draft`` runs the second.

Rules checked (course site, "Presentation and Final Report"):

- At least 6 pages of body. Body is every page before the page that holds the
  "Appendix" heading. Without an Appendix heading every page counts, with a warning.
- Body text is 12 pt (the font size carrying the most characters on body pages).
- 1 inch margins: no body text closer than 1 inch to any page edge (a small
  tolerance covers glyph overhang), and the text does reach the 1 inch line,
  so 1.5 inch margins are caught too. Lone page numbers in the footer are ignored.
- Single spacing: the median baseline gap of body lines is under 1.5 times the
  font size (LaTeX and Word single spacing are about 1.2).
- The six required section headings are present in the body.
- No "[TO WRITE]", "[TO APPROVE]" or "[[slot]]" placeholder is left anywhere.
- The pandoc defaults file (``docs/report/defaults.yaml``) asks for 12 pt, single
  spacing, 1 inch margins and US letter, so a rebuild cannot drift.

How the PDF is read: with ``pdfplumber`` when it is installed (measures font
sizes), otherwise with poppler's ``pdftotext`` (measures pages, margins and
spacing; the font size then comes from the defaults file only, and a warning
says so).

Output: one JSON object on stdout with the measurements and findings, and one
plain-English line per finding on stderr. Exit code 0 when there are no errors,
1 when any rule fails, 2 when the file cannot be read.

Report:
    Format compliance for the final report. Not a course topic itself; it makes
    sure the report is not marked down on format. Run by ``make check-report``.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import statistics
import subprocess
import sys
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULTS_PATH = REPO_ROOT / "docs" / "report" / "defaults.yaml"

PT_PER_INCH = 72.0
FONT_TOLERANCE_PT = 0.3
INNER_TOLERANCE_PT = 4.0  # text may sit this far inside the 1 inch line (glyph overhang)
OUTER_TOLERANCE_LR_PT = 18.0  # left and right: closest text must be within this of the line
OUTER_TOLERANCE_TB_PT = 24.0  # top and bottom: looser, pages may end short
HEADING_MIN_EXTRA_PT = 1.0
MAX_SPACING_RATIO = 1.5
X_TOLERANCE = 1.5  # points; TeX word gaps at 12 pt are about 3 pt, so the default 3 merges words

REQUIRED_SECTIONS: dict[str, str] = {
    "Business Problem": r"business problem",
    "Data": r"\bdata\b",
    "Project Goals": r"project goals?",
    "AI Solutions": r"\bai solutions?\b",
    "Results": r"\bresults\b",
    "Team Member Contributions": r"contributions?",
}
NUMBERED = r"^(?:[A-Z0-9]{1,3}[.)]?\s+)?"
APPENDIX_HEADING = re.compile(NUMBERED + r"appendi(?:x|ces)\b", re.IGNORECASE)
PAGE_NUMBER = re.compile(r"^(?:page\s+)?\d{1,3}(?:\s+of\s+\d{1,3})?$", re.IGNORECASE)
PLACEHOLDER = re.compile(r"\[\s*TO\s*(?:WRITE|APPROVE)[^\]]*\]|\[\[[^\]]*\]\]")


@dataclass
class Finding:
    """One broken rule (``error``) or a caveat about the measurement (``warning``)."""

    level: str
    rule: str
    message: str


@dataclass
class Line:
    """One text line on one page. ``size`` is None when the reader cannot measure fonts."""

    page: int
    text: str
    size: float | None
    x0: float
    x1: float
    top: float
    bottom: float


@dataclass
class Layout:
    """Everything the checks need from a PDF: lines, page sizes and how they were read."""

    lines: list[Line]
    page_sizes: list[tuple[float, float]]
    backend: str

    @property
    def measures_fonts(self) -> bool:
        return any(ln.size is not None for ln in self.lines)


@dataclass
class ReportCheck:
    """Measurements and findings for one PDF."""

    path: str
    backend: str = ""
    pages_total: int = 0
    body_pages: int = 0
    appendix_page: int | None = None
    body_font_pt: float | None = None
    margins_in: dict[str, float] = field(default_factory=dict)
    spacing_ratio: float | None = None
    placeholders: int = 0
    findings: list[Finding] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(f.level == "error" for f in self.findings)

    def error(self, rule: str, message: str) -> None:
        self.findings.append(Finding("error", rule, message))

    def warn(self, rule: str, message: str) -> None:
        self.findings.append(Finding("warning", rule, message))

    def to_json(self) -> dict[str, Any]:
        return {**asdict(self), "ok": self.ok}


# ── readers ──────────────────────────────────────────────────────────────────


def read_pdfplumber(path: Path) -> Layout:
    """Lines with their largest font size, via pdfplumber."""
    import pdfplumber

    lines: list[Line] = []
    sizes: list[tuple[float, float]] = []
    with pdfplumber.open(path) as pdf:
        for i, page in enumerate(pdf.pages):
            sizes.append((float(page.width), float(page.height)))
            for ln in page.extract_text_lines(
                return_chars=True, strip=True, x_tolerance=X_TOLERANCE
            ):
                chars = [c for c in ln["chars"] if c["text"].strip()]
                if not chars:
                    continue
                size = max(round(float(c["size"]), 1) for c in chars)
                box = (float(ln["x0"]), float(ln["x1"]), float(ln["top"]), float(ln["bottom"]))
                lines.append(Line(i, ln["text"], size, *box))
    return Layout(lines, sizes, "pdfplumber")


_PAGE_TAG = re.compile(r'<page width="([\d.]+)" height="([\d.]+)">')
_LINE_TAG = re.compile(
    r'<line xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</line>', re.S
)
_WORD_TAG = re.compile(r"<word[^>]*>(.*?)</word>", re.S)


def read_poppler(path: Path) -> Layout:
    """Lines and boxes via ``pdftotext -bbox-layout``. Font sizes are not available."""
    out = subprocess.run(
        ["pdftotext", "-bbox-layout", str(path), "-"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    lines: list[Line] = []
    sizes: list[tuple[float, float]] = []
    for chunk in out.split("</page>"):
        m = _PAGE_TAG.search(chunk)
        if not m:
            continue
        page = len(sizes)
        sizes.append((float(m[1]), float(m[2])))
        for x0, y0, x1, y1, body in _LINE_TAG.findall(chunk):
            text = " ".join(html.unescape(w).strip() for w in _WORD_TAG.findall(body)).strip()
            if text:
                lines.append(Line(page, text, None, float(x0), float(x1), float(y0), float(y1)))
    return Layout(lines, sizes, "poppler")


def read_layout(path: Path, backend: str = "auto") -> Layout:
    """Read with the best available backend (``auto``), or the one named."""
    if backend in ("auto", "pdfplumber"):
        try:
            return read_pdfplumber(path)
        except ImportError:
            if backend == "pdfplumber":
                raise
    if shutil.which("pdftotext") is None:
        raise RuntimeError("install pdfplumber (uv pip install pdfplumber) or poppler")
    return read_poppler(path)


# ── checks ───────────────────────────────────────────────────────────────────


def dominant_size(lines: list[Line]) -> float | None:
    """Font size carrying the most characters, or None when sizes were not measured."""
    weights: Counter[float] = Counter()
    for ln in lines:
        if ln.size is not None:
            weights[ln.size] += len(ln.text)
    return weights.most_common(1)[0][0] if weights else None


class ReportChecker:
    """Applies the format rules to a ``Layout``.

    Args:
        min_body_pages: Pages required before the Appendix heading.
        font_pt: Required body font size.
        margin_in: Required margin on every side, in inches.
        allow_placeholders: Leftover ``[TO WRITE]`` markers warn instead of fail.
    """

    def __init__(
        self,
        min_body_pages: int = 6,
        font_pt: float = 12.0,
        margin_in: float = 1.0,
        allow_placeholders: bool = False,
    ) -> None:
        self.min_body_pages = min_body_pages
        self.font_pt = font_pt
        self.margin_pt = margin_in * PT_PER_INCH
        self.allow_placeholders = allow_placeholders

    def check(self, layout: Layout, path: str = "") -> ReportCheck:
        """Measure ``layout`` and record every rule it breaks."""
        rep = ReportCheck(path=path, backend=layout.backend, pages_total=len(layout.page_sizes))
        if not layout.lines:
            rep.error("text", "no extractable text; export the PDF with real text, not images")
            return rep
        base = dominant_size(layout.lines)
        heads = [ln for ln in layout.lines if self._is_heading(ln, base)]
        rep.appendix_page = next(
            (ln.page + 1 for ln in heads if APPENDIX_HEADING.match(ln.text)), None
        )
        rep.body_pages = rep.pages_total if rep.appendix_page is None else rep.appendix_page - 1
        if rep.appendix_page is None:
            rep.warn("appendix", "no 'Appendix' heading found; every page was counted as body")
        if rep.body_pages < self.min_body_pages:
            rep.error(
                "pages",
                f"body has {rep.body_pages} pages before the Appendix; "
                f"at least {self.min_body_pages} are required",
            )
        body = [
            ln for ln in layout.lines if ln.page < rep.body_pages and not PAGE_NUMBER.match(ln.text)
        ]
        self._font(rep, body, layout.measures_fonts)
        self._margins(rep, body, layout.page_sizes)
        self._spacing(rep, body)
        self._sections(rep, [ln for ln in heads if ln.page < rep.body_pages])
        self._placeholders(rep, layout.lines)
        return rep

    @staticmethod
    def _is_heading(ln: Line, base: float | None) -> bool:
        if ln.size is not None and base is not None:
            return ln.size >= base + HEADING_MIN_EXTRA_PT
        # No font sizes: a heading is a short line that does not end like a sentence.
        return len(ln.text) <= 40 and not ln.text.rstrip().endswith((".", ",", ";"))

    def _font(self, rep: ReportCheck, body: list[Line], measured: bool) -> None:
        if not measured:
            rep.warn(
                "font",
                "font size not measured by this PDF reader (install pdfplumber); "
                "the defaults file is checked instead",
            )
            return
        rep.body_font_pt = dominant_size(body)
        if rep.body_font_pt is None:
            rep.error("font", "no body text found before the Appendix")
        elif abs(rep.body_font_pt - self.font_pt) > FONT_TOLERANCE_PT:
            rep.error(
                "font", f"body text is {rep.body_font_pt:g} pt; {self.font_pt:g} pt is required"
            )

    def _margins(
        self, rep: ReportCheck, body: list[Line], page_sizes: list[tuple[float, float]]
    ) -> None:
        if not body:
            return
        sides: dict[str, list[tuple[float, int]]] = {
            "left": [],
            "right": [],
            "top": [],
            "bottom": [],
        }
        for ln in body:
            w, h = page_sizes[ln.page]
            sides["left"].append((ln.x0, ln.page))
            sides["right"].append((w - ln.x1, ln.page))
            sides["top"].append((ln.top, ln.page))
            sides["bottom"].append((h - ln.bottom, ln.page))
        need = self.margin_pt / PT_PER_INCH
        for side, values in sides.items():
            closest, page = min(values)
            rep.margins_in[side] = round(closest / PT_PER_INCH, 3)
            outer = OUTER_TOLERANCE_LR_PT if side in ("left", "right") else OUTER_TOLERANCE_TB_PT
            if closest < self.margin_pt - INNER_TOLERANCE_PT:
                rep.error(
                    "margins",
                    f"{side} margin is {closest / PT_PER_INCH:.2f} in on page {page + 1}; "
                    f"at least {need:g} in is required",
                )
            elif closest > self.margin_pt + outer:
                rep.error(
                    "margins",
                    f"{side} margin is {closest / PT_PER_INCH:.2f} in at its narrowest; "
                    f"it should be {need:g} in",
                )

    def _spacing(self, rep: ReportCheck, body: list[Line]) -> None:
        size = rep.body_font_pt or self.font_pt
        gaps: list[float] = []
        prev: Line | None = None
        for ln in body:
            same = ln.size is None or abs(ln.size - size) <= FONT_TOLERANCE_PT
            if same and prev is not None and prev.page == ln.page:
                gap = ln.bottom - prev.bottom
                if 0 < gap < 3 * size:
                    gaps.append(gap)
            prev = ln if same else None
        if not gaps:
            return
        rep.spacing_ratio = round(statistics.median(gaps) / size, 2)
        if rep.spacing_ratio > MAX_SPACING_RATIO:
            rep.error(
                "spacing",
                f"line spacing is {rep.spacing_ratio:g} times the font size; "
                "single spacing (about 1.2) is required",
            )

    @staticmethod
    def _sections(rep: ReportCheck, heads: list[Line]) -> None:
        texts = [ln.text.lower() for ln in heads]
        for name, pattern in REQUIRED_SECTIONS.items():
            if not any(re.search(pattern, t) for t in texts):
                rep.error("sections", f"no '{name}' section heading found in the body")

    def _placeholders(self, rep: ReportCheck, lines: list[Line]) -> None:
        text = " ".join(ln.text for ln in lines)  # joined, so a marker broken across lines counts
        rep.placeholders = len(PLACEHOLDER.findall(text))
        if rep.placeholders:
            msg = (
                f"{rep.placeholders} placeholders remain ([TO WRITE], [TO APPROVE] or [[slot]]); "
                "fill them, or use make check-draft while drafting"
            )
            (rep.warn if self.allow_placeholders else rep.error)("placeholders", msg)


def check_defaults(path: Path, font_pt: float = 12.0, margin_in: float = 1.0) -> list[Finding]:
    """Check that the pandoc defaults file asks for the required format.

    Args:
        path: ``defaults.yaml`` used by ``make report``.
        font_pt: Required font size.
        margin_in: Required margins.

    Returns:
        One error per setting that is missing or wrong; empty when all are right.
    """
    if not path.is_file():
        return [Finding("warning", "defaults", f"{path.name} not found; build settings unchecked")]
    v = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("variables") or {}
    geometry = v.get("geometry", [])
    geometry = [geometry] if isinstance(geometry, str) else list(geometry)
    expected = {
        "fontsize": (str(v.get("fontsize", "")), f"{font_pt:g}pt"),
        "linestretch": (str(v.get("linestretch", "")), "1"),
        "geometry": (",".join(map(str, geometry)), f"margin={margin_in:g}in"),
        "papersize": (str(v.get("papersize", "")), "letter"),
    }
    return [
        Finding("error", "defaults", f"{path.name}: {key} is {got or 'unset'!r}, need {want!r}")
        for key, (got, want) in expected.items()
        if got.replace(" ", "") != want
    ]


def check_report(
    pdf: Path,
    defaults: Path | None = DEFAULTS_PATH,
    checker: ReportChecker | None = None,
    backend: str = "auto",
) -> ReportCheck:
    """Read ``pdf``, apply every rule, and add the defaults-file findings."""
    checker = checker or ReportChecker()
    rep = checker.check(read_layout(pdf, backend), str(pdf))
    if defaults is not None:
        rep.findings += check_defaults(defaults, checker.font_pt, checker.margin_pt / PT_PER_INCH)
    return rep


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("pdf", type=Path)
    ap.add_argument("--defaults", type=Path, default=DEFAULTS_PATH)
    ap.add_argument("--backend", choices=("auto", "pdfplumber", "poppler"), default="auto")
    ap.add_argument("--min-body-pages", type=int, default=6)
    ap.add_argument("--font-pt", type=float, default=12.0)
    ap.add_argument("--margin-in", type=float, default=1.0)
    ap.add_argument("--allow-placeholders", action="store_true")
    args = ap.parse_args(argv)
    if not args.pdf.is_file():
        print(f"error: {args.pdf} not found; build it with 'make report'", file=sys.stderr)
        return 2
    checker = ReportChecker(
        args.min_body_pages, args.font_pt, args.margin_in, args.allow_placeholders
    )
    try:
        rep = check_report(args.pdf, args.defaults, checker, args.backend)
    except Exception as e:  # unreadable, not a PDF, or no reader installed
        print(f"error: could not read {args.pdf}: {e}", file=sys.stderr)
        return 2
    print(json.dumps({"event": "report_check", **rep.to_json()}, sort_keys=True))
    for f in rep.findings:
        print(f"{f.level}: {f.message}", file=sys.stderr)
    print("report check passed" if rep.ok else "report check FAILED", file=sys.stderr)
    return 0 if rep.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
