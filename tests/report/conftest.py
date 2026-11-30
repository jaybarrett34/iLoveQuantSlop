"""Fixtures for the report checker: the script loaded as a module, and a tiny PDF maker.

The PDFs are drawn with reportlab, so every measurement the checker makes has a
known true value (font size, margins, spacing, page count) set by the test.
"""

from __future__ import annotations

import importlib.util
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

import pytest

from ilqs.core.settings import REPO_ROOT

SCRIPT = REPO_ROOT / "scripts" / "check_report.py"
SECTIONS = (
    "1 Business Problem",
    "2 Data",
    "3 Project Goals",
    "4 AI Solutions",
    "5 Results",
    "6 Team Member Contributions",
)
SENTENCE = "the model call is scored against a paired coin after costs on every window"
WORDS = SENTENCE.split(" ")


@pytest.fixture(scope="session")
def check_report() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_report", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["check_report"] = mod  # dataclasses resolve annotations through sys.modules
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def make_pdf(tmp_path: Path) -> Callable[..., Path]:
    """Draw a report-like PDF and return its path.

    Args (keyword): body_pages, font_pt, margin_in, leading (line gap / font
    size), sections (headings spread over the body pages), appendix (add an
    Appendix page after the body), extra (one more body line, e.g. a placeholder).
    """
    canvas_mod = pytest.importorskip("reportlab.pdfgen.canvas")
    pagesizes = pytest.importorskip("reportlab.lib.pagesizes")
    from reportlab.pdfbase.pdfmetrics import stringWidth

    def make(
        body_pages: int = 6,
        font_pt: float = 12.0,
        margin_in: float = 1.0,
        leading: float = 1.2,
        sections: tuple[str, ...] = SECTIONS,
        appendix: bool = True,
        extra: str = "",
        name: str = "report.pdf",
    ) -> Path:
        path = tmp_path / name
        w, h = pagesizes.letter
        m = margin_in * 72
        c = canvas_mod.Canvas(str(path), pagesize=(w, h))
        width = w - 2 * m

        def fill_line(i: int) -> str:
            words: list[str] = []
            k = i
            while True:
                nxt = " ".join([*words, WORDS[k % len(WORDS)]])
                if stringWidth(nxt, "Times-Roman", font_pt) > width - 2:
                    return " ".join(words)
                words.append(WORDS[k % len(WORDS)])
                k += 1

        heads = list(sections)
        per_page = max(1, -(-len(heads) // body_pages))  # ceil
        for p in range(body_pages):
            y = h - m - font_pt
            for head in heads[p * per_page : (p + 1) * per_page]:
                c.setFont("Times-Bold", font_pt + 2.4)
                c.drawString(m, y, head)
                y -= (font_pt + 2.4) * leading * 1.5
            c.setFont("Times-Roman", font_pt)
            if p == 0 and extra:
                c.drawString(m, y, extra)
                y -= font_pt * leading
            i = 0
            while y > m + font_pt * 0.3:
                c.drawString(m, y, fill_line(i))
                y -= font_pt * leading
                i += 1
            c.setFont("Times-Roman", font_pt)
            c.drawCentredString(w / 2, m / 2, str(p + 1))  # page number in the footer
            c.showPage()
        if appendix:
            c.setFont("Times-Bold", font_pt + 2.4)
            c.drawString(m, h - m - font_pt, "Appendix")
            c.setFont("Times-Roman", font_pt)
            c.drawString(m, h - m - 3 * font_pt, "Screenshots and tables go here.")
            c.showPage()
        c.save()
        return path

    return make
