"""scripts/check_report.py on tiny generated PDFs whose true format is known."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

import pytest

from ilqs.core.settings import REPO_ROOT

pytest.importorskip("pdfplumber", reason="pdfplumber measures font sizes; not installed")

MakePdf = Callable[..., Path]


def errors(rep: object) -> set[str]:
    return {f.rule for f in rep.findings if f.level == "error"}  # type: ignore[attr-defined]


def run(mod: ModuleType, pdf: Path, **kw: object) -> object:
    return mod.ReportChecker(**kw).check(mod.read_layout(pdf), str(pdf))


def test_compliant_report_passes_with_measured_values(
    check_report: ModuleType, make_pdf: MakePdf
) -> None:
    rep = run(check_report, make_pdf())
    assert errors(rep) == set()
    assert (rep.pages_total, rep.body_pages, rep.appendix_page) == (7, 6, 7)
    assert rep.body_font_pt == 12.0
    # Drawn at exactly 1 in; glyph boxes sit a few points inside the line.
    assert all(0.95 <= v <= 1.3 for v in rep.margins_in.values()), rep.margins_in
    assert 1.1 <= rep.spacing_ratio <= 1.3


def test_five_body_pages_fail_the_page_rule(check_report: ModuleType, make_pdf: MakePdf) -> None:
    rep = run(check_report, make_pdf(body_pages=5))
    assert errors(rep) == {"pages"}
    assert rep.body_pages == 5


def test_appendix_pages_do_not_count_toward_the_body(
    check_report: ModuleType, make_pdf: MakePdf
) -> None:
    rep = run(check_report, make_pdf(body_pages=5), min_body_pages=6)
    assert rep.pages_total == 6
    assert "pages" in errors(rep)


def test_ten_point_body_fails_the_font_rule(check_report: ModuleType, make_pdf: MakePdf) -> None:
    rep = run(check_report, make_pdf(font_pt=10.0))
    assert "font" in errors(rep)
    assert rep.body_font_pt == 10.0


def test_narrow_margins_fail(check_report: ModuleType, make_pdf: MakePdf) -> None:
    rep = run(check_report, make_pdf(margin_in=0.6))
    assert errors(rep) == {"margins"}


def test_wide_margins_fail(check_report: ModuleType, make_pdf: MakePdf) -> None:
    rep = run(check_report, make_pdf(margin_in=1.5))
    assert "margins" in errors(rep)


def test_double_spacing_fails(check_report: ModuleType, make_pdf: MakePdf) -> None:
    rep = run(check_report, make_pdf(leading=2.0, body_pages=6))
    assert "spacing" in errors(rep)
    assert rep.spacing_ratio >= 1.9


def test_missing_required_section_is_named(check_report: ModuleType, make_pdf: MakePdf) -> None:
    pdf = make_pdf(
        sections=("1 Business Problem", "2 Data", "3 Project Goals", "4 AI Solutions", "5 Results")
    )
    rep = run(check_report, pdf)
    assert errors(rep) == {"sections"}
    assert any("Team Member Contributions" in f.message for f in rep.findings)


def test_placeholder_fails_unless_drafting(check_report: ModuleType, make_pdf: MakePdf) -> None:
    pdf = make_pdf(extra="Hit rate was [[hit rate]] percent. [TO WRITE: meaning]")
    assert errors(run(check_report, pdf)) == {"placeholders"}
    draft = run(check_report, pdf, allow_placeholders=True)
    assert errors(draft) == set()
    assert draft.placeholders == 2


def test_no_appendix_heading_counts_every_page_and_warns(
    check_report: ModuleType, make_pdf: MakePdf
) -> None:
    rep = run(check_report, make_pdf(appendix=False))
    assert rep.body_pages == 6
    assert any(f.rule == "appendix" and f.level == "warning" for f in rep.findings)


@pytest.mark.skipif(shutil.which("pdftotext") is None, reason="poppler pdftotext not installed")
def test_poppler_fallback_measures_pages_and_margins(
    check_report: ModuleType, make_pdf: MakePdf
) -> None:
    mod = check_report
    good = mod.ReportChecker().check(mod.read_poppler(make_pdf()))
    assert (good.body_pages, errors(good)) == (6, set())
    assert any(f.rule == "font" and f.level == "warning" for f in good.findings)
    narrow = mod.ReportChecker().check(mod.read_poppler(make_pdf(margin_in=0.6, name="n.pdf")))
    assert "margins" in errors(narrow)


def test_repo_pandoc_defaults_ask_for_the_course_format(check_report: ModuleType) -> None:
    assert check_report.check_defaults(REPO_ROOT / "docs" / "report" / "defaults.yaml") == []


def test_defaults_with_wrong_font_and_spacing_are_reported(
    check_report: ModuleType, tmp_path: Path
) -> None:
    p = tmp_path / "defaults.yaml"
    p.write_text(
        "variables:\n  fontsize: 11pt\n  linestretch: 1.5\n"
        "  geometry: [margin=1in]\n  papersize: letter\n"
    )
    found = check_report.check_defaults(p)
    assert sorted(f.message.split(":")[1].split()[0] for f in found) == ["fontsize", "linestretch"]


def test_cli_exit_codes(check_report: ModuleType, make_pdf: MakePdf, tmp_path: Path) -> None:
    defaults = str(REPO_ROOT / "docs" / "report" / "defaults.yaml")
    assert check_report.main([str(make_pdf()), "--defaults", defaults]) == 0
    assert (
        check_report.main([str(make_pdf(body_pages=4, name="s.pdf")), "--defaults", defaults]) == 1
    )
    assert check_report.main([str(tmp_path / "missing.pdf")]) == 2
